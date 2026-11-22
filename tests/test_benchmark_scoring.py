from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import pytest

from benchmark.scoring import score_answer, validate_fixture


@pytest.fixture(scope="module")
def document():
    source = Path(__file__).resolve().parents[1] / "benchmark" / "cases.json"
    return json.loads(source.read_text(encoding="utf-8"))


def answer_for(case, status="complete"):
    return {"target": case["target"], "impacts": deepcopy(case["reference"]["impacts"]), "status": status}


def test_authored_references_match_independent_paths(document):
    validate_fixture(document)
    assert Counter(case["category"] for case in document["cases"]) == {
        "parameter": 2, "structural": 2, "composite": 2,
    }
    for case in document["cases"]:
        score = score_answer(answer_for(case), case, case["local_facts"] + case["graph_facts"])
        assert score["exact_match"]
        assert score["f1"] == 1
        assert score["evidence_valid_rate"] == (1 if score["predicted_count"] else None)


def test_alternate_proofs_require_shortest_complete_visible_paths(document):
    case = document["cases"][3]
    answer = answer_for(case)
    full_facts = case["local_facts"] + case["graph_facts"]
    relay = next(impact for impact in answer["impacts"] if impact["asset"] == "TripRelay.R401")
    relay["evidence_ids"] = ["G1", "G4"]
    assert score_answer(answer, case, full_facts)["evidence_valid_rate"] == 1
    assert score_answer(answer, case, case["local_facts"])["evidence_valid_rate"] == pytest.approx(1 / 3)

    relay["evidence_ids"].append("G5")
    assert score_answer(answer, case, full_facts)["evidence_valid_rate"] == pytest.approx(2 / 3)

    controller = next(impact for impact in answer["impacts"] if impact["asset"] == "BatchController.B401")
    controller.update(kind="indirect", evidence_ids=["L1", "G2"])
    score = score_answer(answer, case, full_facts)
    assert not score["exact_match"]
    assert score["f1"] == pytest.approx(2 / 3)
    assert score["false_positives"] == score["false_negatives"] == 1
    assert score["evidence_valid_rate"] == pytest.approx(1 / 3)


def test_no_impact_and_incomplete_are_scored_separately(document):
    case = document["cases"][1]
    answer = answer_for(case, status="insufficient_evidence")
    score = score_answer(answer, case, case["local_facts"])
    assert score["exact_match"] and score["f1"] == 1
    assert score["evidence_valid_rate"] is None
    assert score["status"] == "insufficient_evidence"
    answer["target"] = "BenchSupply.PS202"
    assert not score_answer(answer, case, case["local_facts"])["exact_match"]


def test_invalid_status_and_reference_citation_fail_explicitly(document):
    broken = deepcopy(document)
    case = broken["cases"][0]
    with pytest.raises(ValueError, match="Answer status"):
        score_answer(answer_for(case, status="Complete"), case, case["local_facts"])
    case["reference"]["impacts"][0]["evidence_ids"] = ["L2"]
    with pytest.raises(ValueError, match="reference citations do not prove"):
        validate_fixture(broken)
def test_explicit_aml_connection_is_undirected_and_shortest_path_wins():
    from benchmark.scoring import score_answer

    graph_facts = [
        {"id": "G1", "subject": "TARGET", "relation": "connected_to", "object": "A"},
        {"id": "G2", "subject": "B", "relation": "connected_to", "object": "A"},
        {"id": "G3", "subject": "TARGET", "relation": "connected_to", "object": "B"},
        {"id": "G4", "subject": "C", "relation": "connected_to", "object": "B"},
    ]
    impacts = [
        {"asset": "A", "kind": "direct", "evidence_ids": ["G1"]},
        {"asset": "B", "kind": "direct", "evidence_ids": ["G3"]},
        {"asset": "C", "kind": "indirect", "evidence_ids": ["G3", "G4"]},
    ]
    case = {"target": "TARGET", "reference": {"impacts": impacts}}
    answer = {"target": "TARGET", "impacts": impacts, "status": "complete"}
    observed = score_answer(answer, case, graph_facts, "connected_to")
    assert observed["exact_match"]
    assert observed["evidence_valid_rate"] == 1.0
