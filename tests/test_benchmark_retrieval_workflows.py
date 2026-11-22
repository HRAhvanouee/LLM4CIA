"""The bounded graph lookup uses only scoped, already approved facts."""

import pytest

from benchmark.retrieval_workflows import MAX_LOOKUPS, MAX_REQUESTS_PER_CELL, PAGE_SIZE, RetrievalRun
from benchmark.runner import FactView
from benchmark.scoring import score_answer


@pytest.fixture
def case():
    graph_facts = [{"id": "G1", "subject": "Target", "relation": "connected_to", "object": "Gate"}]
    graph_facts.extend({"id": f"G{i + 1}", "subject": "Gate", "relation": "connected_to", "object": f"Neighbor {i}"}
                       for i in range(1, 11))
    impacts = [{"asset": "Gate", "kind": "direct", "evidence_ids": ["G1"]}]
    impacts.extend({"asset": f"Neighbor {i}", "kind": "indirect", "evidence_ids": ["G1", f"G{i + 1}"]}
                   for i in range(1, 11))
    return {
        "target": "Target", "request": "Check the proposed change.",
        "local_facts": [{"id": "L1", "subject": "Change 1", "relation": "target_asset", "object": "Target"}],
        "graph_facts": graph_facts, "reference": {"impacts": impacts},
    }


def query(anchor="Target", hops=2, offset=0):
    return {"anchor": anchor, "hops": hops, "offset": offset}


def answer(impacts=(), status="insufficient_evidence"):
    return {"target": "Target", "impacts": list(impacts), "status": status}


def assert_no_reference(data):
    assert all(key not in data for key in ("reference", "proof_recall", "covered_endpoints", "reference_endpoints", "graph_facts"))


@pytest.mark.parametrize("architecture,stages", [
    ("direct", ["cia_impact"]),
    ("single", ["cia_local_checks", "cia_impact"]),
    ("multi", ["cia_plan", "cia_local_checks", "cia_impact"]),
])
def test_no_graph_workflows_never_access_graph_rows(case, monkeypatch, architecture, stages):
    monkeypatch.setattr(FactView, "rows", lambda *args: pytest.fail("No-graph run performed a graph lookup"))
    run = RetrievalRun(case, "no_graph")
    seen = []

    def ask(instructions, data, schema, stage):
        seen.append(stage)
        assert_no_reference(data)
        assert data["authorized_facts"] == case["local_facts"]
        assert data.get("retrieval_pages", []) == []
        return answer() if stage == "cia_impact" else {"checks": ["verify_target"]}

    assert run.solve(architecture, ask) == answer()
    assert seen == stages
    assert len(seen) == MAX_REQUESTS_PER_CELL["no_graph"][architecture]
    assert run.measurement() == {
        "lookups": 0, "lookup_attempts": 0, "rejected_lookups": 0, "discarded_lookups": 0,
        "rows_returned": 0, "unique_graph_rows": 0, "covered_endpoints": 0, "reference_endpoints": 11,
        "proof_recall": 0.0, "trace": [], "lookup_feedback": [],
    }


def test_direct_batch_gets_only_returned_pages_and_partial_score(case):
    run = RetrievalRun(case, "kg")
    seen = []

    def ask(instructions, data, schema, stage):
        seen.append(stage)
        assert_no_reference(data)
        if stage == "cia_lookup_batch":
            assert data["authorized_facts"] == case["local_facts"]
            assert "retrieval_pages" not in data
            return {"queries": [query()]}
        assert data["authorized_facts"] == case["local_facts"] + case["graph_facts"][:PAGE_SIZE]
        assert data["retrieval_pages"][0]["next_offset"] == PAGE_SIZE
        return answer(case["reference"]["impacts"][:PAGE_SIZE])

    result = run.solve("direct", ask)
    assert seen == ["cia_lookup_batch", "cia_impact"]
    assert len(seen) == MAX_REQUESTS_PER_CELL["kg"]["direct"]
    scored = score_answer(result, case, run.visible_facts(), "connected_to")
    assert scored["recall"] == run.measurement()["proof_recall"] == PAGE_SIZE / 11
    assert scored["evidence_valid_rate"] == 1
    assert not scored["exact_match"]
    assert run.measurement()["unique_graph_rows"] == PAGE_SIZE


@pytest.mark.parametrize("architecture", ["single", "multi"])
def test_adaptive_workflows_discover_neighbor_before_fetching_its_pages(case, architecture):
    run = RetrievalRun(case, "kg")
    actions = iter((query(hops=1), query("Gate", 1), query("Gate", 1, PAGE_SIZE)))
    seen = []

    def ask(instructions, data, schema, stage):
        seen.append(stage)
        assert_no_reference(data)
        if stage == "cia_plan":
            assert data["authorized_facts"] == case["local_facts"]
            return {"checks": ["find_direct_links", "check_pagination"]}
        if stage == "cia_lookup_decision":
            intent = next(actions)
            if intent["anchor"] == "Gate":
                assert case["graph_facts"][0] in data["authorized_facts"]
            if intent["offset"]:
                assert data["retrieval_pages"][-1]["next_offset"] == intent["offset"]
            return {"action": "lookup", "query": intent}
        assert data["authorized_facts"] == case["local_facts"] + case["graph_facts"]
        return answer(case["reference"]["impacts"], "complete")

    result = run.solve(architecture, ask)
    assert seen.count("cia_lookup_decision") == MAX_LOOKUPS
    assert len(seen) == MAX_REQUESTS_PER_CELL["kg"][architecture]
    assert score_answer(result, case, run.visible_facts(), "connected_to")["exact_match"]
    assert run.measurement()["proof_recall"] == 1
    assert run.measurement()["rows_returned"] == 12
    assert run.measurement()["unique_graph_rows"] == 11
    assert run.measurement()["trace"][-1]["next_offset"] is None


@pytest.mark.parametrize("invalid", [
    query("Not disclosed"), query(hops=3), query(offset=1), query(), {"anchor": "Target"},
])
def test_invalid_or_duplicate_batch_actions_are_metered_and_final_answer_still_runs(case, invalid):
    run = RetrievalRun(case, "kg")

    def ask(instructions, data, schema, stage):
        if stage == "cia_lookup_batch":
            return {"queries": [query(), invalid, query(offset=PAGE_SIZE), query(hops=1)]}
        assert data["lookup_feedback"]
        assert "Not disclosed" not in repr(data)
        assert len(data["retrieval_pages"]) == 2
        return answer(case["reference"]["impacts"], "complete")

    assert run.solve("direct", ask)["status"] == "complete"
    meters = run.measurement()
    assert meters["lookups"] == 2
    assert meters["lookup_attempts"] == MAX_LOOKUPS
    assert meters["rejected_lookups"] == meters["discarded_lookups"] == 1


def test_adaptive_rejects_unoffered_continuation_then_uses_remaining_slots(case):
    run = RetrievalRun(case, "kg")
    choices = iter((query(offset=PAGE_SIZE), query(), query(offset=PAGE_SIZE)))

    def ask(instructions, data, schema, stage):
        if stage == "cia_lookup_decision":
            if data["lookups_remaining"] == MAX_LOOKUPS - 1:
                assert "returned next offset" in data["lookup_feedback"][0]
                assert data["retrieval_pages"] == []
            return {"action": "lookup", "query": next(choices)}
        return answer(case["reference"]["impacts"], "complete")

    assert run.solve("single", ask)["status"] == "complete"
    meters = run.measurement()
    assert meters["lookups"] == 2
    assert meters["lookup_attempts"] == MAX_LOOKUPS
    assert meters["rejected_lookups"] == 1


def test_malformed_lookup_envelope_remains_explicit(case):
    run = RetrievalRun(case, "kg")
    with pytest.raises(ValueError, match="must contain a queries list"):
        run.solve("direct", lambda *args: {"not_queries": []})


def test_stop_does_not_execute_tool_and_empty_reference_has_no_recall(case):
    case["graph_facts"] = []
    case["reference"]["impacts"] = []
    run = RetrievalRun(case, "kg")
    run.solve("single", lambda *args: {"action": "stop", "query": None} if args[-1] == "cia_lookup_decision" else answer())
    assert run.measurement()["lookups"] == 0
    assert run.measurement()["proof_recall"] is None
