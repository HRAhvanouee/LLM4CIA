"""Typed, traceable graph evidence and conservative impact validation."""

from __future__ import annotations

import copy
import json
import re
from threading import RLock
from typing import Any, Iterable
from urllib.parse import urlsplit

from .context import EvidenceContextCodec


class EvidenceError(ValueError):
    """A graph result cannot be represented as supported SPARQL JSON."""


def is_resource_uri(value: Any) -> bool:
    """Accept absolute HTTP(S)/URN resources safe for a SPARQL IRI term."""
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if any(char.isspace() or ord(char) < 32 or char in '<>"\'{}|\\^`' for char in value):
        return False
    try:
        parsed = urlsplit(value)
        if parsed.scheme in {"http", "https"}:
            return bool(parsed.hostname) and parsed.username is None and parsed.password is None
        return parsed.scheme == "urn" and bool(parsed.path)
    except ValueError:
        return False


def _is_source_file_iri(value: Any) -> bool:
    """Recognize a local-source identifier, never an asset/tool permission."""
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if any(char.isspace() or ord(char) < 32 or char in '<>"\'{}|\\^`' for char in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme == "file" and parsed.path.startswith("/") and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def _result_rows(raw: Any) -> tuple[list[dict[str, Any]], bool]:
    if not isinstance(raw, dict):
        raise EvidenceError("Graph results must be a SPARQL JSON object.")
    if "boolean" in raw:
        if not isinstance(raw["boolean"], bool):
            raise EvidenceError("ASK results must contain a JSON boolean.")
        return [{"boolean": raw["boolean"]}], True
    results = raw.get("results")
    if not isinstance(results, dict) or not isinstance(results.get("bindings"), list):
        raise EvidenceError("SELECT results must contain a bindings list.")
    rows = results["bindings"]
    for row in rows:
        if not isinstance(row, dict):
            raise EvidenceError("Each result row must be a bindings object.")
        for variable, term in row.items():
            if (
                not isinstance(variable, str)
                or not isinstance(term, dict)
                or not isinstance(term.get("type"), str)
                or term["type"] not in {"uri", "bnode", "literal", "typed-literal"}
                or not isinstance(term.get("value"), str)
            ):
                raise EvidenceError("Each binding must preserve its RDF term type and value.")
    return rows, False


class EvidenceStore:
    """Own immutable snapshots of one run's actual query results.

    Q/R identifiers refer to the exact visible rows, rather than model-written
    citations or query labels. Raw results keep RDF types, datatypes, language
    tags, ordering and values. Display truncation never silently certifies a
    complete analysis.
    """

    def __init__(self, max_rows: int = 50, *, include_graphdb_results: bool = True) -> None:
        if isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows < 1:
            raise ValueError("max_rows must be a positive integer.")
        self.max_rows = max_rows
        self._include_graphdb_results = include_graphdb_results
        self._lock = RLock()
        self._packets: list[dict[str, Any]] = []
        self._rows: dict[str, dict[str, Any]] = {}
        self._requirements: list[dict[str, str]] = []
        self._selected_change_uris: frozenset[str] = frozenset()

    def set_selected_change_uris(self, uris: Iterable[str]) -> None:
        """Register exact repository-selected identities before recording facts.

        This application-only allowlist is not populated from query result
        labels or model-written retrieval tasks. Source file IRIs are opaque
        change identifiers; they remain forbidden for asset/tool operations.
        """
        if isinstance(uris, (str, bytes)):
            raise EvidenceError("Selected change identifiers must be a collection of absolute source IRIs.")
        try:
            selected = tuple(uris)
        except TypeError:
            raise EvidenceError("Selected change identifiers must be a collection of absolute source IRIs.") from None
        if not all(is_resource_uri(uri) or _is_source_file_iri(uri) for uri in selected):
            raise EvidenceError("Selected change identifiers must be absolute source IRIs.")
        with self._lock:
            if self._packets:
                raise EvidenceError("Selected change identities must be registered before recording evidence.")
            self._selected_change_uris = frozenset(selected)

    @property
    def packets(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._packets)

    def snapshot(self) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """Return packets and their reference index from the same instant."""
        with self._lock:
            return copy.deepcopy(self._packets), copy.deepcopy(self._rows)

    def mark_incomplete(self, information: str, task: str) -> None:
        """Keep an unfulfilled controlled retrieval visible even if an LLM omits it."""
        item = {"information_needed": information, "retrieval_task_for_sparql_agent": task}
        with self._lock:
            if item not in self._requirements:
                self._requirements.append(item)

    def add(
        self, query: str, raw_results: dict[str, Any], source_task: str = "", *,
        source_queries: list[str] | None = None,
    ) -> dict[str, Any]:
        """Atomically register one packet; source query audit data stays out of prompts."""
        if not isinstance(query, str) or not query.strip():
            raise EvidenceError("An evidence packet must include its executed query.")
        if source_queries is not None and (
            not isinstance(source_queries, list) or not all(isinstance(item, str) and item.strip() for item in source_queries)
        ):
            raise EvidenceError("Source queries must be a list of query strings.")
        raw = copy.deepcopy(raw_results)
        rows, ask = _result_rows(raw)
        with self._lock:
            return self._add_locked(query, raw, rows, ask, source_task, source_queries)

    def _add_locked(
        self, query: str, raw: dict[str, Any], rows: list[dict[str, Any]], ask: bool,
        source_task: str, source_queries: list[str] | None,
    ) -> dict[str, Any]:
        packet_id = f"Q{len(self._packets) + 1}"
        visible = rows[:self.max_rows]
        for number, row in enumerate(visible, 1):
            reference = f"{packet_id}:R{number}"
            self._rows[reference] = copy.deepcopy(row)
        truncated = len(rows) > self.max_rows
        packet = {
            "packet_id": packet_id,
            "query": query,
            "raw_results": raw,
            "source_task": source_task if isinstance(source_task, str) else "",
            "row_count": len(rows),
            "visible_row_count": len(visible),
            "truncated": truncated,
            # False ASK answers are useful negative evidence, not empty data.
            "meaningful": ask or bool(rows),
            "query_kind": "derived_context" if source_queries is not None or source_task == "selected_change_context" else "executed_query",
        }
        if self._include_graphdb_results:
            lines = [
                f"{packet_id}:R{number} | {json.dumps(row, ensure_ascii=False, sort_keys=True)}"
                for number, row in enumerate(visible, 1)
            ]
            if not rows:
                lines.append(f"{packet_id}: No results found.")
            if truncated:
                lines.append(
                    f"TRUNCATED: {len(rows) - self.max_rows} returned rows omitted from context; "
                    "retrieve narrower evidence before claiming completeness."
                )
            packet["graphdb_results"] = "\n".join(lines)
        if source_queries is not None:
            packet["retrieval_queries"] = list(source_queries)
        self._packets.append(packet)
        return copy.deepcopy(packet)

    def context(self, packet_ids: Iterable[str] | None = None) -> str:
        """Render complete visible facts compactly; optional subsets are explicit.

        Filtering is used for a tool's newly retrieved packets. Analysis and
        final review omit the argument and receive every recorded packet.
        """
        with self._lock:
            packets = copy.deepcopy(self._packets)
            requirements = copy.deepcopy(self._requirements)
        available = [packet["packet_id"] for packet in packets]
        if packet_ids is not None:
            if isinstance(packet_ids, (str, bytes)):
                raise EvidenceError("packet_ids must be a collection of recorded packet IDs.")
            requested = list(packet_ids)
            if not all(isinstance(value, str) and value in available for value in requested):
                raise EvidenceError("The requested evidence packet is not recorded.")
            selected = set(requested)
            packets = [packet for packet in packets if packet["packet_id"] in selected]
        return EvidenceContextCodec.encode(packets, requirements, available_packet_ids=available)

    def reference_row(self, reference: str) -> dict[str, Any] | None:
        if not isinstance(reference, str):
            return None
        with self._lock:
            row = self._rows.get(reference)
            return copy.deepcopy(row) if row is not None else None

    def validates_asset_reference(self, reference: str, asset_uri: str) -> bool:
        if not isinstance(reference, str) or not re.fullmatch(r"Q[1-9]\d*:R[1-9]\d*", reference):
            return False
        row = self.reference_row(reference)
        return row is not None and any(
            isinstance(term, dict) and term.get("type") == "uri" and term.get("value") == asset_uri
            for term in row.values()
        )

    def validate_impact(self, parsed: Any) -> dict[str, Any]:
        return ImpactValidator(self).validate(parsed)


class ImpactValidator:
    """Verify citation existence and URI membership; fail closed on ambiguity.

    URI membership is a necessary provenance check, not a proof that a graph
    relationship causally establishes the claimed engineering effect. The
    specialist and orchestration agents must still assess that interpretation.
    """

    def __init__(self, store: EvidenceStore) -> None:
        self.store = store

    def validate(self, parsed: Any) -> dict[str, Any]:
        with self.store._lock:
            packets, reference_rows = self.store.snapshot()
            requirements = copy.deepcopy(self.store._requirements)
            selected_change_uris = self.store._selected_change_uris
        impact = copy.deepcopy(parsed) if isinstance(parsed, dict) else {}
        issues: list[str] = []
        missing: list[dict[str, str]] = []

        def is_change_identifier(value: Any) -> bool:
            return is_resource_uri(value) or (
                isinstance(value, str) and value in selected_change_uris and _is_source_file_iri(value)
            )

        def supports(reference: str, uri: str) -> bool:
            if not re.fullmatch(r"Q[1-9]\d*:R[1-9]\d*", reference):
                return False
            row = reference_rows.get(reference)
            return row is not None and any(
                isinstance(term, dict) and term.get("type") == "uri" and term.get("value") == uri
                for term in row.values()
            )

        def require(information: str, task: str, why: str = "Required for a traceable impact analysis.") -> None:
            issues.append(information)
            missing.append({
                "information_needed": information,
                "why_needed": why,
                "retrieval_task_for_sparql_agent": task,
            })

        if not isinstance(impact.get("impact_level"), str) or impact["impact_level"] not in {"LOW", "MEDIUM", "HIGH", "UNKNOWN"}:
            impact["impact_level"] = "UNKNOWN"
            require("Impact level is absent or invalid.", "Retrieve the selected change target and explicit dependency paths needed to determine its impact level.")
        if not isinstance(impact.get("needs_more_evidence"), bool):
            impact["needs_more_evidence"] = True
            require("Evidence sufficiency was not reported as a boolean.", "Verify the selected change target and affected-resource evidence before assessing completeness.")

        raw_missing = impact.get("missing_information")
        if not isinstance(raw_missing, list):
            require("Missing-information requirements are absent or invalid.", "Retrieve explicit graph evidence for the selected change's unresolved target and dependencies.")
        else:
            for item in raw_missing:
                if not isinstance(item, dict):
                    require("A missing-information requirement is invalid.", "Retrieve explicit target and dependency evidence for the selected change.")
                    continue
                values = {key: item.get(key) for key in ("information_needed", "why_needed", "retrieval_task_for_sparql_agent")}
                if not all(isinstance(value, str) and value.strip() for value in values.values()):
                    require("A missing-information requirement lacks an actionable retrieval task.", "Resolve the selected change's target and retrieve its explicit graph relationships.")
                    continue
                missing.append({key: value.strip() for key, value in values.items()})

        assets = impact.get("affected_assets")
        if not isinstance(assets, list):
            assets = []
            require("Affected-assets results are absent or invalid.", "Retrieve the selected change target and resources explicitly connected to it.")
        cleaned_assets = []
        for item in assets:
            if not isinstance(item, dict):
                require("An affected asset is not an object.", "Resolve each affected resource to its RDF URI and retrieve its supporting graph rows.")
                continue
            asset = copy.deepcopy(item)
            uri = asset.get("asset_uri")
            valid_uri = is_resource_uri(uri)
            asset["asset_uri"] = uri if valid_uri else ""
            asset["asset_name"] = asset.get("asset_name") if isinstance(asset.get("asset_name"), str) else ""
            valid_kind = isinstance(asset.get("impact_kind"), str) and asset["impact_kind"] in {"DIRECT", "INDIRECT"}
            asset["impact_kind"] = asset.get("impact_kind") if valid_kind else "INDIRECT"
            valid_status = isinstance(asset.get("evidence_status"), str) and asset["evidence_status"] in {"CONFIRMED", "SUPPORTED", "DERIVED", "NOT_ESTABLISHED"}
            status = asset.get("evidence_status") if valid_status else "NOT_ESTABLISHED"
            refs = asset.get("evidence_refs")
            valid_refs = []
            all_supported = isinstance(refs, list) and bool(refs)
            if isinstance(refs, list):
                for ref in refs:
                    if valid_uri and isinstance(ref, str) and supports(ref, uri):
                        if ref not in valid_refs:
                            valid_refs.append(ref)
                    else:
                        all_supported = False
            asset["evidence_refs"] = valid_refs
            valid_provenance = valid_uri and valid_kind and valid_status and all_supported
            if not valid_provenance:
                status = "NOT_ESTABLISHED"
            asset["evidence_status"] = status
            # A real, cited graph neighbor may have an explicitly unknown
            # physical consequence. That bounded conclusion is different from
            # missing provenance and need not trigger an endless evidence loop.
            if not valid_provenance:
                target = f"<{uri}>" if valid_uri else "the unresolved affected resource"
                require(
                    "An affected asset lacks valid supporting graph references or required metadata.",
                    f"Resolve {target} to an AML resource URI and retrieve explicit relationships connecting it to the selected change; include that URI in the result bindings.",
                )
            cleaned_assets.append(asset)
        impact["affected_assets"] = cleaned_assets

        analyzed = impact.get("analyzed_change_uris", [])
        if not isinstance(analyzed, list) or not all(is_change_identifier(uri) for uri in analyzed):
            analyzed = []
            require("Analyzed change-record identifiers are invalid.", "Retrieve the exact selected change-record URIs and their explicit targets.")
        impact["analyzed_change_uris"] = list(dict.fromkeys(analyzed))
        analyses = impact.get("change_analyses", [])
        if not isinstance(analyses, list) or not all(
            isinstance(item, dict) and is_change_identifier(item.get("change_uri")) and isinstance(item.get("impact_summary"), str)
            for item in analyses
        ):
            analyses = []
            require("Per-record impact analyses are invalid.", "Retrieve explicit target and dependency evidence separately for each selected change record.")
        impact["change_analyses"] = copy.deepcopy(analyses)

        for name in ("direct_impact", "indirect_impact", "evidence_summary", "recommendation"):
            if not isinstance(impact.get(name), str):
                impact[name] = ""
                require(f"The {name} field is absent or invalid.", "Retrieve the selected target and explicit direct/indirect dependency paths needed for the unresolved impact explanation.")

        for packet in packets:
            if packet["truncated"]:
                require(
                    f"Evidence packet {packet['packet_id']} is truncated.",
                    f"Retrieve narrower, complete evidence for the selected change relevant to {packet['packet_id']}; partition by target or relationship so rows are not omitted.",
                    "Omitted rows can contain additional affected assets or contradictory evidence.",
                )
        for item in requirements:
            require(item["information_needed"], item["retrieval_task_for_sparql_agent"])
        if not packets or not any(packet["meaningful"] for packet in packets):
            require("No meaningful graph evidence was retrieved.", "Resolve the selected engineering change's target URI and retrieve explicit target and dependency facts.")
        # Keep model-supplied valid requirements, while deduplicating generated
        # requirements to keep subsequent retrieval bounded and useful.
        unique = {}
        for item in missing:
            key = re.sub(r"\s+", " ", item["retrieval_task_for_sparql_agent"].casefold()).strip()
            unique.setdefault(key, item)
        impact["missing_information"] = list(unique.values())
        impact["validation_errors"] = list(dict.fromkeys(issues))
        impact["needs_more_evidence"] = bool(impact.get("needs_more_evidence") or missing or issues)
        return impact
