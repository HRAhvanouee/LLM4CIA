"""Offline-first, sequential scenario evaluation; paid inference is opt-in.

Examples (run from the repository root):
  python scripts/evaluate_scenarios.py --skolemize-blank-nodes
  python scripts/evaluate_scenarios.py --live --cases EC01,EC02 --skolemize-blank-nodes
  python scripts/evaluate_scenarios.py --write-freeze tmp/frozen-evaluation.json --skolemize-blank-nodes
  python scripts/evaluate_scenarios.py --live --split holdout --frozen-run tmp/frozen-evaluation.json --skolemize-blank-nodes

Offline source checks and software invariants do not establish engineering
impact accuracy. The shared, persistent inference charge ceiling is USD 10.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
from importlib import metadata as package_metadata
import json
from pathlib import Path
import platform
import posixpath
import re
import sys
import time
from typing import Any
import xml.etree.ElementTree as ET
from zipfile import ZipFile

# Direct script execution and module imports both resolve the project package.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx2 as httpx
from langchain_openai import ChatOpenAI
from rdflib import Namespace, RDF, URIRef

from llm4cia.agents import AgentTeam
from llm4cia.changes import AASChangeRepository
from llm4cia.config import Settings
from llm4cia.graph import LEGACY_SCENARIO_DIRECTORY, RDFLibGraphClient
from llm4cia.providers import ModelProviderRegistry
from llm4cia.scope import ChangeScopeResolver
from llm4cia.service import CIAService
from scripts.evaluation_budget import BudgetLedger, BudgetTransport, DenyAsyncTransport, EvaluationBudgetError, MODEL, close_disabled_async_client, exclusive_file_lock


DEFAULT_REQUEST = "Analyze all changes and their dependencies."
AML = Namespace("https://w3id.org/hsu-aut/AutomationML#")
LEGACY_ROOT_GRAPHS = {Path("AML.ttl"), Path("EC.ttl"), Path("KG_links.ttl")}


class EvaluationInputError(ValueError):
    """A deterministic input or freeze invariant failed before inference."""


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


class HoldoutAttempts:
    """A case remains consumed even if its attempt failed or its freeze changed."""

    def __init__(self, root: Path):
        self.root = root
        self.path = root / "tmp" / "scenario-evaluation" / "holdout-attempts.json"

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "frozen_run_identity": None, "attempts": {}}
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            valid = value["schema_version"] == 1 and isinstance(value["attempts"], dict)
        except (OSError, ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            raise EvaluationInputError("Holdout attempt registry is invalid; refusing to reset consumed cases.")
        # Upgrade earlier registries conservatively: consumed cases may only
        # have one common freeze, never a mixture of tuned implementations.
        identities = {entry.get("run_identity") for entry in value["attempts"].values()}
        if len(identities) > 1 or (identities and (None in identities or not all(isinstance(i, str) for i in identities))):
            raise EvaluationInputError("Holdout attempts contain inconsistent cohort freeze identities.")
        recorded = value.get("frozen_run_identity")
        if recorded is None and identities:
            value["frozen_run_identity"] = next(iter(identities))
        elif recorded is not None and (not isinstance(recorded, str) or any(i != recorded for i in identities)):
            raise EvaluationInputError("Holdout cohort freeze identity is inconsistent with prior attempts.")
        return value

    @staticmethod
    def _check_identity(value: dict[str, Any], identity: str) -> None:
        if value.get("frozen_run_identity") not in {None, identity}:
            raise EvaluationInputError("The entire holdout cohort is bound to a different frozen run; tuning between final cases is forbidden.")

    def assert_identity(self, identity: str) -> None:
        with exclusive_file_lock(self.path):
            self._check_identity(self._read(), identity)

    def prior(self, case: dict[str, Any]) -> dict[str, Any] | None:
        with exclusive_file_lock(self.path):
            attempts = self._read()["attempts"]
            return attempts.get(case["id"]) or next((r for r in attempts.values() if r.get("source_sha256") == case["sha256"]), None)

    def reserve(self, case: dict[str, Any], identity: str, result_path: Path, stage: str) -> None:
        with exclusive_file_lock(self.path):
            value = self._read()
            self._check_identity(value, identity)
            if case["id"] in value["attempts"] or any(r.get("source_sha256") == case["sha256"] for r in value["attempts"].values()):
                raise EvaluationInputError("This holdout case was already attempted and cannot receive another inference attempt.")
            value["attempts"][case["id"]] = {
                "run_identity": identity, "source_sha256": case["sha256"], "stage": stage,
                "status": "reserved_before_source_access", "created_utc": datetime.now(timezone.utc).isoformat(),
                "result_path": str(result_path.relative_to(self.root)),
            }
            value["frozen_run_identity"] = identity
            write_json(self.path, value)

    def finish(self, case_id: str, status: str) -> None:
        with exclusive_file_lock(self.path):
            value = self._read()
            if case_id not in value["attempts"]:
                raise EvaluationInputError("A holdout result has no prior attempt reservation.")
            value["attempts"][case_id]["status"] = status
            write_json(self.path, value)


def workspace_path(root: Path, value: str | Path) -> Path:
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise EvaluationInputError("Evaluation paths must stay within the workspace.")
    return path


def checked_source(root: Path, entry: dict[str, Any]) -> Path:
    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not re.fullmatch(r"[a-fA-F0-9]{64}", entry.get("sha256", "")):
        raise EvaluationInputError("Each source requires a path and SHA256.")
    source = Path(entry["path"])
    path = workspace_path(root, source)
    if not path.exists() and (source.parent == LEGACY_SCENARIO_DIRECTORY or source in LEGACY_ROOT_GRAPHS):
        # Preserve the recorded manifest paths and resolve the current checkout layout.
        path = workspace_path(root, Path("rdf") / source.name)
    if not path.is_file() or digest(path.read_bytes()) != entry["sha256"].lower():
        raise EvaluationInputError("A frozen source file is missing or has changed.")
    return path


def load_manifest(path: Path, split: str, case_ids: str | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise EvaluationInputError("Scenario manifest must contain a cases array.")
    cases = data["cases"]
    ids = [case.get("id") for case in cases if isinstance(case, dict)]
    if len(ids) != len(cases) or len(set(ids)) != len(ids) or any(not isinstance(i, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", i) for i in ids):
        raise EvaluationInputError("Scenario IDs must be unique safe identifiers.")
    if any(case.get("split") not in {"development", "holdout"} for case in cases):
        raise EvaluationInputError("Every scenario requires an explicit development or holdout split.")
    selected = [case for case in cases if case["split"] == split]
    if case_ids is not None:
        requested = [item.strip() for item in case_ids.split(",")]
        if not all(requested) or len(set(requested)) != len(requested):
            raise EvaluationInputError("Requested case IDs must be nonempty and unique.")
        allowed = {case["id"] for case in selected}
        if not set(requested) <= allowed:
            raise EvaluationInputError("A requested case is absent or belongs to another split.")
        selected = [case for case in selected if case["id"] in requested]
    if not selected:
        raise EvaluationInputError("No cases were selected.")
    if not isinstance(data.get("supporting_graphs"), list):
        raise EvaluationInputError("The manifest must freeze its supporting_graphs paths and hashes.")
    return data, selected


def public_configuration(settings: Settings, args: argparse.Namespace) -> dict[str, Any]:
    selected = settings.providers["openai"]
    values = {key: value for key, value in vars(settings).items() if key not in {"providers", "graph_files"}}
    return {
        **values, "provider": "openai", "model": MODEL,
        "provider_endpoint": selected.base_url,
        "skolemize_blank_nodes": args.skolemize_blank_nodes,
        "allow_source_incomplete": args.allow_source_incomplete,
        "request_protocol": args.request_protocol,
        "max_total_input_tokens": args.max_total_input_tokens,
        "max_total_output_tokens": args.max_total_output_tokens,
        "usd_cap": "10.000000000", "input_token_counting": "provider_exact_fail_closed",
    }


def runtime_identity() -> dict[str, Any]:
    distributions = ("rdflib", "pyoxigraph", "langchain", "langchain-core", "langchain-openai", "langgraph",
                     "openai", "httpx2", "pydantic", "python-dotenv", "SPARQLWrapper", "langsmith")
    versions = {}
    for name in distributions:
        try:
            versions[name] = package_metadata.version(name)
        except package_metadata.PackageNotFoundError:
            versions[name] = "not-installed"
    return {"python": sys.version, "implementation": platform.python_implementation(),
            "executable_sha256": digest(Path(sys.executable).read_bytes()), "platform": platform.system(),
            "machine": platform.machine(), "installed_dependencies": versions}


def run_identity(root: Path, manifest: dict[str, Any], settings: Settings, args: argparse.Namespace,
                 source_review_sha256: str | None = None) -> tuple[str, dict[str, Any]]:
    sources = list((root / "llm4cia").rglob("*.py"))
    sources += [root / "scripts" / "evaluate_scenarios.py", root / "scripts" / "evaluation_budget.py", root / "requirements.lock"]
    code = {str(path.relative_to(root)).replace("\\", "/"): digest(path.read_bytes()) for path in sorted(sources) if path.is_file()}
    frozen = {"manifest_sha256": digest(canonical(manifest)), "source_review_sha256": source_review_sha256,
              "code_sha256": digest(canonical(code)), "runtime": runtime_identity(),
              "configuration": public_configuration(settings, args)}
    return digest(canonical(frozen)), frozen


def load_source_review(path: Path, manifest_path: Path, manifest: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    if not path.is_file():
        return {}, None
    content = path.read_bytes()
    review = json.loads(content)
    if not isinstance(review, dict) or review.get("manifest_sha256") != digest(manifest_path.read_bytes()) or not isinstance(review.get("cases"), list):
        raise EvaluationInputError("Development source review does not match the frozen manifest.")
    allowed = {case["id"]: case for case in manifest["cases"] if case["split"] == "development"}
    reviewed = {}
    for entry in review["cases"]:
        identifier = entry.get("id")
        if identifier not in allowed or identifier in reviewed or entry.get("source_sha256") != allowed[identifier]["sha256"]:
            raise EvaluationInputError("Source review must contain unique matching development cases only.")
        if not isinstance(entry.get("source_conflicts", []), list):
            raise EvaluationInputError("Source review conflicts must be an array.")
        reviewed[identifier] = entry
    return reviewed, digest(content)


def workbook_request(root: Path, manifest: dict[str, Any], case: dict[str, Any]) -> str:
    """Read one requested row after freeze/attempt gates, using stdlib XML only."""
    specification = manifest.get("source", {}).get("workbook")
    if not isinstance(specification, dict) or type(case.get("workbook_row")) is not int or case["workbook_row"] < 1:
        raise EvaluationInputError("Original-request protocol requires a frozen workbook and explicit row metadata.")
    workbook = checked_source(root, specification)
    namespace = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    relationship_key = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    try:
        with ZipFile(workbook) as archive:
            sheets = ET.fromstring(archive.read("xl/workbook.xml"))
            sheet = next(node for node in sheets.findall("m:sheets/m:sheet", namespace) if node.get("name") == specification["sheet"])
            relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            relation = next(node for node in relations if node.get("Id") == sheet.get(relationship_key))
            if relation.get("TargetMode") == "External":
                raise EvaluationInputError("External workbook relationships are unsupported.")
            target = relation.get("Target", "")
            sheet_path = posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join("xl", target))
            if not sheet_path.startswith("xl/"):
                raise EvaluationInputError("Workbook sheet relationship leaves the package.")
            document = ET.fromstring(archive.read(sheet_path))
            row = next(node for node in document.findall("m:sheetData/m:row", namespace) if node.get("r") == str(case["workbook_row"]))
            shared = []
            if "xl/sharedStrings.xml" in archive.namelist():
                strings = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                shared = ["".join(text.text or "" for text in node.findall(".//m:t", namespace)) for node in strings.findall("m:si", namespace)]
            cells = {}
            for cell in row.findall("m:c", namespace):
                reference = cell.get("r", "")
                if cell.find("m:f", namespace) is not None:
                    raise EvaluationInputError("Formula-driven evaluation input cells are unsupported.")
                text = "".join(node.text or "" for node in cell.findall("m:is//m:t", namespace)) if cell.get("t") == "inlineStr" else cell.findtext("m:v", "", namespace)
                cells[reference] = shared[int(text)] if cell.get("t") == "s" else text
            columns = specification["columns"]
            request = cells.get(f"{columns['request']}{case['workbook_row']}", "").strip()
            filename = cells.get(f"{columns['filename']}{case['workbook_row']}", "").strip()
    except (KeyError, ValueError, TypeError, StopIteration, ET.ParseError):
        raise EvaluationInputError("The frozen workbook row could not be read unambiguously.") from None
    if not request or Path(filename).name != Path(case["path"]).name:
        raise EvaluationInputError("Workbook row request or scenario filename does not match the manifest.")
    return request


def target_neighborhood(graph, targets: list[str]) -> list[dict[str, Any]]:
    """Count explicit typed adjacency with no generated query or inferred effect."""
    rows = []
    for target in sorted(set(targets)):
        node = URIRef(target)
        parents = {p for p in graph.subjects(AML.hasPart, node) if (p, RDF.type, AML.InternalElement) in graph}
        children = {c for c in graph.objects(node, AML.hasPart) if (c, RDF.type, AML.InternalElement) in graph}
        interfaces = {i for i in graph.objects(node, AML.hasInterface) if (i, RDF.type, AML.ExternalInterface) in graph}
        links = {link for interface in interfaces for predicate in (AML.hasRefPartnerSideA, AML.hasRefPartnerSideB)
                 for link in graph.subjects(predicate, interface) if (link, RDF.type, AML.InternalLink) in graph}
        rows.append({"target_uri": target, "typed_internal_element": (node, RDF.type, AML.InternalElement) in graph,
                     "parent_uris": sorted(map(str, parents)), "child_uris": sorted(map(str, children)),
                     "interface_count": len(interfaces), "internal_link_count": len(links)})
    return rows


def preflight(root: Path, case: dict[str, Any], support: list[dict[str, Any]], skolemize: bool | None) -> tuple[Any, list[dict[str, Any]], dict[str, Any]]:
    paths = [checked_source(root, source) for source in support]
    snapshot = checked_source(root, case)
    if snapshot in paths or any(path.name == "EC.ttl" for path in paths):
        raise EvaluationInputError("A scenario snapshot must replace the original EC source.")
    paths.append(snapshot)
    public_ids = {path: workspace_path(root, entry["path"]).as_uri()
                  for path, entry in zip(paths, [*support, case], strict=True)}
    client = RDFLibGraphClient.from_files(paths, skolemize_blank_nodes=skolemize, public_ids=public_ids)
    repository = AASChangeRepository(client)
    list_uri = case.get("change_list_uri")
    records = repository.list_records(list_uri=list_uri)
    if not records:
        raise EvaluationInputError("No supported deterministic change records were found in the selected graph.")
    lists = {record["list_uri"] for record in records}
    if len(lists) != 1:
        raise EvaluationInputError("Multiple ChangeRecords lists require explicit change_list_uri metadata.")
    list_uri = next(iter(lists))
    numbers = case.get("change_indices")
    if numbers is not None:
        if not isinstance(numbers, list) or not numbers or any(type(n) is not int or n < 1 for n in numbers) or len(set(numbers)) != len(numbers):
            raise EvaluationInputError("A manifest subset requires unique positive metadata-derived change indices.")
        records = repository.select(numbers, list_uri=list_uri)
    else:
        actual = [record["number"] for record in records]
        numbers = sorted(actual) if all(type(n) is int and n > 0 for n in actual) and len(set(actual)) == len(actual) else None
    request = case.get("request") or DEFAULT_REQUEST
    if not isinstance(request, str) or not request.strip():
        raise EvaluationInputError("Scenario request must be nonempty text.")
    # An exact all-record request can select the sole list without inventing
    # numerical order or spending a model call on semantic scope resolution.
    request_mode = "fixed_all_records_request" if case.get("request_protocol") == "fixed-all-records" else "original_workbook_request" if case.get("request_origin") == "frozen_workbook_row" else "manifest_request" if case.get("request") else "fixed_all_records_request"
    if numbers is None and not ChangeScopeResolver._explicit_all(request):
        request_mode = "original_request_requires_semantic_scope_resolution"
    metadata = [{key: record.get(key) for key in ("uri", "list_uri", "index", "number", "type", "target_uris", "state_requirements", "warnings", "blocking_warnings")} for record in records]
    blocking = [{"change_uri": record["uri"], "warnings": record.get("blocking_warnings", [])} for record in records if record.get("blocking_warnings")]
    conflicts = case.get("source_conflicts", [])
    targets = [target for record in records for target in record.get("target_uris", [])]
    report = {
        "source_validation": "conflict" if conflicts else "incomplete" if blocking else "passed",
        "graph_files": [str(path.relative_to(root)).replace("\\", "/") for path in paths],
        "graph_status": client.status(), "record_count": len(records),
        "record_types": dict(Counter(record["type"] or "UNKNOWN" for record in records)),
        "records": metadata, "blocking_source_gaps": blocking,
        "source_conflicts": conflicts,
        "selected_record_uris": sorted(record["uri"] for record in records),
        "change_indices": numbers, "change_list_uri": list_uri,
        "request": request, "request_mode": request_mode,
        "original_manifest_request": case.get("original_manifest_request", case.get("request")),
        "request_protocol": case.get("request_protocol", "workbook"),
        "explicit_target_neighborhood": target_neighborhood(client.graph, targets),
        "engineering_accuracy_measured": False,
    }
    return client, records, report


def validate_result(result: dict[str, Any], expected: list[str]) -> dict[str, Any]:
    """Check source references independently; this is not an engineering oracle."""
    errors = []
    selected = [record.get("uri") for record in result.get("selected_changes", [])]
    if len(selected) != len(set(selected)) or set(selected) != set(expected):
        errors.append("selected_record_scope_mismatch")
    impact = result.get("impact_json", {})
    analyzed = impact.get("analyzed_change_uris", [])
    explained = [entry.get("change_uri") for entry in impact.get("change_analyses", [])]
    exact = set(analyzed) == set(expected) == set(explained) and len(analyzed) == len(set(analyzed)) and len(explained) == len(set(explained))
    rows = {}
    for packet in result.get("evidence_packets", []):
        for number, row in enumerate(packet.get("raw_results", {}).get("results", {}).get("bindings", []), 1):
            rows[f"{packet.get('packet_id')}:R{number}"] = row
        if packet.get("truncated") and result.get("complete"):
            errors.append("complete_result_has_truncated_evidence")
    references = []
    for asset in impact.get("affected_assets", []):
        refs = asset.get("evidence_refs", [])
        for ref in refs:
            references.append(ref)
            if ref not in rows:
                errors.append("missing_cited_source_row")
            elif not any(term.get("type") == "uri" and term.get("value") == asset.get("asset_uri") for term in rows[ref].values()):
                errors.append("asset_not_bound_in_cited_row")
    if result.get("complete") and (not exact or not result.get("consistency_checked") or impact.get("needs_more_evidence") or impact.get("validation_errors") or result.get("early_stop_reasons")):
        errors.append("incomplete_result_certified_complete")
    return {"valid": not errors, "errors": sorted(set(errors)), "exact_record_coverage": exact,
            "cited_reference_count": len(set(references)), "engineering_accuracy_measured": False}


def reusable_result(previous: dict[str, Any] | None, identity: str, case: dict[str, Any]) -> bool:
    return bool(previous and previous.get("run_identity") == identity and previous.get("case_sha256") == case["sha256"]
                and previous.get("status") == "completed" and previous.get("validation", {}).get("valid")
                and previous.get("result_sha256") == digest(canonical(previous.get("result")))
                and validate_result(previous.get("result", {}), previous.get("preflight", {}).get("selected_record_uris", []))["valid"])


class RecordedAgentTeam(AgentTeam):
    def __init__(self, *, usage_sink, **kwargs):
        self.usage_sink = usage_sink
        super().__init__(**kwargs)

    def _invoke(self, agent, text):
        try:
            return super()._invoke(agent, text)
        finally:
            self.usage_sink(self.usage_report)


def execute_live(settings: Settings, client, metadata: dict[str, Any], *, ledger: BudgetLedger,
                 case_id: str, identity: str, usage_sink) -> dict[str, Any]:
    selected = settings.providers["openai"]
    if selected.base_url != "https://api.openai.com/v1":
        raise EvaluationInputError("Published OpenAI prices require the official API endpoint.")
    sync = httpx.Client(transport=BudgetTransport(ledger, case_id, identity, settings.max_output_tokens), follow_redirects=False)
    asynchronous = httpx.AsyncClient(transport=DenyAsyncTransport(), follow_redirects=False)
    try:
        def model_factory(**kwargs):
            return ChatOpenAI(http_client=sync, http_async_client=asynchronous, service_tier="default", store=False, truncation="disabled", **kwargs)

        registry = ModelProviderRegistry(settings, model_factory=model_factory)
        service = CIAService(settings, registry, client,
                             team_factory=lambda **kwargs: RecordedAgentTeam(usage_sink=usage_sink, **kwargs))
        return service.analyze(metadata["request"], provider="openai", model=MODEL,
                               change_indices=metadata["change_indices"], change_list_uri=metadata["change_list_uri"])
    finally:
        sync.close()
        close_disabled_async_client(asynchronous)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--manifest", default="evaluation/scenarios.json")
    result.add_argument("--output-dir", default="tmp/scenario-evaluation")
    result.add_argument("--source-review", default="evaluation/development-source-review.json")
    result.add_argument("--request-protocol", choices=("workbook", "fixed-all-records"), default="workbook",
                        help="Original workbook requests (default), or explicitly label a generic RDF-only protocol")
    result.add_argument("--split", choices=("development", "holdout"), default="development")
    result.add_argument("--cases", help="Comma-separated case IDs from the selected split")
    result.add_argument("--live", action="store_true", help="Explicitly enable budget-guarded paid inference")
    result.add_argument("--skolemize-blank-nodes", action=argparse.BooleanOptionalAction, default=None)
    result.add_argument("--max-model-calls", type=int, default=4)
    result.add_argument("--max-output-tokens", type=int, default=8000)
    result.add_argument("--max-input-characters", type=int, default=300000)
    result.add_argument("--max-total-input-tokens", type=int, default=250000)
    result.add_argument("--max-total-output-tokens", type=int, default=25000)
    result.add_argument("--allow-source-incomplete", action="store_true", help="Permit a paid partial-output probe of preflight source gaps")
    result.add_argument("--write-freeze", help="Explicitly freeze current development code/configuration; performs no inference")
    result.add_argument("--frozen-run", help="Required identity file before any holdout source may be opened")
    return result


def main(argv: list[str] | None = None, *, root: Path = PROJECT_ROOT) -> int:
    args = parser().parse_args(argv)
    root = root.resolve()
    try:
        if args.split == "holdout" and not args.frozen_run:
            raise EvaluationInputError("Holdout sources require explicit --split holdout and --frozen-run.")
        if args.write_freeze and (args.live or args.split != "development"):
            raise EvaluationInputError("Freeze is a development-only action and does not permit --live.")
        if any(n <= 0 for n in (args.max_total_input_tokens, args.max_total_output_tokens)):
            raise EvaluationInputError("Aggregate token limits must be positive.")
        manifest_path = workspace_path(root, args.manifest)
        manifest, cases = load_manifest(manifest_path, args.split, args.cases)
        reviewed, review_hash = load_source_review(workspace_path(root, args.source_review), manifest_path, manifest)
        if (args.live or args.write_freeze or args.split == "holdout") and (
                review_hash is None or set(reviewed) != {case["id"] for case in manifest["cases"] if case["split"] == "development"}):
            raise EvaluationInputError("Live evaluation and freeze/holdout access require a complete matching development source review.")
        if review_hash is not None and args.split == "development":
            if any(case["id"] not in reviewed for case in cases):
                raise EvaluationInputError("Selected development cases are absent from the source review.")
            cases = [{**case, "source_conflicts": reviewed[case["id"]].get("source_conflicts", [])} for case in cases]
        # Reading settings never prints values or contacts a provider. Offline
        # preflight never constructs a model or calls a provider status endpoint.
        settings = replace(Settings.from_env(root), default_provider="openai", analysis_cache_size=0,
                           max_model_calls=args.max_model_calls, llm_retries=0,
                           max_output_tokens=args.max_output_tokens, max_input_characters=args.max_input_characters)
        identity, frozen = run_identity(root, manifest, settings, args, review_hash)
        if args.frozen_run:
            prior = json.loads(workspace_path(root, args.frozen_run).read_text(encoding="utf-8"))
            if prior.get("development_frozen") is not True or prior.get("identity") != identity:
                raise EvaluationInputError("Frozen manifest, implementation, or configuration identity does not match.")
        if args.write_freeze:
            # Validate common graph hashes; holdout snapshots remain unopened.
            for source in manifest["supporting_graphs"]:
                checked_source(root, source)
            write_json(workspace_path(root, args.write_freeze), {"development_frozen": True, "identity": identity, **frozen,
                       "created_utc": datetime.now(timezone.utc).isoformat(), "engineering_accuracy_measured": False})
            print(json.dumps({"stage": "frozen", "identity": identity}))
            return 0
        output = workspace_path(root, args.output_dir)
        phase = "live" if args.live else "preflight"
        summary = {"schema_version": 1, "stage": phase, "split": args.split, "run_identity": identity,
                   "request_protocol": args.request_protocol,
                   "configuration": frozen["configuration"], "cases": [], "new_input_tokens": 0,
                   "new_output_tokens": 0, "new_model_calls": 0, "stop_reason": None,
                   "engineering_accuracy_measured": False}
        ledger = BudgetLedger(root / "tmp" / "scenario-evaluation" / "budget.json") if args.live else None
        holdout = HoldoutAttempts(root) if args.split == "holdout" else None
        if holdout is not None:
            holdout.assert_identity(identity)
        for case in cases:
            case_dir = output / identity / phase / case["id"]
            result_path = case_dir / "result.json"
            # Consult the canonical registry before touching a holdout source.
            # An output directory or a new freeze cannot make a consumed case
            # independent again. Previously measured results may be read only.
            if holdout is not None and (attempt := holdout.prior(case)) is not None:
                prior_path = workspace_path(root, attempt["result_path"])
                prior_record = json.loads(prior_path.read_text(encoding="utf-8")) if prior_path.is_file() else None
                reused = reusable_result(prior_record, identity, case)
                summary["cases"].append({"id": case["id"],
                                         "status": "reused_identical_run" if reused else "holdout_already_attempted",
                                         "new_model_calls": 0, "prior_run_identity": attempt["run_identity"],
                                         "original_usage": prior_record.get("usage") if prior_record else None,
                                         "result_path": str(prior_path.relative_to(root)), "source_reopened": False})
                continue
            previous = None
            if result_path.is_file():
                previous = json.loads(result_path.read_text(encoding="utf-8"))
            if holdout is not None and previous is not None:
                # Adopt evidence of a legacy attempt into the canonical
                # registry instead of rerunning it after an upgrade.
                holdout.reserve(case, previous.get("run_identity", identity), result_path, previous.get("stage", phase))
                holdout.finish(case["id"], previous.get("status", "legacy_attempt"))
                summary["cases"].append({"id": case["id"], "status": "holdout_already_attempted", "new_model_calls": 0,
                                         "result_path": str(result_path.relative_to(root)), "source_reopened": False})
                continue
            if holdout is None and reusable_result(previous, identity, case):
                checked_source(root, case)
                for source in manifest["supporting_graphs"]:
                    checked_source(root, source)
                summary["cases"].append({"id": case["id"], "status": "reused_identical_run", "new_model_calls": 0,
                                         "original_usage": previous.get("usage"), "result_path": str(result_path.relative_to(root))})
                continue
            if summary["new_input_tokens"] >= args.max_total_input_tokens or summary["new_output_tokens"] >= args.max_total_output_tokens:
                summary["stop_reason"] = "aggregate_reported_token_limit"
                break
            if holdout is not None:
                holdout.reserve(case, identity, result_path, phase)
            record = {"id": case["id"], "run_identity": identity, "case_sha256": case["sha256"], "stage": phase,
                      "request_protocol": args.request_protocol,
                      "status": "started", "usage": None, "created_utc": datetime.now(timezone.utc).isoformat()}
            write_json(result_path, record)

            def save_usage(usage):
                record["usage"] = usage
                write_json(result_path, record)

            started = time.monotonic()
            try:
                case = {**case, "original_manifest_request": case.get("request"), "request_protocol": args.request_protocol}
                if args.request_protocol == "fixed-all-records":
                    case["request"] = DEFAULT_REQUEST
                elif args.split == "holdout":
                    # This function must remain after both freeze validation
                    # and the irreversible local attempt reservation.
                    case["request"] = workbook_request(root, manifest, case)
                    case["request_origin"] = "frozen_workbook_row"
                elif not isinstance(case.get("request"), str) or not case["request"].strip():
                    raise EvaluationInputError("The original-request protocol requires a development manifest request.")
                client, records, metadata = preflight(root, case, manifest["supporting_graphs"], args.skolemize_blank_nodes)
                record["preflight"] = metadata
                record["status"] = {"passed": "preflight_passed", "incomplete": "source_incomplete", "conflict": "source_conflict"}[metadata["source_validation"]]
                write_json(result_path, record)
                if args.live and (metadata["source_validation"] == "passed" or (metadata["source_validation"] == "incomplete" and args.allow_source_incomplete)):
                    record["status"] = "inference_started"
                    write_json(result_path, record)
                    result = execute_live(settings, client, metadata, ledger=ledger, case_id=case["id"], identity=identity, usage_sink=save_usage)
                    record.update(status="completed", result=result, usage=result.get("usage"),
                                  result_sha256=digest(canonical(result)),
                                  validation=validate_result(result, metadata["selected_record_uris"]))
                elif not args.live:
                    record["usage"] = {"model_calls": 0, "usage_available": True, "usage_complete": True,
                                       "totals": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}}
            except KeyboardInterrupt:
                record.update(status="interrupted", error_type="KeyboardInterrupt")
                raise
            except Exception as error:
                # Never serialize provider/SDK exception messages or tracebacks.
                record.update(status="failed", error_type=type(error).__name__)
                if isinstance(error, EvaluationInputError):
                    record["input_error"] = str(error)
            finally:
                record["elapsed_seconds"] = round(time.monotonic() - started, 3)
                write_json(result_path, record)
                if holdout is not None:
                    holdout.finish(case["id"], record["status"])
            usage = record.get("usage") or {}
            totals = usage.get("totals") or {}
            summary["new_model_calls"] += usage.get("model_calls") or 0
            for field in ("input_tokens", "output_tokens"):
                if type(totals.get(field)) is int:
                    summary["new_" + field] += totals[field]
            summary["cases"].append({"id": case["id"], "status": record["status"],
                                     "result_path": str(result_path.relative_to(root)),
                                     "source_validation": record.get("preflight", {}).get("source_validation"),
                                     "validation": record.get("validation"), "usage": usage})
            print(json.dumps({"id": case["id"], "stage": phase, "status": record["status"],
                              "model_calls": usage.get("model_calls", 0)}, ensure_ascii=False), flush=True)
            if args.live and (record["status"] == "failed" or (usage.get("model_calls", 0) and not usage.get("usage_complete"))):
                summary["stop_reason"] = "failure_or_unknown_usage_requires_review"
                break
        if ledger is not None:
            summary["budget"] = ledger.report()
        write_json(output / "summary.json", summary)
        return 1 if any(case["status"] in {"failed", "holdout_already_attempted"} for case in summary["cases"]) else 0
    except (EvaluationInputError, EvaluationBudgetError, OSError, ValueError, KeyError, TypeError) as error:
        safe = str(error) if isinstance(error, EvaluationInputError) else type(error).__name__
        print(json.dumps({"stage": "rejected_before_inference", "error": safe}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
