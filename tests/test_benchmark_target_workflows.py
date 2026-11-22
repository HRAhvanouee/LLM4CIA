"""The target workflow exposes only local facts and tool-returned identities."""

import json
from pathlib import Path
import re

import pytest

from benchmark.scoring import score_answer
from benchmark.target_workflows import MAX_ACTIONS, MAX_REQUESTS_PER_CELL, PAGE_SIZE, WITHHELD, DiscoveryRun


TARGET = "CanonicalAsset"
UNKNOWN = "GuessedButUnrevealed"


@pytest.fixture
def case():
    rows = [{"id": "K1", "subject": TARGET, "relation": "connected_to", "object": "Hub"}]
    rows.extend({"id": f"K{i + 2}", "subject": "Hub", "relation": "connected_to", "object": f"Leaf{i}"}
                for i in range(10))
    impacts = [{"asset": "Hub", "kind": "direct", "evidence_ids": ["K1"]}]
    impacts.extend({"asset": f"Leaf{i}", "kind": "indirect", "evidence_ids": ["K1", f"K{i + 2}"]} for i in range(10))
    return {
        "target": TARGET, "request": "Adjust the circulation pump setting.",
        "local_facts": [
            {"id": "L1", "subject": "Change 1", "relation": "target_asset", "object": TARGET},
            {"id": "L2", "subject": "Change 1", "relation": "operation", "object": "PATCH"},
        ],
        "graph_facts": rows,
        "reference": {"impacts": impacts, "note": "Hidden reference note."},
    }


class Catalog:
    def __init__(self, case):
        self.rows = case["graph_facts"]
        self.calls = []

    def search(self, terms):
        self.calls.append(("search", terms))
        return [{"asset_id": "OtherAsset", "name": "Other pump"}, {"asset_id": TARGET, "name": "Circulation pump"}]

    def neighbors(self, anchor, hops, offset):
        self.calls.append(("lookup", anchor, hops, offset))
        rows = self.rows if (anchor, hops) in {(TARGET, 2), ("Hub", 1)} else []
        end = offset + PAGE_SIZE
        return {"rows": rows[offset:end], "next_offset": end if end < len(rows) else None}


def answer(target=TARGET, impacts=(), status="insufficient_evidence"):
    return {"target": target, "impacts": list(impacts), "status": status}


def lookup(anchor, offset=0, hops=2):
    return {"action": "lookup", "terms": None, "query": {"anchor": anchor, "hops": hops, "offset": offset}}


def assert_private_context(data):
    assert {"selected_change_target", "reference", "target_found", "graph_facts", "proof_recall"}.isdisjoint(data)
    assert "Hidden reference note" not in repr(data)
    assert all(row["relation"] != "target_asset" for row in data["authorized_facts"])


@pytest.mark.parametrize("architecture,stages", [
    ("direct", ["cia_impact"]),
    ("single", ["cia_local_checks", "cia_impact"]),
    ("multi", ["cia_plan", "cia_local_checks", "cia_impact"]),
])
def test_no_graph_removes_normalized_target_from_every_role(case, architecture, stages):
    run = DiscoveryRun(case, "no_graph", None)
    seen = []

    def ask(instructions, data, schema, stage):
        seen.append(stage)
        assert_private_context(data)
        assert TARGET not in instructions and TARGET not in repr(data)
        assert data["request"] == case["request"]
        assert data["authorized_facts"] == case["local_facts"][1:]
        assert "candidate_assets" not in data and "tool_trace" not in data
        return answer() if stage == "cia_impact" else {"checks": ["identify_changed_asset"]}

    assert run.solve(architecture, ask) == answer()
    assert seen == stages
    assert len(seen) == MAX_REQUESTS_PER_CELL["no_graph"][architecture]
    meters = run.measurement()
    assert meters["searches"] == meters["lookups"] == meters["tool_attempts"] == 0
    assert not meters["target_found"] and meters["proof_recall"] == 0


def test_direct_batch_uses_fixed_catalog_ranks_and_only_discloses_returned_pages(case):
    graph = Catalog(case)
    run = DiscoveryRun(case, "kg", graph)
    seen = []

    def ask(instructions, data, schema, stage):
        seen.append(stage)
        assert_private_context(data)
        if stage == "cia_discovery_batch":
            assert TARGET not in repr(data) and "candidate_assets" not in data
            assert data["authorized_facts"] == case["local_facts"][1:]
            return {"terms": ["circulation pump"], "queries": [
                {"candidate_rank": 1, "hops": 2, "offset": 0},
                {"candidate_rank": 2, "hops": 2, "offset": 0},
                {"candidate_rank": 3, "hops": 2, "offset": 0},
                {"candidate_rank": 1, "hops": 2, "offset": 8},
                {"candidate_rank": 2, "hops": 2, "offset": 8},
            ]}
        assert [asset["asset_id"] for asset in data["candidate_assets"]] == ["OtherAsset", TARGET]
        assert data["authorized_facts"] == case["local_facts"][1:] + case["graph_facts"][:PAGE_SIZE]
        assert "K9" not in repr(data)
        return answer(impacts=case["reference"]["impacts"][:PAGE_SIZE])

    result = run.solve("direct", ask)
    assert seen == ["cia_discovery_batch", "cia_impact"]
    assert graph.calls == [("search", ["circulation pump"]), ("lookup", "OtherAsset", 2, 0),
                           ("lookup", TARGET, 2, 0), ("lookup", "OtherAsset", 2, 8)]
    meters = run.measurement()
    assert meters["tool_attempts"] == MAX_ACTIONS and meters["rejected_lookups"] == 1
    assert meters["target_found"] and meters["discovered_candidates"] == 2
    assert meters["unique_graph_rows"] == meters["covered_endpoints"] == PAGE_SIZE
    scored = score_answer(result, case, run.visible_facts(), "connected_to")
    assert meters["proof_recall"] == scored["recall"] == PAGE_SIZE / 11
    assert scored["evidence_valid_rate"] == 1


@pytest.mark.parametrize("architecture", ["single", "multi"])
def test_adaptive_uses_only_disclosed_anchors_and_stays_bounded(case, architecture):
    graph = Catalog(case)
    run = DiscoveryRun(case, "kg", graph)
    decisions = iter([
        lookup(UNKNOWN),
        {"action": "search", "terms": ["circulation pump"], "query": None},
        lookup(TARGET, PAGE_SIZE),
        lookup(TARGET),
        lookup("Hub", hops=1),
    ])
    seen = []

    def ask(instructions, data, schema, stage):
        seen.append(stage)
        assert_private_context(data)
        assert UNKNOWN not in repr(data)
        if stage == "cia_plan":
            assert TARGET not in repr(data) and "candidate_assets" not in data
            return {"checks": ["match_catalog_candidate", "find_two_hop_links"]}
        if stage == "cia_discovery_decision":
            intent = next(decisions)
            if data["actions_remaining"] >= MAX_ACTIONS - 1:
                assert TARGET not in repr(data)
            if intent["query"] and intent["query"]["anchor"] == "Hub":
                assert any(row["id"] == "K1" for row in data["authorized_facts"])
            return intent
        return answer(UNKNOWN, case["reference"]["impacts"][:1], "complete")

    result = run.solve(architecture, ask)
    assert len(seen) == MAX_REQUESTS_PER_CELL["kg"][architecture]
    assert graph.calls == [("search", ["circulation pump"]), ("lookup", TARGET, 2, 0), ("lookup", "Hub", 1, 0)]
    assert result == answer("UNRESOLVED", case["reference"]["impacts"][:1])
    meters = run.measurement()
    assert meters["tool_attempts"] == MAX_ACTIONS and meters["rejected_lookups"] == 2
    assert meters["lookups"] == 2 and meters["unique_graph_rows"] == PAGE_SIZE
    assert meters["proof_recall"] == PAGE_SIZE / 11
    assert UNKNOWN not in repr(meters["trace"])


def test_stop_without_a_disclosed_candidate_leaves_target_unresolved(case):
    graph = Catalog(case)
    run = DiscoveryRun(case, "kg", graph)

    def ask(instructions, data, schema, stage):
        if stage == "cia_discovery_decision":
            return {"action": "stop", "terms": None, "query": None}
        return answer()

    assert run.solve("single", ask) == answer("UNRESOLVED")
    assert not graph.calls
    assert run.measurement()["tool_attempts"] == 0


@pytest.mark.parametrize("alias,author_literal,clues", [
    ("TS", "%54%53", ["S", "T"]),
    ("Tank_1", "tAnK%5f1", ["1", "tAnK"]),
    ("Tank A", "Tank+A", ["A", "Tank"]),
    ("Unitaire", "Unitaire", ["a", "e", "i", "n", "r", "t", "U"]),
])
def test_alias_masking_respects_boundaries_and_preserves_unrelated_values(case, alias, author_literal, clues):
    case["target"] = alias
    case["request"] = f"Set reactor {author_literal} to 10.0 rpm. Preserve {alias}2 and units."
    case["local_facts"][0]["object"] = alias
    case["local_facts"][1].update(
        subject=f"{alias.lower()} (change 1)",
        relation=f"state / {alias.upper()} / speed",
        object=f'"Source%20{author_literal}%3B 10.0 rpm, 20%, marker %F0%9F%9A%80"',
    )
    run = DiscoveryRun(case, "no_graph", None)

    def ask(instructions, data, schema, stage):
        assert data["request"] == f"Set reactor {WITHHELD} to 10.0 rpm. Preserve {alias}2 and units."
        assert data["identifier_clues"] == clues
        assert data["authorized_facts"] == [{
            "id": "L2", "subject": f"{WITHHELD} (change 1)",
            "relation": f"state / {WITHHELD} / speed",
            "object": f'"Source%20{WITHHELD}%3B 10.0 rpm, 20%, marker %F0%9F%9A%80"',
        }]
        return answer("UNRESOLVED")

    run.solve("direct", ask)


def test_confirmed_project_fixtures_do_not_expose_an_exact_alias_before_lookup():
    path = Path(__file__).resolve().parents[1] / "benchmark" / "project_cases.json"
    if not path.is_file():
        pytest.skip("Generate the optional project fixtures with python -m benchmark.project_cases.")
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 10
    for case in cases:
        target = case["target"]
        alias = re.compile(rf"(?<!\w){re.escape(target)}(?!\w)", re.IGNORECASE)
        local = [row for row in case["local_facts"] if row["relation"] != "target_asset"]
        graph = Catalog(case)

        def ask(instructions, data, schema, stage):
            assert_private_context(data)
            assert data["request"] == alias.sub(WITHHELD, case["request"])
            assert WITHHELD in data["request"] and data["identifier_clues"]
            assert all(alias.search(clue) is None for clue in data["identifier_clues"])
            assert data["authorized_facts"] == [
                {**row, **{field: alias.sub(WITHHELD, row[field]) for field in ("subject", "relation", "object")}}
                for row in local
            ]
            assert alias.search(repr(data)) is None
            if stage == "cia_discovery_batch":
                return {"terms": [], "queries": []}
            return answer("UNRESOLVED") if stage == "cia_impact" else {"checks": ["identify_changed_asset"]}

        DiscoveryRun(case, "no_graph", None).solve("multi", ask)
        DiscoveryRun(case, "kg", graph).solve("direct", ask)
        assert not graph.calls
