from contextlib import contextmanager
import json
from pathlib import Path
from types import SimpleNamespace

from benchmark.runner import ARCHITECTURES, CONDITIONS, FactView, aggregate, export_report, planned_runs, run_live, solve


CASES = json.loads((Path(__file__).resolve().parents[1] / "benchmark" / "cases.json").read_text(encoding="utf-8"))["cases"]


def test_every_case_uses_all_cells_once_and_offline_aggregates_are_missing():
    rows = planned_runs(CASES)
    assert len(rows) == len(CASES) * len(ARCHITECTURES) * len(CONDITIONS)
    assert len({(row["case_id"], row["architecture"], row["condition"]) for row in rows}) == len(rows)
    assert all(row["exact_rate"] is None and row["attempted"] == 0 for row in aggregate(rows))


def test_role_sequences_receive_equal_authorized_facts_per_condition():
    case = CASES[0]
    sequences = {
        "direct": ["cia_impact"], "single": ["cia_focus", "cia_impact"],
        "multi": ["cia_plan", "cia_focus", "cia_impact"],
    }
    for condition in CONDITIONS:
        view = FactView(case, condition)
        for architecture, sequence in sequences.items():
            seen = []

            def fake_ask(instructions, data, schema, stage):
                seen.append(stage)
                expected = case["local_facts"] + (case["graph_facts"] if condition == "kg" else [])
                assert data["authorized_facts"] == sorted(expected, key=lambda row: row["id"])
                assert "reference" not in data
                if stage == "cia_plan":
                    return {"checks": ["Verify exact identifiers."]}
                if stage == "cia_focus":
                    return {"focus_assets": [case["target"]], "checks": []}
                if architecture != "direct":
                    assert data["focused_facts"] == [
                        row for row in data["authorized_facts"] if case["target"] in (row["subject"], row["object"])
                    ]
                return {"target": case["target"], "impacts": [], "status": "insufficient_evidence"}

            solve(case, architecture, condition, view, fake_ask)
            assert seen == sequence


def test_retrieval_report_preserves_prepared_artifacts_and_has_its_own_matrix(tmp_path):
    report = tmp_path / "benchmark" / "report"
    report.mkdir(parents=True)
    previous = report / "results.json"
    previous.write_text("previous measurement\n", encoding="utf-8")
    case = CASES[0]
    rows = planned_runs([case], retrieval=True)
    export_report(tmp_path, [case], rows, "retrieval-freeze", {
        "dataset": "retrieval", "files": {"benchmark/project_cases.json": "unchanged"},
    }, "offline")
    saved = json.loads((report / "retrieval-results.json").read_text(encoding="utf-8"))
    assert previous.read_text(encoding="utf-8") == "previous measurement\n"
    assert saved["study"]["dataset"] == "retrieval"
    assert len(saved["runs"]) == 6 and all(row["retrieval"] is None for row in saved["runs"])
    assert all(row["mean_retrieval_recall"] is None for row in saved["aggregates"])
    assert "window.CIA_BENCHMARK_RETRIEVAL =" in (report / "retrieval-results.js").read_text(encoding="utf-8")


def test_discovery_local_phase_never_dispatches_graph_cells(tmp_path, monkeypatch):
    def ask(instructions, data, schema, stage):
        assert not data.get("candidates")
        assert not data.get("retrieval_pages")
        if stage == "cia_impact":
            return {"target": "UNRESOLVED", "impacts": [], "status": "insufficient_evidence"}
        return {"checks": []}

    class LocalProvider:
        def __init__(self, root, *, cap_usd):
            assert cap_usd == 30

        def state(self):
            return {"cap_usd": "30.00", "remaining_usd": "30.00", "bound_violation": False}

        @contextmanager
        def session(self, case_id, identity):
            assert identity.endswith(":no_graph")
            yield SimpleNamespace(ask=ask, usage=lambda: {})

    monkeypatch.setattr("benchmark.provider.LiveProvider", LocalProvider)
    runs, stop = run_live(tmp_path, [CASES[0]], "discovery-freeze", {
        "dataset": "discovery", "relation": "connected_to", "files": {"benchmark/project_cases.json": "unchanged"},
    }, budget_cap_usd=30, full_graph=object(), condition_filter="no_graph")
    assert stop is None
    assert all(row["outcome"] == "scored" and row["retrieval"]["searches"] == 0 for row in runs if row["condition"] == "no_graph")
    assert all(row["outcome"] == "not_run" for row in runs if row["condition"] == "kg")
