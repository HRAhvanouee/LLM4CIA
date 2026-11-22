"""Matched workflows that reveal AML edges only through bounded retrieval."""

from __future__ import annotations

from collections.abc import Callable

from benchmark.runner import (
    ANALYSIS_ROLE, ARCHITECTURES, IMPACT_SCHEMA, PLANNING_TASK,
    PROJECT_FINAL_TASK, PROJECT_RULES, QUERY_ROLE, SINGLE_ROLE, FactView, object_schema,
)
from benchmark.scoring import provable_reference_count


PAGE_SIZE = 8
MAX_LOOKUPS = 3
MAX_REQUESTS_PER_CELL = {"no_graph": {"direct": 1, "single": 2, "multi": 3}, "kg": {"direct": 2, "single": 4, "multi": 5}}
OFFSETS = tuple(range(0, PAGE_SIZE * MAX_LOOKUPS, PAGE_SIZE))
LOOKUP_SCHEMA = object_schema({
    "anchor": {"type": "string"},
    "hops": {"type": "integer", "enum": [1, 2]},
    "offset": {"type": "integer", "enum": list(OFFSETS)},
})
BATCH_SCHEMA = object_schema({"queries": {"type": "array", "items": LOOKUP_SCHEMA}})
DECISION_SCHEMA = object_schema({
    "action": {"type": "string", "enum": ["lookup", "stop"]},
    "query": {"anyOf": [LOOKUP_SCHEMA, {"type": "null"}]},
})
CHECKS = ("verify_target", "find_direct_links", "find_two_hop_links", "check_pagination", "verify_citations", "report_scope")
CHECKLIST_SCHEMA = object_schema({"checks": {"type": "array", "items": {"type": "string", "enum": list(CHECKS)}}})

TOOL_RULES = f"""\nAn AML neighbor lookup takes anchor, hops and offset. Use the exact selected asset
or an endpoint already returned by the lookup as anchor. Hops must be 1 or 2.
One hop returns incident edges. Two hops includes those edges and edges incident
to their opposite endpoints, within this case's pre-change scope. The offset
selects a page of {PAGE_SIZE} edges. Start at offset 0. A non-null next_offset
marks another page, and null marks the last page for that anchor and hop count.
At most {MAX_LOOKUPS} lookups can run. Do not request the same page twice."""
BATCH_TASK = f"""\nPlan a nonadaptive batch of up to {MAX_LOOKUPS} lookups before receiving any rows.
Only the selected change target is an available anchor. You may precommit later
pages at offsets {', '.join(map(str, OFFSETS[1:]))}. Such pages can be empty.
Choose all queries now. You cannot change this batch after the lookup."""
DECISION_TASK = """\nChoose one next lookup or stop. For a continuation page use the next_offset
actually returned for that anchor and hop count. To stop, set query to null."""
LOCAL_TASK = "\nCheck target and evidence scope using only the local AAS change facts. No AML neighbor lookup is available."
FINAL_RETRIEVAL_RULES = """\nOnly the supplied authorized_facts may be cited. Tool page metadata describes
lookup scope, not an engineering fact. With local-only evidence, report insufficient_evidence.
For graph access, a complete result requires exhaustive target-centered paging
through two hops. An exhaustive one-hop target lookup followed by exhaustive
one-hop lookups of all its immediate neighbors also establishes completeness.
If neither is established, report insufficient_evidence and include every
connection the visible edges prove. A zero-neighbor result can be complete
when the target's first page confirms there are no incident edges."""


class RetrievalRun:
    """A single case and evidence condition with a private read-only RDF view."""

    def __init__(self, case: dict, condition: str) -> None:
        self._case = case
        self._condition = condition
        self._view = FactView(case, condition)
        self._revealed: dict[str, dict] = {}
        self._trace: list[dict] = []
        self._lookup_feedback: list[str] = []
        self._lookup_attempts = 0
        self._rejected_lookups = 0
        self._discarded_lookups = 0
        self._started = False

    def visible_facts(self) -> list[dict]:
        return [*self._case["local_facts"], *self._revealed.values()]

    def measurement(self) -> dict:
        reference_endpoints = len(self._case["reference"]["impacts"])
        covered_endpoints = provable_reference_count(self._case, self.visible_facts(), "connected_to")
        return {
            "lookups": len(self._trace),
            "lookup_attempts": self._lookup_attempts,
            "rejected_lookups": self._rejected_lookups,
            "discarded_lookups": self._discarded_lookups,
            "rows_returned": sum(len(page["row_ids"]) for page in self._trace),
            "unique_graph_rows": len(self._revealed),
            "covered_endpoints": covered_endpoints,
            "reference_endpoints": reference_endpoints,
            "proof_recall": covered_endpoints / reference_endpoints if reference_endpoints else None,
            "trace": self._pages(),
            "lookup_feedback": list(self._lookup_feedback),
        }

    def _pages(self) -> list[dict]:
        return [dict(page, row_ids=list(page["row_ids"])) for page in self._trace]

    def _context(self) -> dict:
        return {
            "request": self._case["request"],
            "selected_change_target": self._case["target"],
            "access": "bounded AML neighbor lookup" if self._condition == "kg" else "local AAS facts only",
            "authorized_facts": self.visible_facts(),
        }

    def _retrieval_context(self) -> dict:
        return {"retrieval_pages": self._pages(), "lookup_feedback": list(self._lookup_feedback)}

    def _validate_query(self, query: dict, anchors: set[str], adaptive: bool) -> tuple[str, int, int]:
        if not isinstance(query, dict) or query.keys() != LOOKUP_SCHEMA["properties"].keys():
            raise ValueError("An AML lookup requires exactly anchor, hops and offset.")
        anchor, hops, offset = (query[key] for key in ("anchor", "hops", "offset"))
        if not isinstance(anchor, str) or anchor not in anchors:
            raise ValueError("The AML lookup anchor must be the selected target or a revealed endpoint.")
        if type(hops) is not int or hops not in {1, 2} or type(offset) is not int or offset not in OFFSETS:
            raise ValueError("The AML lookup hop count or page offset is outside its bounds.")
        if any((p["anchor"], p["hops"], p["offset"]) == (anchor, hops, offset) for p in self._trace):
            raise ValueError("A duplicate AML page was requested.")
        if adaptive and offset and not any(
            (p["anchor"], p["hops"], p["next_offset"]) == (anchor, hops, offset) for p in self._trace
        ):
            raise ValueError("An adaptive AML continuation must follow a returned next offset.")
        return anchor, hops, offset

    def _incident(self, anchors: set[str]) -> list[dict]:
        return [row for row in self._view.rows(anchors) if row["relation"] == "connected_to" and row["id"].startswith("G")]

    def _lookup(self, anchor: str, hops: int, offset: int) -> None:
        if self._condition != "kg" or len(self._trace) >= MAX_LOOKUPS:
            raise ValueError("No AML lookups remain in this evidence condition.")
        rows = self._incident({anchor})
        if hops == 2:
            endpoints = {row[field] for row in rows for field in ("subject", "object")}
            rows = self._incident(endpoints)
        rows.sort(key=lambda row: int(row["id"][1:]))
        end = offset + PAGE_SIZE
        page = rows[offset:end]
        self._revealed.update((row["id"], row) for row in page)
        self._trace.append({
            "anchor": anchor, "hops": hops, "offset": offset,
            "row_ids": [row["id"] for row in page],
            "next_offset": end if end < len(rows) else None,
        })

    def _consume_lookup(self, query: dict, anchors: set[str], *, adaptive: bool) -> None:
        self._lookup_attempts += 1
        try:
            parsed = self._validate_query(query, anchors, adaptive)
        except ValueError as error:
            self._rejected_lookups += 1
            self._lookup_feedback.append(str(error))
        else:
            self._lookup(*parsed)

    def _batch(self, ask: Callable) -> None:
        batch = ask(PROJECT_RULES + TOOL_RULES + BATCH_TASK, self._context(), BATCH_SCHEMA, "cia_lookup_batch")
        if not isinstance(batch, dict) or set(batch) != {"queries"} or not isinstance(batch["queries"], list):
            raise ValueError("The AML lookup batch must contain a queries list.")
        queries = batch["queries"]
        self._discarded_lookups = max(0, len(queries) - MAX_LOOKUPS)
        if self._discarded_lookups:
            self._lookup_feedback.append("AML lookup intents after the batch cap were discarded.")
        for query in queries[:MAX_LOOKUPS]:
            self._consume_lookup(query, {self._case["target"]}, adaptive=False)

    def _adaptive(self, ask: Callable, role: str, preparation: dict) -> None:
        for _ in range(MAX_LOOKUPS):
            decision = ask(PROJECT_RULES + role + TOOL_RULES + DECISION_TASK, {
                **self._context(), **preparation, **self._retrieval_context(),
                "lookups_remaining": MAX_LOOKUPS - self._lookup_attempts,
            }, DECISION_SCHEMA, "cia_lookup_decision")
            if not isinstance(decision, dict) or set(decision) != {"action", "query"}:
                raise ValueError("The AML lookup decision requires exactly action and query.")
            if decision["action"] == "stop":
                if decision["query"] is None:
                    return
                self._lookup_attempts += 1
                self._rejected_lookups += 1
                self._lookup_feedback.append("A stop action must provide a null query.")
                continue
            if decision["action"] != "lookup":
                raise ValueError("The AML lookup decision must use the lookup or stop action.")
            anchors = {self._case["target"]} | {row[field] for row in self._revealed.values() for field in ("subject", "object")}
            self._consume_lookup(decision["query"], anchors, adaptive=True)

    @staticmethod
    def _checklist(ask: Callable, instructions: str, data: dict, stage: str) -> list[str]:
        answer = ask(instructions, data, CHECKLIST_SCHEMA, stage)
        checks = answer.get("checks") if isinstance(answer, dict) else None
        if not isinstance(checks, list) or any(check not in CHECKS for check in checks):
            raise ValueError("The preparation checklist contains an invalid check.")
        return list(dict.fromkeys(checks))

    def solve(self, architecture: str, ask: Callable) -> dict:
        if architecture not in ARCHITECTURES:
            raise ValueError("Unknown benchmark architecture.")
        if self._started:
            raise ValueError("This retrieval run already started.")
        self._started = True
        preparation = {}
        if architecture == "multi":
            tool_rules = TOOL_RULES if self._condition == "kg" else ""
            preparation["orchestration_plan"] = self._checklist(ask, PROJECT_RULES + tool_rules + PLANNING_TASK, self._context(), "cia_plan")
        search_role = QUERY_ROLE if architecture == "multi" else SINGLE_ROLE
        final_role = {"direct": "", "single": SINGLE_ROLE, "multi": ANALYSIS_ROLE}[architecture]
        if self._condition == "kg":
            if architecture == "direct":
                self._batch(ask)
            else:
                self._adaptive(ask, search_role, preparation)
        elif architecture != "direct":
            preparation["local_checks"] = self._checklist(ask, PROJECT_RULES + search_role + LOCAL_TASK, {
                **self._context(), **preparation,
            }, "cia_local_checks")
        return ask(PROJECT_RULES + final_role + FINAL_RETRIEVAL_RULES + PROJECT_FINAL_TASK, {
            **self._context(), **preparation, **self._retrieval_context(),
        }, IMPACT_SCHEMA, "cia_impact")
