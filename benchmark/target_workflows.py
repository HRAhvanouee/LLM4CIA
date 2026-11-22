"""Discover the change target and retrieve its topology within a fixed tool budget."""

from __future__ import annotations

from collections.abc import Callable
import re

from benchmark.full_graph import MAX_CANDIDATES, MAX_SEARCH_TERMS, MAX_TERM_LENGTH, OFFSETS, PAGE_SIZE, FullGraph
from benchmark.runner import (
    ANALYSIS_ROLE, ARCHITECTURES, CONDITIONS, IMPACT_SCHEMA, PLANNING_TASK,
    PROJECT_FINAL_TASK, PROJECT_RULES, SINGLE_ROLE, object_schema,
)
from benchmark.scoring import provable_reference_count


MAX_ACTIONS = 5
MAX_REQUESTS_PER_CELL = {"no_graph": {"direct": 1, "single": 2, "multi": 3}, "kg": {"direct": 2, "single": 6, "multi": 7}}
UNRESOLVED = "UNRESOLVED"
WITHHELD = "[…]"
_PERCENT_BYTES = re.compile(r"(?:%[0-9a-f]{2})+", re.IGNORECASE)
_CLUE_FRAGMENTS = re.compile(r"[^\W\d_]+|\d+")

TERMS = {"type": "array", "items": {"type": "string"}}
PAGE_FIELDS = {"hops": {"type": "integer", "enum": [1, 2]}, "offset": {"type": "integer", "enum": list(OFFSETS)}}
LOOKUP_SCHEMA = object_schema({"anchor": {"type": "string"}, **PAGE_FIELDS})
RANKED_LOOKUP_SCHEMA = object_schema({"candidate_rank": {"type": "integer", "enum": list(range(1, MAX_CANDIDATES + 1))}, **PAGE_FIELDS})
BATCH_SCHEMA = object_schema({"terms": TERMS, "queries": {"type": "array", "items": RANKED_LOOKUP_SCHEMA}})
DECISION_SCHEMA = object_schema({
    "action": {"type": "string", "enum": ["search", "lookup", "stop"]},
    "terms": {"anyOf": [TERMS, {"type": "null"}]},
    "query": {"anyOf": [LOOKUP_SCHEMA, {"type": "null"}]},
})
CHECKS = ("identify_changed_asset", "match_catalog_candidate", "find_direct_links", "find_two_hop_links", "check_pagination", "verify_citations", "report_scope")
CHECKLIST_SCHEMA = object_schema({"checks": {"type": "array", "items": {"type": "string", "enum": list(CHECKS)}}})

DISCOVERY_RULES = f"""\nIdentify the changed target from the change request and local facts.
{WITHHELD} replaces its exact identifier wherever that identifier appeared. The unordered
identifier_clues are fragments from the original request. Their order and separators do
not establish the full identifier. Use an exact asset identifier when supported. If no
exact target can be identified, return UNRESOLVED with insufficient_evidence. Do not
use a component mentioned only as context as the target."""
TOOL_RULES = f"""\nSearch the AML asset catalog using one to three short name terms derived
from the description, local facts and identifier clues. It can return up to six ranked candidates. Each has an
exact asset_id and a display name. A neighbor lookup takes an exact disclosed asset_id,
one or two hops, and offset. One hop returns incident connections. Two hops also includes
connections incident to the asset's immediate neighbors. Each page has up to {PAGE_SIZE}
rows. A non-null next_offset points to a continuation. A null offset marks the end of
that search scope. At most {MAX_ACTIONS} tool actions can run, including catalog searches.
Use names to search and exact asset identifiers to look up connections."""
BATCH_TASK = """\nBefore seeing any tool results, submit one catalog search and up to four
fixed neighbor pages. Specify each page by candidate_rank, hops and offset. The rank is
one-based in the search output. You may precommit continuation offsets. Some ranks and
pages may be empty. Use the best predicted rank based on your search terms. Decide the
whole batch now. You cannot change it after receiving candidates or connections."""
DECISION_TASK = """\nChoose one next action. For search, provide terms and set query to null.
For lookup, set terms to null and give an anchor already returned as a catalog candidate
or a connection endpoint. Start each anchor and hop scope at offset zero. Follow a
returned next_offset for more rows. To stop, set terms and query to null."""
SEARCH_ROLE = "\nYou are the retrieval agent. Follow the coordinator's checklist to identify the target and collect its connections."
LOCAL_TASK = "\nCheck the likely changed asset and evidence scope using only the request and local AAS facts. No AML lookup is available."
GRAPH_FINAL_RULES = """\nChoose the target by exact identifier from the disclosed catalog
candidates or connection endpoints. If no candidate can be identified as the changed
asset, report UNRESOLVED and insufficient_evidence. Cite only the supplied row IDs.
Tool trace metadata is for navigation. Complete means you established the target and
exhausted its two-hop lookup, or exhausted its one-hop lookup and the one-hop scopes of
all its neighbors. A first page confirming no incident edges is an exhaustive empty
scope. If the evidence is partial, report insufficient_evidence and include the
connections proved by the available rows."""
LOCAL_FINAL_RULES = """\nUse an exact target identifier supported by the available request,
local AAS facts and identifier clues, or return UNRESOLVED. Report insufficient_evidence
because no AML connections were supplied. Cite only the supplied row IDs."""


def _decode_offsets(text: str) -> tuple[str, list[int]]:
    """Decode percent escapes for matching while tracking original character spans."""
    parts = []
    offsets = [0]
    last = 0
    for escaped in _PERCENT_BYTES.finditer(text):
        start, end = escaped.span()
        parts.append(text[last:start])
        offsets.extend(range(last + 1, start + 1))
        encoded = escaped.group().replace("%", "")
        decoded = bytes.fromhex(encoded).decode("utf-8", errors="surrogateescape")
        parts.append(decoded)
        for char in decoded:
            start += 3 * len(char.encode("utf-8", errors="surrogateescape"))
            offsets.append(start)
        last = end
    parts.append(text[last:])
    offsets.extend(range(last + 1, len(text) + 1))
    return "".join(parts), offsets


def _redact(text: str, alias: re.Pattern[str]) -> tuple[str, str]:
    """Withhold the alias without rewriting unrelated literals or percent escapes."""
    if "%" not in text:
        found = alias.search(text)
        return alias.sub(WITHHELD, text), found.group() if found else ""

    decoded, offsets = _decode_offsets(text)
    segments = []
    last = 0
    matched = ""
    for found in alias.finditer(decoded):
        start, end = found.span()
        segments.extend((text[last:offsets[start]], WITHHELD))
        last = offsets[end]
        if not matched:
            matched = found.group()
    segments.append(text[last:])
    return "".join(segments), matched


def _identifier_clues(author_alias: str) -> list[str]:
    fragments = _CLUE_FRAGMENTS.findall(author_alias)
    if len(fragments) == 1 and fragments[0] == author_alias:
        fragments = list(author_alias)
    ordered = sorted(fragments, key=lambda fragment: (fragment.casefold(), fragment))
    deduplicated = {}
    for fragment in ordered:
        if fragment.casefold() != author_alias.casefold():
            deduplicated.setdefault(fragment.casefold(), fragment)
    return list(deduplicated.values())


class DiscoveryRun:
    """Run one case with local AAS facts and optional bounded catalog and graph tools."""

    def __init__(self, case: dict, condition: str, graph: FullGraph | None) -> None:
        if condition not in CONDITIONS or (condition == "kg") != (graph is not None):
            raise ValueError("Only the graph condition requires an AML catalog and neighbor tool.")
        self._case = case
        self._condition = condition
        self._graph = graph
        literal = re.escape(case["target"]).replace(r"\ ", "[ +]")
        alias = re.compile(rf"(?<!\w){literal}(?!\w)", re.IGNORECASE)
        self._request, author_alias = _redact(case["request"], alias)
        self._clues = _identifier_clues(author_alias)
        self._local = [
            {**fact, **{field: _redact(fact[field], alias)[0] for field in ("subject", "relation", "object")}}
            for fact in case["local_facts"] if fact["relation"] != "target_asset"
        ]
        self._candidates: dict[str, dict] = {}
        self._revealed: dict[str, dict] = {}
        self._endpoints: set[str] = set()
        self._trace: list[dict] = []
        self._rejections: list[str] = []
        self._started = False

    def visible_facts(self) -> list[dict]:
        return [*self._local, *self._revealed.values()]

    def measurement(self) -> dict:
        reference_endpoints = len(self._case["reference"]["impacts"])
        covered_endpoints = provable_reference_count(self._case, self._revealed.values(), "connected_to")
        return {
            "searches": sum(page["action"] == "search" for page in self._trace),
            "lookups": sum(page["action"] == "lookup" for page in self._trace),
            "tool_attempts": len(self._trace) + len(self._rejections),
            "rejected_lookups": len(self._rejections),
            "discovered_candidates": len(self._candidates),
            "target_found": self._case["target"] in self._candidates,
            "unique_graph_rows": len(self._revealed),
            "covered_endpoints": covered_endpoints,
            "reference_endpoints": reference_endpoints,
            "proof_recall": covered_endpoints / reference_endpoints if reference_endpoints else None,
            "trace": self._trace.copy(),
        }

    def _context(self) -> dict:
        context = {
            "request": self._request,
            "identifier_clues": self._clues.copy(),
            "access": "bounded AML discovery tools" if self._graph is not None else "local AAS facts only",
            "authorized_facts": self.visible_facts(),
        }
        if self._trace:
            context["candidate_assets"] = list(self._candidates.values())
            context["tool_trace"] = self._trace.copy()
        if self._rejections:
            context["tool_feedback"] = self._rejections.copy()
        return context

    def _search(self, terms: object) -> list[dict]:
        if not isinstance(terms, list) or not 1 <= len(terms) <= MAX_SEARCH_TERMS or not all(
            isinstance(term, str) and term.strip() and len(term) <= MAX_TERM_LENGTH for term in terms
        ):
            self._rejections.append(f"Supply one to {MAX_SEARCH_TERMS} nonempty terms of at most {MAX_TERM_LENGTH} characters each.")
            return []
        try:
            candidates = self._graph.search([term.strip() for term in terms])
        except ValueError:
            self._rejections.append("The catalog search rejected its terms.")
            return []
        self._candidates.update((candidate["asset_id"], candidate) for candidate in candidates)
        self._trace.append({"action": "search", "candidate_ids": [candidate["asset_id"] for candidate in candidates]})
        return candidates

    def _known(self, asset: str) -> bool:
        return asset in self._candidates or asset in self._endpoints

    def _lookup(self, query: object, *, adaptive: bool) -> None:
        if not isinstance(query, dict) or query.keys() != LOOKUP_SCHEMA["properties"].keys():
            self._rejections.append("A neighbor lookup requires an anchor, hop count and page offset.")
            return
        anchor, hops, offset = (query[key] for key in ("anchor", "hops", "offset"))
        if not isinstance(anchor, str) or not self._known(anchor):
            self._rejections.append("Use an exact anchor from a returned catalog candidate or connection endpoint.")
            return
        if type(hops) is not int or hops not in {1, 2} or type(offset) is not int or offset not in OFFSETS:
            self._rejections.append("The requested hop count or page offset is outside the tool bounds.")
            return
        same_scope = [page for page in self._trace if page["action"] == "lookup" and (page["anchor"], page["hops"]) == (anchor, hops)]
        if any(page["offset"] == offset for page in same_scope):
            self._rejections.append("This neighbor page was already returned.")
            return
        if adaptive and offset and not any(page["next_offset"] == offset for page in same_scope):
            self._rejections.append("Choose a continuation offset returned for this anchor and hop count.")
            return
        try:
            result = self._graph.neighbors(anchor, hops, offset)
        except ValueError:
            self._rejections.append("The neighbor tool rejected the lookup within the available graph scope.")
            return
        rows = result["rows"]
        self._revealed.update((row["id"], row) for row in rows)
        self._endpoints.update(row[field] for row in rows for field in ("subject", "object"))
        self._trace.append({
            "action": "lookup", "anchor": anchor, "hops": hops, "offset": offset,
            "row_ids": [row["id"] for row in rows], "next_offset": result["next_offset"],
        })

    def _batch(self, ask: Callable) -> None:
        batch = ask(PROJECT_RULES + DISCOVERY_RULES + TOOL_RULES + BATCH_TASK, self._context(), BATCH_SCHEMA, "cia_discovery_batch")
        if not isinstance(batch, dict) or batch.keys() != BATCH_SCHEMA["properties"].keys() or not isinstance(batch["queries"], list):
            self._rejections.append("The batch must provide search terms and a neighbor page list.")
            return
        candidates = self._search(batch["terms"])
        for query in batch["queries"][:MAX_ACTIONS - 1]:
            if not isinstance(query, dict) or query.keys() != RANKED_LOOKUP_SCHEMA["properties"].keys():
                self._rejections.append("A batch neighbor query requires a candidate rank, hop count and page offset.")
                continue
            rank = query["candidate_rank"]
            if type(rank) is not int or not 1 <= rank <= len(candidates):
                self._rejections.append("The catalog did not supply a candidate at the requested rank.")
                continue
            self._lookup({"anchor": candidates[rank - 1]["asset_id"], "hops": query["hops"], "offset": query["offset"]}, adaptive=False)

    def _adaptive(self, ask: Callable, role: str, preparation: dict) -> None:
        for step in range(MAX_ACTIONS):
            decision = ask(PROJECT_RULES + DISCOVERY_RULES + role + TOOL_RULES + DECISION_TASK, {
                **self._context(), **preparation, "actions_remaining": MAX_ACTIONS - step,
            }, DECISION_SCHEMA, "cia_discovery_decision")
            if not isinstance(decision, dict) or decision.keys() != DECISION_SCHEMA["properties"].keys():
                self._rejections.append("Choose a search, lookup or stop action with its required fields.")
                continue
            action, terms, query = (decision[field] for field in ("action", "terms", "query"))
            if action == "stop" and terms is None and query is None:
                return
            if action == "search" and query is None:
                self._search(terms)
            elif action == "lookup" and terms is None:
                self._lookup(query, adaptive=True)
            else:
                self._rejections.append("Only the fields for the selected action may be used.")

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
            raise ValueError("This discovery run already started.")
        self._started = True
        preparation = {}
        rules = PROJECT_RULES + DISCOVERY_RULES
        if architecture == "multi":
            tool_rules = TOOL_RULES if self._graph is not None else ""
            preparation["orchestration_plan"] = self._checklist(ask, rules + tool_rules + PLANNING_TASK, self._context(), "cia_plan")
        search_role = SEARCH_ROLE if architecture == "multi" else SINGLE_ROLE
        if self._graph is not None:
            if architecture == "direct":
                self._batch(ask)
            else:
                self._adaptive(ask, search_role, preparation)
        elif architecture != "direct":
            preparation["local_checks"] = self._checklist(ask, rules + search_role + LOCAL_TASK, {
                **self._context(), **preparation,
            }, "cia_local_checks")

        final_role = {"direct": "", "single": SINGLE_ROLE, "multi": ANALYSIS_ROLE}[architecture]
        final_rules = GRAPH_FINAL_RULES if self._graph is not None else LOCAL_FINAL_RULES
        answer = ask(rules + final_role + final_rules + PROJECT_FINAL_TASK, {
            **self._context(), **preparation,
        }, IMPACT_SCHEMA, "cia_impact")
        target = answer.get("target") if isinstance(answer, dict) else None
        if isinstance(target, str) and (target == UNRESOLVED or self._graph is not None and not self._known(target)):
            return {**answer, "target": UNRESOLVED, "status": "insufficient_evidence"}
        return answer
