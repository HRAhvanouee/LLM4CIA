"""Run the frozen architecture comparison and export a standalone web report."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from statistics import fmean
import sys
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from rdflib import Graph, URIRef

from benchmark.scoring import provable_reference_count, score_answer, validate_fixture
from llm4cia.providers import ProviderError
from scripts.evaluation_budget import MODEL, PRICING_SOURCE, EvaluationBudgetError, exclusive_file_lock

if TYPE_CHECKING:
    from benchmark.full_graph import FullGraph


ROOT = Path(__file__).resolve().parents[1]
DATASETS = {
    "project": ("project_cases.json", "connected_to"),
    "retrieval": ("project_cases.json", "connected_to"),
    "discovery": ("project_cases.json", "connected_to"),
    "pilot": ("cases.json", "depends_on"),
}
REPORT_OUTPUTS = {
    "project": ("", "CIA_BENCHMARK"),
    "retrieval": ("retrieval-", "CIA_BENCHMARK_RETRIEVAL"),
    "discovery": ("discovery-", "CIA_BENCHMARK_DISCOVERY"),
    "pilot": ("pilot-", "CIA_BENCHMARK_PILOT"),
}
SEARCH_DATASETS = {"retrieval", "discovery"}
ARCHITECTURES = ("direct", "single", "multi")
CONDITIONS = ("no_graph", "kg")
CALLS_PER_RUN = {"direct": 1, "single": 2, "multi": 3}
PRICING_VERIFIED_ON = "2026-11-21"
MAX_FOCUS_ASSETS = 6
ZERO_METERS = {
    "requests": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0,
    "reasoning_tokens": 0, "cost_upper_bound_usd": 0.0,
}


def object_schema(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}
FOCUS_SCHEMA = object_schema({"focus_assets": STRINGS, "checks": STRINGS})
PLAN_SCHEMA = object_schema({"checks": STRINGS})
IMPACT_SCHEMA = object_schema({
    "target": STRING,
    "impacts": {"type": "array", "items": object_schema({
        "asset": STRING, "kind": {"type": "string", "enum": ["direct", "indirect"]},
        "evidence_ids": STRINGS,
    })},
    "status": {"type": "string", "enum": ["complete", "insufficient_evidence"]},
})

RULES = """The task is a controlled engineering change-impact probe of explicit source facts.
For a row X depends_on Y, X relies on Y. Only depends_on rows establish propagation.
An asset one hop upstream of the changed target (X depends_on target) is direct.
An asset two hops upstream is indirect if it has no direct path. Stop after two hops.
Report the changed target in target. Exclude the target from impacts, including in a cycle.
Use exact asset identifiers and cite the supplied row IDs that prove each reported path.
Return only impacts proved by available rows. Supply distinct impacts and proof IDs.
Use insufficient_evidence if the supplied evidence scope is partial or the expected scope
cannot be established. Even in this status, include all impacts that the available rows prove.
In a complete scoped graph, an empty impact list is valid when no dependency path qualifies."""
PROJECT_RULES = """Run a topology screen for the selected AutomationML change target.
The original engineering change request and AAS facts supply context. Answer the topology
screen using only the selected target and the authorized facts in this benchmark.
AAS operations describe the proposed change. The connections represent the pre-change
snapshot. Evaluate that snapshot as supplied, keeping its edges fixed.
A connected_to row records an undirected connection between two distinct asset owners of
an explicit typed AutomationML InternalLink. Only connected_to rows establish paths.
A direct result is one link from the target. An indirect result has a shortest path of
exactly two links from the target. Treat direction symmetrically. Exclude the target itself.
In the required impacts field, report connected assets only, using direct and indirect as
topology labels. Use exact asset identifiers and visible row IDs proving each shortest path.
Report the changed target in target. Supply distinct assets and proof IDs.
Report only provable connections. Use insufficient_evidence if the scope is partial or
cannot be established. With complete scoped evidence, a zero-neighbor result is valid."""
FINAL_TASK = "\nAnswer the change request using the authorized facts and the required JSON schema."
PROJECT_FINAL_TASK = "\nReturn the pre-change topology screen in the required JSON schema."
SINGLE_ROLE = "\nYou are the single change-impact agent responsible for evidence selection and the final answer."
PLANNING_TASK = "\nYou are the orchestration agent. Provide a short evidence checklist for this request."
FOCUS_TASK = "\nSelect up to six exact asset identifiers for an incident-fact lookup. Provide short checks for the next pass."
QUERY_ROLE = "\nYou are the retrieval agent. Use the planner's checklist to choose focus assets."
ANALYSIS_ROLE = "\nYou are the impact-analysis agent. Verify the earlier suggestions against the authorized facts."


def term(value: str) -> URIRef:
    return URIRef(f"urn:llm4cia:probe:{quote(value, safe='')}")


class FactView:
    """Read-only fact access for one case and one graph condition."""

    def __init__(self, case: dict, condition: str):
        if condition not in CONDITIONS:
            raise ValueError("Unknown evidence condition.")
        self.local = case["local_facts"]
        self.graph = Graph()
        self.source_rows: dict[tuple, list[dict]] = {}
        if condition == "kg":
            for fact in case["graph_facts"]:
                triple = tuple(term(fact[field]) for field in ("subject", "relation", "object"))
                self.graph.add(triple)
                self.source_rows.setdefault(triple, []).append(fact)

    def rows(self, assets: Iterable[str] | None = None) -> list[dict]:
        if assets is None:
            local = self.local
            triples = self.graph.triples((None, None, None))
        else:
            names = set(assets)
            local = [row for row in self.local if names.intersection((row["subject"], row["object"]))]
            triples = {
                triple for asset in names
                for pattern in ((term(asset), None, None), (None, None, term(asset)))
                for triple in self.graph.triples(pattern)
            }
        return sorted([*local, *(row for triple in triples for row in self.source_rows[triple])], key=lambda row: row["id"])


def solve(case: dict, architecture: str, condition: str, view: FactView, ask: Callable,
          dataset: str = "pilot") -> dict:
    if architecture not in ARCHITECTURES:
        raise ValueError("Unknown benchmark architecture.")
    base = {
        "request": case["request"], "selected_change_target": case["target"],
        "scope": "complete scoped graph" if condition == "kg" else "partial local evidence",
        "authorized_facts": view.rows(),
    }
    rules, final_task = (PROJECT_RULES, PROJECT_FINAL_TASK) if dataset == "project" else (RULES, FINAL_TASK)
    if architecture == "direct":
        return ask(rules + final_task, base, IMPACT_SCHEMA, "cia_impact")

    context = dict(base)
    if architecture == "multi":
        context["orchestration_plan"] = ask(rules + PLANNING_TASK, base, PLAN_SCHEMA, "cia_plan")
        focus_role, final_role = QUERY_ROLE, ANALYSIS_ROLE
    else:
        focus_role = final_role = SINGLE_ROLE
    focus = ask(rules + focus_role + FOCUS_TASK, context, FOCUS_SCHEMA, "cia_focus")
    # The model can select a bounded set of graph nodes. No model-provided
    # query language runs, and the lookup never crosses the evidence condition.
    if not isinstance(focus.get("focus_assets"), list) or not all(isinstance(name, str) for name in focus["focus_assets"]):
        raise ValueError("The focus action did not contain valid asset identifiers.")
    assets = list(dict.fromkeys(focus["focus_assets"]))[:MAX_FOCUS_ASSETS]
    return ask(rules + final_role + final_task, {
        **context, "focus_checks": focus.get("checks", []),
        "focused_assets": assets, "focused_facts": view.rows(assets),
    }, IMPACT_SCHEMA, "cia_impact")


def planned_runs(cases: list[dict], *, retrieval: bool = False) -> list[dict]:
    cells = [(architecture, condition) for architecture in ARCHITECTURES for condition in CONDITIONS]
    rows = []
    for offset, case in enumerate(cases):
        # Rotate the block order so an architecture or condition does not always run first.
        start = offset % len(cells)
        for architecture, condition in cells[start:] + cells[:start]:
            rows.append({
                "case_id": case["id"], "architecture": architecture, "condition": condition,
                "outcome": "not_run", "score": None, "answer": None, "latency_seconds": None,
                "error": None, **ZERO_METERS,
            })
            if retrieval:
                rows[-1]["retrieval"] = None
    return rows


def mean(values: Iterable[float | None]) -> float | None:
    valid = [value for value in values if value is not None]
    return fmean(valid) if valid else None


def total(values: Iterable[float | None]) -> float | None:
    items = list(values)
    return None if None in items else sum(items)


def aggregate(runs: list[dict], *, discovery: bool = False) -> list[dict]:
    table = []
    for architecture in ARCHITECTURES:
        for condition in CONDITIONS:
            cells = [row for row in runs if (row["architecture"], row["condition"]) == (architecture, condition)]
            scored = [row for row in cells if row["outcome"] == "scored"]
            table.append({
                "architecture": architecture, "condition": condition, "planned": len(cells),
                "attempted": sum(row["outcome"] not in {"not_run", "running"} for row in cells), "scored": len(scored),
                "exact_rate": mean(row["score"]["exact_match"] for row in scored),
                "mean_f1": mean(row["score"]["f1"] for row in scored),
                "mean_precision": mean(row["score"]["precision"] for row in scored),
                "mean_recall": mean(row["score"]["recall"] for row in scored),
                "mean_evidence_valid_rate": mean(row["score"]["evidence_valid_rate"] for row in scored),
                "mean_latency_seconds": mean(row["latency_seconds"] for row in scored),
                **{f"total_{key}": total(row[key] for row in cells) for key in ZERO_METERS},
            })
            if any("retrieval" in row for row in cells):
                measured = [row["retrieval"] for row in cells if row.get("retrieval") is not None]
                table[-1].update(
                    mean_retrieval_recall=mean(row["retrieval"]["proof_recall"] for row in scored),
                    total_lookup_calls=sum(item["lookups"] for item in measured),
                )
                if discovery:
                    table[-1].update(
                        target_accuracy=mean(row["score"]["target_correct"] for row in scored),
                        mean_target_discovery_rate=mean(item["target_found"] for item in measured) if condition == "kg" else None,
                        total_search_calls=sum(item["searches"] for item in measured),
                    )
    return table


def digest(path: Path) -> str:
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def freeze(root: Path, dataset: str, *, full_graph: FullGraph | None = None) -> tuple[str, dict]:
    from benchmark.provider import MAX_OUTPUT_TOKENS, REASONING_EFFORT

    files = (
        f"benchmark/{DATASETS[dataset][0]}", "benchmark/runner.py", "benchmark/scoring.py", "benchmark/provider.py",
        "scripts/evaluation_budget.py", "llm4cia/config.py",
    )
    if dataset != "pilot":
        files += ("benchmark/project_cases.py", "benchmark/project_sources.json", "evaluation/scenarios.json")
    if dataset == "retrieval":
        from benchmark.retrieval_workflows import MAX_LOOKUPS, MAX_REQUESTS_PER_CELL, PAGE_SIZE

        files += ("benchmark/retrieval_workflows.py",)
    if dataset == "discovery":
        from benchmark import full_graph as graph_module, target_workflows

        if full_graph is None:
            full_graph = graph_module.FullGraph.from_root(root)
        files += ("benchmark/full_graph.py", "benchmark/target_workflows.py")
    config = {
        "model": MODEL, "pricing_source": PRICING_SOURCE, "pricing_verified_on": PRICING_VERIFIED_ON,
        "dataset": dataset, "relation": DATASETS[dataset][1],
        "files": {file: digest(root / file) for file in files},
        "runtime": {name: version(name) for name in ("rdflib", "httpx2", "python-dotenv")},
        "python": sys.version.split()[0], "calls_per_cell": CALLS_PER_RUN,
        "reasoning_effort": REASONING_EFFORT, "max_output_tokens_per_request": MAX_OUTPUT_TOKENS,
    }
    if dataset != "pilot":
        config["source_provenance"] = "benchmark/project_sources.json"
    if dataset == "retrieval":
        del config["calls_per_cell"]
        config.update(max_requests_per_cell=MAX_REQUESTS_PER_CELL, max_lookups_per_run=MAX_LOOKUPS, graph_page_size=PAGE_SIZE)
    if dataset == "discovery":
        del config["calls_per_cell"]
        config.update(
            max_requests_per_cell=target_workflows.MAX_REQUESTS_PER_CELL,
            max_tool_actions_per_run=target_workflows.MAX_ACTIONS,
            graph_page_size=graph_module.PAGE_SIZE,
            max_candidates_per_search=graph_module.MAX_CANDIDATES,
            graph_catalog={"assets": full_graph.asset_count, "links": full_graph.edge_count,
                           "source_sha256": full_graph.source_sha256},
        )
    identity = sha256(json.dumps(config, sort_keys=True).encode("utf-8")).hexdigest()
    return identity, config


def write_atomic(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(contents, encoding="utf-8")
    temporary.replace(path)


def validate_project_cohort(root: Path, cases: list[dict]) -> None:
    manifest = json.loads((root / "evaluation" / "scenarios.json").read_text(encoding="utf-8"))
    development = {case["id"] for case in manifest["cases"] if case["split"] == "development"}
    if len(cases) != 10 or any(case["id"] not in development for case in cases):
        raise ValueError("The project benchmark requires ten original development cases.")


def validate_retrieval_source(root: Path, cases: list[dict]) -> None:
    baseline = root / "benchmark" / "report" / "results.json"
    if not baseline.is_file():
        raise ValueError("Run the prepared-evidence benchmark before starting live retrieval or target discovery.")
    prepared = json.loads(baseline.read_text(encoding="utf-8"))
    fixture_sha = digest(root / "benchmark" / DATASETS["retrieval"][0])
    if (prepared["study"].get("mode") != "live" or prepared["study"].get("dataset") != "project"
            or prepared["study"].get("fixture_sha256") != fixture_sha
            or [case["id"] for case in prepared["cases"]] != [case["id"] for case in cases]):
        raise ValueError("Evidence retrieval requires the same frozen cases as the measured prepared-evidence benchmark.")


def validate_discovery_graph(cases: list[dict], full_graph: FullGraph) -> None:
    """Verify locally that the original references still match the full AML projection."""
    from benchmark.full_graph import OFFSETS

    for case in cases:
        expected = {frozenset((row["subject"], row["object"])) for row in case["graph_facts"]}
        seen = set()
        for offset in OFFSETS:
            page = full_graph.neighbors(case["target"], 2, offset)
            seen.update(frozenset((row["subject"], row["object"])) for row in page["rows"])
            if page["next_offset"] is None:
                break
        else:
            raise ValueError(f"Full AML reference paging exceeded the offline bounds for {case['id']}.")
        if seen != expected:
            raise ValueError(f"Full AML connectivity differs from the frozen reference for {case['id']}.")


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + "\n"


def case_summary(case: dict, dataset: str) -> dict:
    summary = {field: case[field] for field in ("id", "title", "category")}
    if dataset != "pilot":
        impacts = case["reference"]["impacts"]
        summary["source_audit"] = {
            "local_rows": len(case["local_facts"]), "graph_rows": len(case["graph_facts"]),
            "direct_endpoints": sum(impact["kind"] == "direct" for impact in impacts),
            "indirect_endpoints": sum(impact["kind"] == "indirect" for impact in impacts),
            "local_provable": provable_reference_count(case, FactView(case, "no_graph").rows(), "connected_to"),
            "kg_provable": provable_reference_count(case, FactView(case, "kg").rows(), "connected_to"),
        }
    return summary


def export_report(root: Path, cases: list[dict], runs: list[dict], identity: str, config: dict, mode: str,
                  budget: dict | None = None, stop_reason: str | None = None) -> None:
    report_dir = root / "benchmark" / "report"
    dataset = config["dataset"]
    prefix, variable = REPORT_OUTPUTS[dataset]
    document = {
        "schema_version": 1,
        "study": {
            "title": "LLM4CIA Architecture Benchmark", "model": MODEL, "case_count": len(cases), "mode": mode,
            "dataset": dataset,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fixture_sha256": config["files"][f"benchmark/{DATASETS[dataset][0]}"], "identity": identity,
            "configuration": config, "shared_budget": budget, "stop_reason": stop_reason,
        },
        "cases": [case_summary(case, dataset) for case in cases],
        "runs": runs, "aggregates": aggregate(runs, discovery=dataset == "discovery"),
    }
    data = json_text(document)
    write_atomic(report_dir / f"{prefix}results.json", data)
    write_atomic(report_dir / f"{prefix}results.js", f"// Generated by python -m benchmark.runner.\nwindow.{variable} = " + data.rstrip() + ";\n")


def run_live(root: Path, cases: list[dict], identity: str, config: dict,
             *, budget_cap_usd: int = 10, full_graph: FullGraph | None = None,
             condition_filter: str | None = None) -> tuple[list[dict], str | None]:
    from benchmark.provider import LiveProvider

    journal = root / "tmp" / "architecture-benchmark" / f"{identity}.json"
    by_id = {case["id"]: case for case in cases}
    dataset = config["dataset"]
    search_mode = dataset in SEARCH_DATASETS
    if dataset == "retrieval":
        from benchmark.retrieval_workflows import RetrievalRun

    if dataset == "discovery":
        from benchmark.target_workflows import DiscoveryRun

        if full_graph is None:
            raise ValueError("The discovery experiment requires the verified full AML graph.")

    with exclusive_file_lock(journal):
        plan = planned_runs(cases, retrieval=search_mode)
        runs = json.loads(journal.read_text(encoding="utf-8")) if journal.exists() else plan
        cell_keys = ("case_id", "architecture", "condition")
        if len(runs) != len(plan) or any(any(row[key] != expected[key] for key in cell_keys) for row, expected in zip(runs, plan)):
            raise ValueError("The benchmark journal does not match the frozen matrix.")
        provider = LiveProvider(root, cap_usd=budget_cap_usd)
        budget = provider.state()
        print(f"Shared cap USD {budget['cap_usd']} with USD {budget['remaining_usd']} remaining.", flush=True)
        stop_reason = None
        for row in runs:
            if row["outcome"] == "running":
                row.update(outcome="error", error="The process was interrupted while this cell was running.",
                           requests=None, input_tokens=None, output_tokens=None, cached_input_tokens=None,
                           reasoning_tokens=None, cost_upper_bound_usd=None)
        write_atomic(journal, json_text(runs))
        for index, row in enumerate(runs, start=1):
            if row["outcome"] != "not_run" or (condition_filter and row["condition"] != condition_filter):
                continue
            row["outcome"] = "running"
            write_atomic(journal, json_text(runs))
            case_id, architecture, condition = (row[key] for key in ("case_id", "architecture", "condition"))
            print(f"[{index}/{len(runs)}] {case_id} {architecture} {condition}", flush=True)
            started = time.monotonic()
            measurement = None
            retrieval = None
            case = by_id[case_id]
            try:
                with provider.session(case_id, f"architecture:{identity}:{case_id}:{architecture}:{condition}") as measurement:
                    if search_mode:
                        if dataset == "discovery":
                            retrieval = DiscoveryRun(case, condition, full_graph if condition == "kg" else None)
                        else:
                            retrieval = RetrievalRun(case, condition)
                        answer = retrieval.solve(architecture, measurement.ask)
                        visible = retrieval.visible_facts()
                    else:
                        view = FactView(case, condition)
                        answer = solve(case, architecture, condition, view, measurement.ask, dataset)
                        visible = view.rows()
                    row["answer"] = answer
                    row["score"] = score_answer(answer, case, visible, config["relation"])
                row["outcome"] = "scored"
                if provider.state()["bound_violation"]:
                    stop_reason = "The provider exceeded a reserved token bound. The shared ledger blocked further inference."
            except EvaluationBudgetError as exc:
                stop_reason = str(exc)
                row.update(outcome="budget_blocked", error=stop_reason)
            except ProviderError as exc:
                row.update(outcome="error", error=str(exc))
                snapshot = provider.state()
                if snapshot["bound_violation"] or snapshot["halted_for_unknown_or_pending_usage"]:
                    stop_reason = "The shared ledger stopped inference because request usage was unsettled."
            except ValueError:
                row.update(outcome="error", error="The response failed the benchmark answer contract.")
            finally:
                row["latency_seconds"] = round(time.monotonic() - started, 3)
                if measurement is not None:
                    row.update(measurement.usage())
                if retrieval is not None:
                    row["retrieval"] = retrieval.measurement()
                write_atomic(journal, json_text(runs))
            if stop_reason:
                break
        export_report(root, cases, runs, identity, config, "live", provider.state(), stop_reason)
    return runs, stop_reason


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Run paid cells under the existing shared budget ledger.")
    mode.add_argument("--export-offline", action="store_true", help="Export the planned matrix when no measured report exists.")
    parser.add_argument("--dataset", choices=DATASETS, default="project", help="Select prepared evidence, evidence retrieval, target discovery, or the synthetic pilot.")
    parser.add_argument("--budget-cap-usd", type=int, default=10,
                        help="Authorized total USD limit for the shared ledger, including prior requests (default: 10).")
    parser.add_argument("--condition", choices=CONDITIONS,
                        help="Run only this evidence condition and preserve every other cell in the same journal.")
    args = parser.parse_args(argv)
    if args.budget_cap_usd < 1:
        parser.error("--budget-cap-usd must be a positive whole dollar amount.")
    if args.condition and not args.live:
        parser.error("--condition requires --live.")
    try:
        filename, relation = DATASETS[args.dataset]
        fixture = json.loads((root / "benchmark" / filename).read_text(encoding="utf-8"))
        validate_fixture(fixture, relation)
        cases = fixture["cases"]
        if args.dataset != "pilot":
            validate_project_cohort(root, cases)
        if args.live and args.dataset in SEARCH_DATASETS:
            validate_retrieval_source(root, cases)
        full_graph = None
        if args.dataset == "discovery":
            from benchmark.full_graph import FullGraph

            full_graph = FullGraph.from_root(root)
            validate_discovery_graph(cases, full_graph)
        identity, config = freeze(root, args.dataset, full_graph=full_graph)
        plan = planned_runs(cases, retrieval=args.dataset in SEARCH_DATASETS)
        print(f"Validated {len(cases)} cases and planned {len(plan)} matched cells. Freeze {identity}.", flush=True)
        prefix, _ = REPORT_OUTPUTS[args.dataset]
        existing = root / "benchmark" / "report" / f"{prefix}results.json"
        existing_study = json.loads(existing.read_text(encoding="utf-8"))["study"] if existing.exists() else {}
        if existing_study.get("dataset", "pilot") != args.dataset:
            existing_study = {}
        if args.live:
            if existing_study.get("mode") == "live" and existing_study.get("identity") != identity:
                raise ValueError("This report directory already contains a different measured freeze.")
            runs, stop = run_live(root, cases, identity, config, budget_cap_usd=args.budget_cap_usd,
                                  full_graph=full_graph, condition_filter=args.condition)
            print(f"Scored {sum(row['outcome'] == 'scored' for row in runs)}/{len(runs)} cells.", flush=True)
            requested = [row for row in runs if not args.condition or row["condition"] == args.condition]
            return int(stop is not None or any(row["outcome"] != "scored" for row in requested))
        if args.export_offline:
            if existing_study.get("mode") == "live":
                print("The measured report remains available. Offline fixture verification passed.", flush=True)
                return 0
            export_report(root, cases, plan, identity, config, "offline")
    except (ValueError, OSError, EvaluationBudgetError, ProviderError) as exc:
        print(f"Benchmark stopped. {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
