"""Bounded, injectable agent roles for planning, retrieval, and CIA."""

from __future__ import annotations

import copy
import json
import math
import re
import time
from dataclasses import dataclass
from threading import RLock
from typing import Any, Callable

from pyparsing import ParseResults
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.parserutils import CompValue

from .evidence import EvidenceStore, _result_rows, _is_source_file_iri, is_resource_uri
from .prompts import IMPACT_AGENT_PROMPT, ORCHESTRATOR_PROMPT, SPARQL_AGENT_PROMPT
from .query import QueryProcessor, QueryValidationError
from .schema import lookup_schema
from .usage import AgentBudgetExceededError, ModelUsageCallback, UsageTracker


class AgentError(RuntimeError):
    """A safe public error for an inference/agent failure."""


class RateLimitError(AgentError):
    """A bounded provider retry was exhausted."""


class QuotaExceededError(AgentError):
    """Provider quota is exhausted; retries cannot repair it."""


class QueryGenerationError(AgentError):
    """The query specialist could not retrieve validated evidence."""


def normalize_content(content: Any) -> str:
    """Read text from LangChain string or structured content-block messages."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = []
        for block in content:
            if isinstance(block, str):
                texts.append(block)
            elif isinstance(block, dict) and isinstance(block.get("type"), str) and block["type"] in {"text", "output_text"}:
                text = block.get("text")
                if isinstance(text, str):
                    texts.append(text)
                elif isinstance(text, dict) and isinstance(text.get("value"), str):
                    texts.append(text["value"])
        return "\n".join(texts)
    return ""


def parse_agent_json(content: Any) -> dict[str, Any]:
    """Decode an actual JSON object, including braces inside string values."""
    text = normalize_content(content).strip()
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            parsed, _ = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise AgentError("The agent did not return a valid JSON object.")


def _catalog_source_file_uris(catalog_context: str) -> set[str]:
    """Read opaque file identities only from the resolver's catalog schema.

    ChangeScopeResolver supplies this JSON from actual repository records and
    still checks exact final membership. Model prose and nested URI-like text
    cannot expand the permissions of asset or graph tools.
    """
    try:
        catalog = json.loads(catalog_context)
    except (TypeError, ValueError, RecursionError):
        return set()
    fields = {"uri", "list_uri", "number", "type", "target_uris", "target_labels", "state_differences"}
    if not isinstance(catalog, list):
        return set()
    for record in catalog:
        if (
            not isinstance(record, dict) or set(record) != fields
            or not (is_resource_uri(record.get("uri")) or _is_source_file_iri(record.get("uri")))
            or not (record["list_uri"] is None or isinstance(record["list_uri"], str))
            or not (record["number"] is None or type(record["number"]) is int and record["number"] > 0)
            or not (record["type"] is None or isinstance(record["type"], str))
            or not isinstance(record["target_uris"], list)
            or not all(isinstance(uri, str) for uri in record["target_uris"])
            or not isinstance(record["target_labels"], dict)
            or not all(isinstance(uri, str) and isinstance(labels, list) and all(isinstance(label, str) for label in labels)
                       for uri, labels in record["target_labels"].items())
            or not isinstance(record["state_differences"], list)
        ):
            return set()
    return {record["uri"] for record in catalog if _is_source_file_iri(record["uri"])}


def _valid_correction_candidate(value: Any) -> bool:
    """Check the full JSON contract; source/scope validation remains separate."""
    if not isinstance(value, dict):
        return False
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        return False
    if not isinstance(value.get("impact_level"), str) or value["impact_level"] not in {"LOW", "MEDIUM", "HIGH", "UNKNOWN"}:
        return False
    if not isinstance(value.get("needs_more_evidence"), bool):
        return False
    for name in ("direct_impact", "indirect_impact", "evidence_summary", "recommendation"):
        if not isinstance(value.get(name), str):
            return False
    if not isinstance(value.get("analyzed_change_uris"), list) or not all(isinstance(uri, str) for uri in value["analyzed_change_uris"]):
        return False
    for name, fields in (("change_analyses", ("change_uri", "impact_summary")), ("missing_information", ("information_needed", "why_needed", "retrieval_task_for_sparql_agent"))):
        if not isinstance(value.get(name), list) or not all(isinstance(item, dict) and all(isinstance(item.get(field), str) for field in fields) for item in value[name]):
            return False
    if not isinstance(value.get("affected_assets"), list):
        return False
    for asset in value["affected_assets"]:
        if not isinstance(asset, dict) or not all(isinstance(asset.get(name), str) for name in ("asset_uri", "asset_name", "impact_kind", "evidence_status")):
            return False
        if asset["impact_kind"] not in {"DIRECT", "INDIRECT"} or asset["evidence_status"] not in {"CONFIRMED", "SUPPORTED", "DERIVED", "NOT_ESTABLISHED"}:
            return False
        if not isinstance(asset.get("evidence_refs"), list) or not all(isinstance(reference, str) for reference in asset["evidence_refs"]):
            return False
    return True


def _error_kind(exc: Exception) -> str:
    text = str(exc).casefold()
    if any(marker in text for marker in ("insufficient_quota", "user_quota_exceeded", "exceeded your current quota", "quota exceeded")):
        return "quota"
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict) and isinstance(error.get("code"), str) and error["code"] in {"insufficient_quota", "user_quota_exceeded"}:
            return "quota"
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    if status == 429 or any(marker in text for marker in ("rate_limit", "rate limit", "429")):
        return "rate_limit"
    return "other"


@dataclass
class RetryPolicy:
    retries: int = 2
    base_delay: float = 2
    max_delay: float = 8
    sleep: Callable[[float], Any] = time.sleep

    def __post_init__(self) -> None:
        if isinstance(self.retries, bool) or not isinstance(self.retries, int) or self.retries < 0:
            raise ValueError("retries must be a non-negative integer.")
        if any(isinstance(delay, bool) or not isinstance(delay, (int, float)) or not math.isfinite(delay) or delay < 0 or delay > 60 for delay in (self.base_delay, self.max_delay)):
            raise ValueError("Retry delays must be finite values between 0 and 60 seconds.")

    def run(self, operation: Callable[[], Any]) -> Any:
        for attempt in range(self.retries + 1):
            try:
                return operation()
            except Exception as exc:
                if isinstance(exc, AgentBudgetExceededError):
                    raise
                kind = _error_kind(exc)
                if kind == "quota":
                    raise QuotaExceededError("Inference quota is exhausted for the selected provider.") from None
                if kind == "rate_limit":
                    if attempt < self.retries:
                        self.sleep(min(self.max_delay, self.base_delay * (2 ** attempt)))
                        continue
                    raise RateLimitError("Inference rate limit reached; retry later.") from None
                # SDK messages may contain credentials, headers or request data.
                raise AgentError("The selected inference provider could not complete the agent request.") from None


def _agent_factory(**kwargs: Any) -> Any:
    from langchain.agents import create_agent

    return create_agent(**kwargs)


def _contains_result_slice(value: Any) -> bool:
    """Inspect parsed syntax, so LIMIT inside a literal is ordinary data."""
    if isinstance(value, CompValue):
        return value.name == "LimitOffsetClauses" or any(_contains_result_slice(item) for item in value.values())
    if isinstance(value, (list, tuple, ParseResults)):
        return any(_contains_result_slice(item) for item in value)
    return False


class AgentTeam:
    """The paper's A_O, A_Q and A_CIA specialists, sharing one evidence store.

    CIAService owns the evidence loop. A_Q has no execution tool: validation and
    one actual graph execution occur in retrieve(), including bounded repairs.
    A_CIA's dependency tool writes into this same store before returning IDs.
    """

    def __init__(
        self,
        settings: Any,
        registry: Any,
        graph_client: Any,
        provider: str,
        model: str,
        store: EvidenceStore,
        agent_factory: Callable[..., Any] | None = None,
        retry_policy: RetryPolicy | None = None,
        query_processor: QueryProcessor | None = None,
        max_plan_tasks: int = 3,
    ) -> None:
        if isinstance(max_plan_tasks, bool) or not isinstance(max_plan_tasks, int) or max_plan_tasks < 1:
            raise ValueError("max_plan_tasks must be a positive integer.")
        self.settings = settings
        self.graph_client = graph_client
        self.store = store
        self.provider = provider
        self.model = model
        self.max_plan_tasks = min(max_plan_tasks, settings.max_agent_steps)
        self.max_total_rows = min(1000, settings.max_agent_steps * store.max_rows)
        self.retry_policy = retry_policy or RetryPolicy(retries=settings.llm_retries)
        self.query_processor = query_processor or QueryProcessor()
        self.user_request = ""
        self.change_context = ""
        self.consistency_checked = False
        self.consistency_issues: list[str] = []
        self.consistency_error = ""
        self.correction_candidate: dict[str, Any] | None = None
        self.corrected_issues: list[str] = []
        self.correction_error = ""
        self.correction_accepted = False
        self.last_analysis_packet_count = 0
        self.retrieval_diagnostics: list[dict[str, Any]] = []
        self.usage_tracker = UsageTracker(
            getattr(settings, "max_model_calls", 16), provider, model,
            max_input_characters=getattr(settings, "max_input_characters", 300_000),
        )
        self._query_lock = RLock()
        self._recorded_queries: dict[str, dict[str, Any]] = {}
        self._retrieved_tasks: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._query_cache_hits = 0
        self._task_cache_hits = 0
        create = agent_factory or _agent_factory
        selected_model = registry.create_model(provider, model)
        try:
            self.orchestrator = create(model=selected_model, tools=[], system_prompt=ORCHESTRATOR_PROMPT)
            self.query_agent = create(model=selected_model, tools=[lookup_schema], system_prompt=SPARQL_AGENT_PROMPT)
            self.impact_agent = create(model=selected_model, tools=[self.inspect_dependencies], system_prompt=IMPACT_AGENT_PROMPT)
        except Exception:
            raise AgentError("Could not initialize the agent team for the selected model.") from None

    def _invoke(self, agent: Any, text: str) -> str:
        stage = (
            "query_generation" if agent is self.query_agent else "impact_analysis"
            if agent is self.impact_agent else "consistency_review"
            if text.startswith("TASK=FINAL_CONSISTENCY") else "scope_resolution"
            if text.startswith("TASK=RESOLVE_SCOPE") else "planning"
        )

        def invoke():
            self.usage_tracker.ensure_available()
            self.usage_tracker.ensure_input_characters(len(text))
            callback = ModelUsageCallback(self.usage_tracker, stage)
            try:
                value = agent.invoke(
                    {"messages": [{"role": "user", "content": text}]},
                    config={"recursion_limit": self.settings.max_agent_steps, "callbacks": [callback]},
                )
            except Exception:
                if not callback.seen_model_start:
                    self.usage_tracker.fallback(stage, failed=True, input_characters=len(text))
                raise
            if not callback.seen_model_start:
                self.usage_tracker.fallback(stage, value.get("messages") if isinstance(value, dict) else None, input_characters=len(text))
            return value

        result = self.retry_policy.run(invoke)
        messages = result.get("messages") if isinstance(result, dict) else None
        if not isinstance(messages, (list, tuple)) or not messages:
            raise AgentError("The agent returned no response message.")
        last = messages[-1]
        content = last.get("content") if isinstance(last, dict) else getattr(last, "content", None)
        text = normalize_content(content).strip()
        if not text:
            raise AgentError("The agent returned no text response.")
        return text

    @property
    def usage_report(self) -> dict[str, Any]:
        return {
            **self.usage_tracker.report,
            "query_cache_hits": self._query_cache_hits,
            "task_cache_hits": self._task_cache_hits,
        }

    def _scope(self) -> str:
        return f"ORIGINAL_USER_REQUEST:\n{self.user_request}\n\nSELECTED_CHANGE_CONTEXT:\n{self.change_context or 'No change records explicitly selected.'}"

    def resolve_scope(self, user_request: str, catalog_context: str = "") -> dict[str, Any]:
        """Use A_O to identify intent; the service verifies exact catalog membership."""
        self.user_request = user_request
        self.change_context = ""
        parsed = parse_agent_json(self._invoke(
            self.orchestrator,
            f"TASK=RESOLVE_SCOPE\nORIGINAL_USER_REQUEST:\n{user_request}\n\n"
            f"COMPACT_CHANGE_RECORD_CATALOG:\n{catalog_context or 'No change records in the catalog.'}\n"
            "Resolve intent without querying the graph or assuming all records are selected.",
        ))
        mode, uris = parsed.get("mode"), parsed.get("change_uris")
        source_file_uris = _catalog_source_file_uris(catalog_context)
        if (
            not isinstance(mode, str) or mode not in {"CIA", "INFORMATIONAL", "NEEDS_SELECTION"}
            or not isinstance(uris, list) or not all(
                is_resource_uri(uri) or isinstance(uri, str) and uri in source_file_uris for uri in uris
            )
            or (mode == "CIA" and not uris) or (mode != "CIA" and uris)
        ):
            raise AgentError("The orchestration agent returned an invalid change-scope decision.")
        return {"mode": mode, "change_uris": list(dict.fromkeys(uris))}

    def plan(self, user_request: str, change_context: str = "") -> list[str]:
        self.user_request = user_request
        self.change_context = change_context
        content = self._invoke(
            self.orchestrator,
            f"TASK=PLAN\nMAX_TASKS={self.max_plan_tasks}\n{self._scope()}\n"
            f"ALREADY_RECORDED_EVIDENCE_PACKETS: {len(self.store.packets)}\n"
            "The selected context and source packets already contain resolved record identity, operation, "
            "ordered target references and technical state deltas. Do not retrieve that information again. "
            "Determine only missing minimum-sufficient requirements, prioritizing explicit AML dependency "
            "connections anchored at the verified target URIs. Avoid joining the entire AAS model to AML.",
        )
        parsed = parse_agent_json(content)
        tasks = parsed.get("retrieval_tasks")
        if not isinstance(tasks, list):
            raise AgentError("The orchestration agent returned an invalid retrieval plan.")
        unique = {}
        for task in tasks:
            if isinstance(task, str) and task.strip():
                task = task.strip()
                unique.setdefault(re.sub(r"\s+", " ", task.casefold()), task)
        if not unique:
            raise AgentError("The orchestration agent returned an empty retrieval plan.")
        return list(unique.values())[:self.max_plan_tasks]

    def _repair_error(self, exc: Exception) -> str:
        text = str(exc)
        for configured in getattr(self.settings, "providers", {}).values():
            key = getattr(configured, "api_key", "")
            if key:
                text = text.replace(key, "[REDACTED]")
        text = re.sub(r"(?i)(bearer\s+)[^\s,;]+", r"\1[REDACTED]", text)
        text = re.sub(r"sk-(?:proj-)?[A-Za-z0-9_-]{8,}", "[REDACTED]", text)
        return text[:1200] or type(exc).__name__

    def _execute_query(self, query: str) -> dict[str, Any]:
        bounded = getattr(self.graph_client, "execute_bounded", None)
        if callable(bounded):
            return bounded(query, timeout=self.settings.graphdb_timeout)
        return self.graph_client.execute(query)

    def _fetch_recorded_query(self, query: str, source_task: str) -> tuple[dict[str, Any], bool]:
        """Reuse exact successful queries inside this immutable request scope."""
        with self._query_lock:
            if query in self._recorded_queries:
                self._query_cache_hits += 1
                return copy.deepcopy(self._recorded_queries[query]), True
            raw = self._execute_query(query)
            packet = self._record_result(query, raw, source_task=source_task)
            self._recorded_queries[query] = copy.deepcopy(packet)
            return packet, False

    def _validate_generated_query(self, content: str) -> str:
        query = self.query_processor.prepare(content)
        self.query_processor.validate_scope(
            query,
            require_local_anchors=callable(getattr(self.graph_client, "execute_bounded", None)),
        )
        if _contains_result_slice(parseQuery(query)):
            raise QueryValidationError(
                "Model-generated LIMIT/OFFSET would hide omitted evidence. Remove all result slices, "
                "including in subqueries; narrow the query by explicit target or relationship instead."
            )
        return query

    def retrieve_prepared(self, task: str, query: str) -> dict[str, Any]:
        """Execute a deterministic graph path with the normal evidence safeguards."""
        started = time.monotonic()
        try:
            query = self._validate_generated_query(query)
            packet, reused = self._fetch_recorded_query(query, source_task=task)
            elapsed = round(time.monotonic() - started, 3)
            self.retrieval_diagnostics.append({"attempt": 1, "kind": "prepared", "query": query, "status": "cache_hit" if reused else "ok", "model_seconds": 0.0, "graph_seconds": elapsed, "elapsed_seconds": elapsed, "row_count": packet["total_row_count"]})
            return packet
        except Exception as exc:
            self.retrieval_diagnostics.append({"attempt": 1, "kind": "prepared", "query": query, "status": "failed", "error": self._repair_error(exc), "model_seconds": 0.0, "elapsed_seconds": round(time.monotonic() - started, 3)})
            raise QueryGenerationError("The prepared graph retrieval could not return complete validated evidence.") from None

    def retrieve(self, task: str) -> dict[str, Any]:
        task_key = (self.user_request, self.change_context, task.strip())
        if task_key in self._retrieved_tasks:
            self._task_cache_hits += 1
            packet = copy.deepcopy(self._retrieved_tasks[task_key])
            self.retrieval_diagnostics.append({"attempt": 0, "kind": "task", "status": "cache_hit", "model_seconds": 0.0, "graph_seconds": 0.0, "elapsed_seconds": 0.0, "row_count": packet["total_row_count"], "packet_ids": packet["packet_ids"]})
            return packet
        repair = ""
        for attempt in range(self.settings.max_query_attempts):
            started = time.monotonic()
            query = ""
            text = f"{self._scope()}\n\nQUERY_TASK:\n{task}\nReturn one read-only SPARQL query."
            if repair:
                text += f"\n\nPREVIOUS_QUERY_ERROR:\n{repair}\nRepair the query while preserving the original task and selected change scope."
            content = self._invoke(self.query_agent, text)
            model_seconds = time.monotonic() - started
            graph_seconds = 0.0
            try:
                query = self._validate_generated_query(content)
                graph_started = time.monotonic()
                packet, reused = self._fetch_recorded_query(query, source_task=task)
                graph_seconds = time.monotonic() - graph_started
                self._retrieved_tasks[task_key] = copy.deepcopy(packet)
                self.retrieval_diagnostics.append({"attempt": attempt + 1, "query": query, "status": "cache_hit" if reused else "ok", "model_seconds": round(model_seconds, 3), "graph_seconds": round(graph_seconds, 3), "row_count": packet["total_row_count"], "elapsed_seconds": round(time.monotonic() - started, 3)})
                return packet
            except Exception as exc:
                repair = self._repair_error(exc)
                self.retrieval_diagnostics.append({"attempt": attempt + 1, "query": query, "status": "failed", "error": repair, "model_seconds": round(model_seconds, 3), "graph_seconds": round(graph_seconds, 3), "elapsed_seconds": round(time.monotonic() - started, 3)})
        raise QueryGenerationError(
            f"Could not retrieve validated SPARQL evidence after {self.settings.max_query_attempts} attempts."
        ) from None

    def _record_result(self, query: str, raw: dict[str, Any], source_task: str) -> dict[str, Any]:
        """Partition a complete result before registration; never retain a failed partial result."""
        rows, ask = _result_rows(raw)
        if len(rows) > self.max_total_rows:
            raise QueryValidationError(
                f"The query returned {len(rows)} rows, exceeding evidence capacity {self.max_total_rows}. "
                "Narrow retrieval by the selected target and explicit relationship; do not use LIMIT/OFFSET."
            )
        if ask or len(rows) <= self.store.max_rows:
            packet = self.store.add(query, raw, source_task=source_task)
            return {**packet, "packet_ids": [packet["packet_id"]], "total_row_count": len(rows)}
        packets = []
        for start in range(0, len(rows), self.store.max_rows):
            page = copy.deepcopy(raw)
            page["results"]["bindings"] = rows[start:start + self.store.max_rows]
            task = f"{source_task} [returned rows {start + 1}-{min(start + self.store.max_rows, len(rows))} of {len(rows)}]"
            packets.append(self.store.add(query, page, source_task=task))
        return {**packets[0], "packet_ids": [packet["packet_id"] for packet in packets], "total_row_count": len(rows)}

    def inspect_dependencies(self, resource_uri: str) -> str:
        """Retrieve explicit RDF relationships for a URI and return recorded Qn:Rn evidence."""
        if not is_resource_uri(resource_uri):
            return "ERROR: Dependency inspection requires an absolute, safe resource URI."
        query = f"""PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?resource ?direction ?predicate ?related ?label
WHERE {{
  BIND(<{resource_uri}> AS ?resource)
  {{ ?resource ?predicate ?related . BIND("OUTGOING" AS ?direction) }}
  UNION
  {{ ?related ?predicate ?resource . BIND("INCOMING" AS ?direction) }}
  OPTIONAL {{ ?related rdfs:label ?label }}
}}
LIMIT {self.max_total_rows + 1}
"""
        try:
            query = self.query_processor.prepare(query)
            packet, _ = self._fetch_recorded_query(query, source_task=f"Inspect explicit dependencies of {resource_uri}")
            return "RECORDED EVIDENCE " + ", ".join(packet["packet_ids"]) + "\n" + self.store.context(packet_ids=packet["packet_ids"])
        except QueryValidationError:
            self.store.mark_incomplete(
                "Controlled dependency retrieval exceeded evidence capacity.",
                f"Retrieve narrower relationships for <{resource_uri}> and explicitly establish the remaining dependency coverage without LIMIT/OFFSET.",
            )
            return (
                "ERROR: Dependency evidence exceeds the bounded evidence capacity. No partial evidence was recorded. "
                "Request narrower target/relationship retrieval; omitted bindings prevent a complete analysis."
            )
        except Exception:
            return "ERROR: Could not retrieve dependency evidence from the configured graph."

    def analyze(self, user_request: str, change_context: str = "") -> dict[str, Any]:
        self.user_request = user_request
        self.change_context = change_context
        content = self._invoke(
            self.impact_agent,
            f"{self._scope()}\n\nACTUAL_EVIDENCE_PACKETS:\n{self.store.context()}\n\nAnalyze all current evidence and return the required JSON object.",
        )
        # Includes evidence added by inspect_dependencies during this invocation.
        self.last_analysis_packet_count = len(self.store.packets)
        return parse_agent_json(content)

    def _deterministic_summary(self, impact: dict[str, Any], rounds: int) -> str:
        assets = impact.get("affected_assets", [])
        assets = assets if isinstance(assets, list) else []
        direct = sum(isinstance(asset, dict) and asset.get("impact_kind") == "DIRECT" for asset in assets)
        indirect = sum(isinstance(asset, dict) and asset.get("impact_kind") == "INDIRECT" for asset in assets)
        level = impact.get("impact_level")
        level = level if isinstance(level, str) and level in {"LOW", "MEDIUM", "HIGH", "UNKNOWN"} else "UNKNOWN"
        unresolved = impact.get("needs_more_evidence") is not False or bool(self.consistency_issues) or not self.consistency_checked
        consistency = "flagged issues" if self.consistency_issues else (
            "corrected and validated" if self.correction_accepted and self.consistency_checked
            else "passed" if self.consistency_checked else "unavailable"
        )
        return (
            f"Impact level: {level}. Recorded affected assets: {len(assets)} "
            f"({direct} direct, {indirect} indirect). Additional evidence required: {'yes' if unresolved else 'no'}. "
            f"Analysis rounds: {rounds}. Evidence packets: {len(self.store.packets)}. "
            f"Orchestrator consistency check: {consistency}."
        )

    def summarize(self, user_request: str, impact: dict[str, Any], rounds: int) -> str:
        self.user_request = user_request
        self.consistency_checked = False
        self.consistency_issues = []
        self.consistency_error = ""
        self.correction_candidate = None
        self.corrected_issues = []
        self.correction_error = ""
        self.correction_accepted = False
        try:
            content = self._invoke(
                self.orchestrator,
                f"TASK=FINAL_CONSISTENCY\n{self._scope()}\n\nANALYSIS_ROUNDS: {rounds}\n"
                f"VALIDATED_IMPACT:\n{json.dumps(impact, ensure_ascii=False)}\n\n"
                f"ACTUAL_EVIDENCE_PACKETS:\n{self.store.context()}\n"
                "Check completeness, consistency, citation interpretation and exact selected-record coverage. Return only the final consistency JSON object.",
            )
            checked = parse_agent_json(content)
            issues = checked.get("issues")
            if not isinstance(checked.get("consistent"), bool) or not isinstance(issues, list) or not all(isinstance(issue, str) for issue in issues):
                raise AgentError("The orchestration agent returned an invalid consistency review.")
            self.consistency_checked = True
            self.consistency_issues = [issue.strip() for issue in issues if issue.strip()]
            if not checked["consistent"] and not self.consistency_issues:
                self.consistency_issues = ["The orchestration agent could not establish final consistency."]
            candidate = checked.get("corrected_impact")
            if candidate is not None:
                if checked["consistent"] or not any(issue.strip() for issue in issues):
                    self.correction_error = "An unsolicited correction cannot replace an already consistent analysis or an unexplained review failure."
                elif not _valid_correction_candidate(candidate):
                    self.correction_error = "The orchestration correction did not satisfy the impact JSON contract; original review issues remain unresolved."
                else:
                    # Do not mutate or certify the original impact. CIAService
                    # must validate provenance, exact scope and source gaps
                    # before it can choose to adopt this separate candidate.
                    self.correction_candidate = copy.deepcopy(candidate)
                    self.corrected_issues = list(self.consistency_issues)
        except Exception:
            self.consistency_error = "Final orchestration review was unavailable; the deterministic evidence-based summary is retained."
        # Do not add unconstrained model prose to already validated impact claims.
        return self._deterministic_summary(impact, rounds)
