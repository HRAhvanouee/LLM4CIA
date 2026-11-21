"""Bounded, request-local orchestration of the paper's CIA evidence loop."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from .agents import AgentTeam, AgentBudgetExceededError, QueryGenerationError
from .cache import AnalysisCache, request_key
from .changes import AASChangeRepository
from .config import Settings
from .evidence import EvidenceStore
from .graph import GraphClient
from .presentation import ImpactPresenter, without_row_references
from .providers import ModelProviderRegistry
from .selection import ChangeSelector
from .scope import ChangeScopeResolver
from .retrieval import standard_plan


def _task_key(task: str) -> str:
    return re.sub(r"\s+", " ", task.strip().casefold())


class CIAService:
    """Coordinate independent collaborators; retain no mutable per-run state."""

    def __init__(
        self,
        settings: Settings,
        registry: ModelProviderRegistry,
        graph_client: GraphClient,
        team_factory: Callable[..., Any] | None = None,
        change_repository: Any = None,
        presenter: ImpactPresenter | None = None,
    ):
        self.settings = settings
        self.registry = registry
        self.graph_client = graph_client
        self.team_factory = team_factory or AgentTeam
        self.change_repository = change_repository or AASChangeRepository(graph_client)
        self.presenter = presenter or ImpactPresenter()
        self.cache = AnalysisCache(settings.analysis_cache_size, settings.analysis_cache_ttl)

    @staticmethod
    def _retrieve(team: Any, store: EvidenceStore, task: str) -> bool:
        try:
            team.retrieve(task)
            return True
        except QueryGenerationError:
            store.mark_incomplete(
                "A required graph retrieval exhausted its repair or query-time budget.",
                "Retrieve narrower explicit evidence for this unresolved requirement: " + task,
            )
            return False

    @staticmethod
    def _require_more(impact: dict[str, Any], message: str, task: str) -> None:
        impact["needs_more_evidence"] = True
        missing = impact.setdefault("missing_information", [])
        item = {
            "information_needed": message,
            "why_needed": "The requested analysis must remain complete, scoped and traceable.",
            "retrieval_task_for_sparql_agent": task,
        }
        if item not in missing:
            missing.append(item)

    def _scope_check(self, impact: dict[str, Any], records: list[dict[str, Any]]) -> None:
        expected = {record["uri"] for record in records}
        uris = impact.get("analyzed_change_uris", [])
        analyses = impact.get("change_analyses", [])
        reported = set(uris) if isinstance(uris, list) and all(isinstance(uri, str) for uri in uris) else set()
        explained = {
            item["change_uri"] for item in analyses
            if isinstance(item, dict) and isinstance(item.get("change_uri"), str)
            and isinstance(item.get("impact_summary"), str) and item["impact_summary"].strip()
        } if isinstance(analyses, list) else set()
        if reported != expected or explained != expected:
            # Keep diagnostics explicit, and remove claims about unrequested
            # change records from the displayed per-change analysis.
            impact["analyzed_change_uris"] = sorted(reported & expected)
            impact["change_analyses"] = [
                item for item in analyses
                if isinstance(item, dict) and item.get("change_uri") in expected
            ] if isinstance(analyses, list) else []
            self._require_more(
                impact,
                "Per-change coverage does not exactly match the selected change records.",
                "Verify each selected record independently, using only these record URIs: " + ", ".join(sorted(expected)),
            )

    @staticmethod
    def _record_context(records: list[dict[str, Any]]) -> str:
        if not records:
            return "No formalized AAS change records are selected. Answer the original informational request; do not invent a change operation, change record or target."
        descriptions = [{
            key: record.get(key) for key in (
                "uri", "list_uri", "index", "number", "type", "target_terms",
                "target_keys", "target_uris", "target_resolutions", "state_differences", "state_requirements", "relation_lists", "warnings", "blocking_warnings",
            )
        } for record in records]
        return (
            "IMMUTABLE REQUESTED CHANGE SCOPE (one-based number = explicit aas:index + 1):\n"
            + json.dumps(descriptions, ensure_ascii=False)
            + "\nAnalyze every selected change separately. Do not add or substitute other change records. "
            "Other engineering assets may still be affected dependencies. Cite evidence packet row IDs."
        )

    def _record_evidence(self, store: EvidenceStore, records: list[dict[str, Any]]) -> None:
        store.set_selected_change_uris(record["uri"] for record in records)
        for record in records:
            facts = record.get("facts", [])
            # Chunk deterministic source facts rather than silently truncating
            # a selected change's essential context at the presentation limit.
            for start in range(0, len(facts), self.settings.max_result_rows):
                bindings = []
                for fact in facts[start:start + self.settings.max_result_rows]:
                    bindings.append({
                        "record": {"type": "uri", "value": record["uri"]},
                        "subject": {"type": "uri", "value": fact["subject"]},
                        "predicate": {"type": "uri", "value": fact["predicate"]},
                        "object": fact["object"],
                    })
                store.add(
                    query=f"DERIVED SOURCE CONTEXT: AAS containment/reference facts for {record['uri']}, rows {start + 1}-{start + len(bindings)}. Actual source queries are retained in change_sources.",
                    raw_results={"head": {"vars": ["record", "subject", "predicate", "object"]}, "results": {"bindings": bindings}},
                    source_task="selected_change_context",
                    source_queries=record.get("retrieval_queries", []) if start == 0 else None,
                )

    def analyze(
        self,
        user_request: str,
        model: str | None = None,
        provider: str | None = None,
        change_indices: list[int] | None = None,
        change_list_uri: str | None = None,
        *,
        include_evidence_details: bool = True,
    ) -> dict[str, Any]:
        if not isinstance(user_request, str) or not user_request.strip():
            raise ValueError("Please enter a nonempty CIA request.")
        user_request = user_request.strip()
        selected, model = self.registry.resolve(provider, model)
        numbers = ChangeSelector.parse(user_request, explicit=change_indices)
        def current_key() -> str | None:
            return request_key(
                self.graph_client, self.settings, selected, user_request, model, numbers, change_list_uri,
                include_evidence_details=include_evidence_details,
            )

        key = current_key()
        result, status = self.cache.run(key, lambda: self._analyze_uncached(
            user_request, model=model, provider=selected.name,
            change_indices=change_indices, change_list_uri=change_list_uri,
            include_evidence_details=include_evidence_details,
        ), is_current=lambda: current_key() == key)
        result["cache"] = {"status": status, "hit": status in {"hit", "coalesced"}}
        if result["cache"]["hit"]:
            result["cache"]["original_usage"] = result.get("usage")
            result["usage"] = {
                "provider": selected.name, "model": model, "model_calls": 0,
                "usage_available": True, "usage_complete": True, "source": "local_cache",
                "totals": {name: 0 for name in ("input_tokens", "output_tokens", "total_tokens", "cached_input_tokens", "cache_write_tokens", "reasoning_tokens")},
                "calls": [],
            }
        return result

    @staticmethod
    def _budget_impact() -> dict[str, Any]:
        return {
            "impact_level": "UNKNOWN", "needs_more_evidence": True,
            "analyzed_change_uris": [], "change_analyses": [], "affected_assets": [],
            "direct_impact": "Inference budget reached before a validated analysis could finish.",
            "indirect_impact": "Not established.", "evidence_summary": "Retrieved evidence is retained; an unfinished analysis is not certified complete.",
            "recommendation": "Narrow the requested scope or explicitly adjust the configured inference budget.",
            "missing_information": [{"information_needed": "Validated analysis within the model-call/output budget.", "why_needed": "An incomplete inference must remain visible.", "retrieval_task_for_sparql_agent": "Review the retained evidence within a revised analysis budget."}],
        }

    def _analyze_uncached(
        self,
        user_request: str,
        model: str | None = None,
        provider: str | None = None,
        change_indices: list[int] | None = None,
        change_list_uri: str | None = None,
        *,
        include_evidence_details: bool = True,
    ) -> dict[str, Any]:
        if not isinstance(user_request, str) or not user_request.strip():
            raise ValueError("Please enter a nonempty CIA request.")
        user_request = user_request.strip()
        provider_settings, model = self.registry.resolve(provider, model)
        provider = provider_settings.name
        numbers = ChangeSelector.parse(user_request, explicit=change_indices)
        if change_list_uri is not None:
            records = (
                self.change_repository.select(list(numbers), list_uri=change_list_uri) if numbers is not None
                else self.change_repository.list_records(list_uri=change_list_uri)
            )
        else:
            records = (
                self.change_repository.select(list(numbers)) if numbers is not None
                else self.change_repository.list_records()
            )
        store = EvidenceStore(
            max_rows=self.settings.max_result_rows, include_graphdb_results=include_evidence_details,
        )
        team = self.team_factory(
            settings=self.settings, registry=self.registry, graph_client=self.graph_client,
            provider=provider, model=model, store=store,
        )
        records = ChangeScopeResolver().resolve(user_request, records, numbers, team)
        # Resolve the scope before adding facts to the specialist's context.
        # Unnumbered informational requests must not inherit all EC records.
        self._record_evidence(store, records)
        context = self._record_context(records)
        standards = standard_plan(records) if self.settings.standard_retrieval and callable(getattr(team, "retrieve_prepared", None)) else None
        planning_strategy = "standard" if standards else "agent"
        retrieval_budget_exhausted = False
        stops: list[str] = []
        model_budget_exhausted = False
        try:
            if standards:
                team.user_request, team.change_context = user_request, context
                for task in standards:
                    try:
                        team.retrieve_prepared(task.purpose, task.query)
                    except QueryGenerationError:
                        if not self._retrieve(team, store, task.purpose):
                            retrieval_budget_exhausted = True
                            break
            else:
                tasks = team.plan(user_request, change_context=context)
                if not isinstance(tasks, list) or not tasks or not all(isinstance(task, str) and task.strip() for task in tasks):
                    raise RuntimeError("The orchestration agent did not provide an actionable retrieval plan.")
                for task in tasks[:self.settings.max_agent_steps]:
                    if not self._retrieve(team, store, task):
                        retrieval_budget_exhausted = True
                        break
        except AgentBudgetExceededError:
            model_budget_exhausted = True
            stops.append("Model-call or output-token budget reached; no additional paid inference was attempted.")
        repetitions: dict[str, int] = {}
        previous_missing: tuple[str, ...] | None = None
        stagnation = 0
        final: dict[str, Any] = {}
        iterations = 0
        for iteration in range(1, self.settings.max_cia_iterations + 1):
            if model_budget_exhausted:
                break
            iterations = iteration
            try:
                proposed = team.analyze(user_request, change_context=context)
                final = store.validate_impact(proposed)
            except AgentBudgetExceededError:
                model_budget_exhausted = True
                stops.append("Model-call or output-token budget reached; partial evidence is retained.")
                break
            self._scope_check(final, records)
            for record in records:
                for warning in record.get("blocking_warnings", record.get("warnings", [])):
                    self._require_more(final, warning, "Resolve source metadata for selected record " + record["uri"])
            if retrieval_budget_exhausted:
                stops.append("A required graph retrieval exhausted its repair/time budget; partial analysis is retained without repeating the exhausted retrieval loop.")
                break
            # A validator-added gap in an otherwise sufficient proposal is a
            # review/assignment problem first. Retrieving graph data cannot
            # repair a row citation or exact-record coverage by itself. The
            # existing final review may correct it against the same evidence;
            # strict validation below still decides whether it is acceptable.
            if (
                isinstance(proposed, dict)
                and proposed.get("needs_more_evidence") is False
                and not proposed.get("missing_information")
                and final.get("needs_more_evidence")
            ):
                break
            if not final.get("needs_more_evidence"):
                break
            # Every retrieval must have a subsequent analysis pass. Never
            # spend calls gathering evidence that the returned analysis omits.
            if iteration == self.settings.max_cia_iterations:
                stops.append("CIA iteration limit reached while evidence or validation was still incomplete.")
                break
            missing_tasks = list(dict.fromkeys(
                item.get("retrieval_task_for_sparql_agent", "").strip()
                for item in final.get("missing_information", [])
                if isinstance(item, dict) and isinstance(item.get("retrieval_task_for_sparql_agent"), str)
                and item["retrieval_task_for_sparql_agent"].strip()
            ))
            if not missing_tasks:
                stops.append("Additional evidence was requested without an actionable retrieval task.")
                break
            signature = tuple(sorted(_task_key(task) for task in missing_tasks))
            stagnation = stagnation + 1 if signature == previous_missing else 0
            previous_missing = signature
            if stagnation >= self.settings.max_stagnation_rounds:
                stops.append("The same missing-information requirements persisted across analysis rounds.")
                break
            retrieved = False
            for task in missing_tasks[:self.settings.max_agent_steps]:
                key = _task_key(task)
                if repetitions.get(key, 0) >= self.settings.max_repeat_missing_task:
                    continue
                repetitions[key] = repetitions.get(key, 0) + 1
                try:
                    if not self._retrieve(team, store, task):
                        retrieval_budget_exhausted = True
                        break
                except AgentBudgetExceededError:
                    model_budget_exhausted = True
                    stops.append("Model-call or output-token budget reached during evidence refinement.")
                    break
                retrieved = True
            if model_budget_exhausted:
                break
            if retrieval_budget_exhausted:
                # The next pass incorporates any evidence already retrieved in
                # this round and the explicit unresolved retrieval requirement.
                continue
            if not retrieved:
                stops.append("Repeated retrieval tasks reached the configured repetition limit.")
                break

        if not final:
            final = store.validate_impact(self._budget_impact())
            self._scope_check(final, records)
        if model_budget_exhausted:
            team.consistency_checked = False
            self._require_more(final, "Inference budget reached before the final review.", "Review the retained evidence within a revised analysis budget.")
            summary = "Partial analysis: the configured inference budget was reached; no complete conclusion is claimed."
        else:
            summary = team.summarize(user_request, final, iterations)
        correction_issues: list[str] = []
        candidate = getattr(team, "correction_candidate", None)
        if isinstance(candidate, dict) and getattr(team, "consistency_checked", False) and getattr(team, "consistency_issues", []) and not model_budget_exhausted and not stops:
            corrected = store.validate_impact(candidate)
            self._scope_check(corrected, records)
            for record in records:
                for warning in record.get("blocking_warnings", record.get("warnings", [])):
                    self._require_more(corrected, warning, "Resolve source metadata for selected record " + record["uri"])
            if not corrected.get("needs_more_evidence") and not corrected.get("validation_errors"):
                correction_issues = list(getattr(team, "consistency_issues", []))
                final = corrected
                team.consistency_issues = []
                team.correction_accepted = True
                render_summary = getattr(team, "_deterministic_summary", None)
                summary = render_summary(final, iterations) if callable(render_summary) else "Final interpretation corrected using the same evidence; deterministic validation passed."
        for issue in getattr(team, "consistency_issues", []):
            self._require_more(final, str(issue), "Verify the final analysis against the selected records and evidence.")
        consistency_checked = getattr(team, "consistency_checked", True)
        if not consistency_checked:
            stops.append("The final orchestration consistency check could not be completed.")
            self._require_more(final, "Final consistency check unavailable.", "Retry the final consistency check.")
        packets = store.packets
        complete = not final.get("needs_more_evidence") and not stops
        if include_evidence_details:
            impact_text = self.presenter.render(final, iterations, stops)
        else:
            final = without_row_references(final)
            summary = without_row_references(summary)
            stops = without_row_references(stops)
            correction_issues = without_row_references(correction_issues)
            impact_text = self.presenter.render(final, iterations, stops, include_evidence_details=False)

        result = {
            "provider": provider, "model": model, "request": user_request,
            "query": "\n\n".join(f"# {packet['packet_id']}\n{packet['query']}" for packet in packets if packet["source_task"] != "selected_change_context"),
            "impact": impact_text,
            "impact_json": final, "summary": summary, "early_stop_reasons": stops,
            "iterations": iterations, "evidence_packet_count": len(packets),
            "selected_changes": [{key: record.get(key) for key in ("uri", "list_uri", "index", "number", "type", "target_uris")} for record in records],
            "complete": complete, "analysis_status": "complete" if complete else "incomplete",
            "consistency_checked": consistency_checked,
            "retrieval_diagnostics": getattr(team, "retrieval_diagnostics", []),
            "planning_strategy": planning_strategy,
            "usage": getattr(team, "usage_report", {"model_calls": None, "usage_available": False}),
            "final_review_corrected": bool(getattr(team, "correction_accepted", False)),
            "review_corrections": correction_issues,
            "agents": {"orchestrator": "active", "sparql_query_agent": "active", "change_impact_agent": "active"},
        }
        if include_evidence_details:
            result.update({
                "results": "\n\n".join(f"-- {packet['packet_id']} --\n{packet['graphdb_results']}" for packet in packets),
                "evidence_packets": packets,
                "change_sources": {record["uri"]: record.get("retrieval_queries", []) for record in records},
            })
        else:
            result["evidence_packets"] = [{
                key: packet[key] for key in ("packet_id", "query", "source_task", "visible_row_count")
            } for packet in packets if packet["source_task"] != "selected_change_context"]
        return result
