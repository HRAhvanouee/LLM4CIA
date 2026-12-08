"""Benchmark safety and accounting tests using synthetic data and mocked HTTP."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from openai import OpenAI
from rdflib import Graph, Literal, Namespace, RDF, URIRef

from llm4cia.usage import ModelUsageCallback, UsageTracker
from scripts import evaluate_scenarios as runner
from scripts.evaluation_budget import (
    BudgetLedger, BudgetTransport, DenyAsyncTransport,
    EvaluationBudgetError, MODEL, close_disabled_async_client, cost_bound, httpx,
)


def usage(inputs=20, outputs=2):
    return {"input_tokens": inputs, "output_tokens": outputs, "total_tokens": inputs + outputs}


def response_body(number=1, *, tool=False):
    output = [{"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "lookup", "arguments": "{}", "status": "completed"}] if tool else [
        {"type": "message", "id": f"msg_{number}", "status": "completed", "role": "assistant",
         "content": [{"type": "output_text", "text": "Checked.", "annotations": []}]}]
    return {"id": f"resp_{number}", "object": "response", "created_at": 1,
            "model": MODEL, "status": "completed", "error": None,
            "incomplete_details": None, "output": output, "usage": usage(),
            "parallel_tool_calls": True, "tools": [], "tool_choice": "auto",
            "metadata": {}, "temperature": 1, "top_p": 1}


def payload(**extra):
    return {"model": MODEL, "input": "check", "max_output_tokens": 8,
            "service_tier": "default", **extra}


def test_budget_prices_long_prompts_and_regional_margin_conservatively():
    assert cost_bound(100, 10) == 385000
    assert cost_bound(272001, 10) == (272001 * 5000 + 10 * 15000) * 11 // 10


def test_persistent_budget_denies_before_paid_transport(tmp_path):
    path = tmp_path / "budget.json"
    first = BudgetLedger(path)
    ticket = first.reserve("dev", "identity", 1_000_000, 100_000, "test")
    first.settle(ticket, usage(1_000_000, 100_000))
    paid = []

    def handler(request):
        if request.url.path.endswith("input_tokens"):
            return httpx.Response(200, json={"input_tokens": 1_000_000})
        paid.append(request)
        return httpx.Response(200, json=response_body())

    ledger = BudgetLedger(path)
    with httpx.Client(transport=BudgetTransport(ledger, "holdout", "same-budget", 8, transport=httpx.MockTransport(handler))) as client:
        with pytest.raises(EvaluationBudgetError):
            client.post("https://api.openai.com/v1/responses", json=payload())
    assert not paid
    assert ledger.report()["committed_or_reserved_usd"] == "7.150000000"
    assert ledger.report()["denied_requests"] == 1


def test_count_failure_and_unpriced_tools_never_dispatch_inference(tmp_path):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(500, json={"error": "offline counter unavailable"})

    ledger = BudgetLedger(tmp_path / "budget.json")
    with httpx.Client(transport=BudgetTransport(ledger, "dev", "identity", 8, transport=httpx.MockTransport(handler))) as client:
        with pytest.raises(EvaluationBudgetError):
            client.post("https://api.openai.com/v1/responses", json=payload())
        with pytest.raises(EvaluationBudgetError):
            client.post("https://api.openai.com/v1/responses", json=payload(tools=[{"type": "web_search"}]))
        with pytest.raises(EvaluationBudgetError):
            client.post("https://api.openai.com/v1/responses", json=payload(prompt={"id": "an-uncounted-hosted-prompt"}))
    assert paths == ["/v1/responses/input_tokens"]
    assert ledger.report()["requests"] == []
    assert ledger.report()["counting_requests"][0]["status"] == "failed"
    assert ledger.report()["counting_requests"][0]["http_status_code"] == 500


def test_sdk_failure_keeps_reservation_and_blocks_followup_without_retry(tmp_path):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.url.path.endswith("input_tokens"):
            return httpx.Response(200, json={"input_tokens": 20})
        return httpx.Response(500, json={"error": {"message": "synthetic failure", "type": "server_error"}})

    ledger = BudgetLedger(tmp_path / "budget.json")
    guarded = httpx.Client(transport=BudgetTransport(ledger, "dev", "identity", 8, transport=httpx.MockTransport(handler)))
    with OpenAI(api_key="offline-test-only", http_client=guarded, max_retries=0) as client:
        with pytest.raises(Exception):
            client.responses.create(**payload())
        with pytest.raises(Exception):
            client.responses.create(**payload())
    assert paths == ["/v1/responses/input_tokens", "/v1/responses"]
    report = ledger.report()
    assert len(report["requests"]) == 1
    assert report["requests"][0]["status"] == "unknown_usage_reservation_retained"
    assert report["committed_or_reserved_usd"] == "0.000143000"


def test_actual_langchain_sdk_tool_followup_passes_guard_each_time(tmp_path):
    requests = []
    paid = []

    def handler(request):
        body = json.loads(request.content)
        requests.append((request.url.path, body))
        if request.url.path.endswith("input_tokens"):
            return httpx.Response(200, json={"input_tokens": 20})
        paid.append(body)
        return httpx.Response(200, json=response_body(len(paid), tool=len(paid) == 1))

    ledger = BudgetLedger(tmp_path / "budget.json")
    sync = httpx.Client(transport=BudgetTransport(ledger, "dev", "identity", 8, transport=httpx.MockTransport(handler)))
    asynchronous = httpx.AsyncClient(transport=DenyAsyncTransport())
    try:
        model = ChatOpenAI(model=MODEL, api_key="offline-test-only", base_url="https://api.openai.com/v1",
                           use_responses_api=True, output_version="responses/v1", max_tokens=8,
                           max_retries=0, service_tier="default", store=False,
                           http_client=sync, http_async_client=asynchronous)
        tool = {"type": "function", "function": {"name": "lookup", "description": "Look up a synthetic fact",
                                                    "parameters": {"type": "object", "properties": {}}}}
        bound = model.bind_tools([tool])
        tracker = UsageTracker(4, "openai", MODEL)
        config = {"callbacks": [ModelUsageCallback(tracker, "test")]}
        user = HumanMessage(content="Inspect the synthetic graph")
        first = bound.invoke([user], config=config)
        assert first.tool_calls[0]["id"] == "call_1"
        bound.invoke([user, first, ToolMessage(content="0 explicit links", tool_call_id="call_1")], config=config)
        assert [p for p, _ in requests] == ["/v1/responses/input_tokens", "/v1/responses"] * 2
        assert requests[0][1]["tools"] == requests[1][1]["tools"]
        assert any(item.get("type") == "function_call_output" for item in requests[2][1]["input"])
        assert tracker.report["model_calls"] == 2
        assert tracker.report["totals"]["input_tokens"] == 40
        assert len(ledger.report()["requests"]) == 2
        assert all(row["status"] == "settled" for row in ledger.report()["requests"])
    finally:
        sync.close()
        close_disabled_async_client(asynchronous)


@pytest.fixture
def synthetic_workspace(tmp_path):
    aas = Namespace("https://admin-shell.io/aas/3/")
    aml = Namespace("https://w3id.org/hsu-aut/AutomationML#")
    model, record_list, record = map(URIRef, ("urn:submodel", "urn:list", "urn:record"))
    op, item, target_prop, reference = map(URIRef, ("urn:op", "urn:item", "urn:target-property", "urn:reference"))
    snapshot = Graph()
    for triple in [
        (model, RDF.type, aas.Submodel), (model, aas.idShort, Literal("DeterministicEngineeringChange")),
        (model, aas.submodelElement, record_list), (record_list, aas.idShort, Literal("ChangeRecords")),
        (record_list, aas.value, record), (record, aas["index"], Literal(4)),
        (record, aas.value, op), (op, aas.idShort, Literal("ChangeType")), (op, aas.value, Literal("DELETE")),
        (record, aas.value, item), (item, aas.idShort, Literal("ItemChange")),
        (item, aas.value, target_prop), (target_prop, aas.idShort, Literal("AMLElement")),
        (target_prop, aas.value, reference), (reference, RDF.type, aas.Reference),
    ]:
        snapshot.add(triple)
    for index, kind, text in ((0, "Submodel", "urn:aml-model"), (1, "File", "plant.aml"), (2, "FragmentReference", "asset-a")):
        key = URIRef(f"urn:key:{index}")
        for triple in ((reference, aas.key, key), (key, aas["index"], Literal(index)),
                       (key, aas.keyType, aas[f"KeyType_{kind}"]), (key, aas.value, Literal(text))):
            snapshot.add(triple)
    snapshot.serialize(destination=tmp_path / "case.ttl", format="turtle")
    support = Graph()
    target = URIRef("urn:asset")
    support.add((target, RDF.type, aml.InternalElement))
    support.add((target, aml.hasID, Literal("asset-a")))
    support.serialize(destination=tmp_path / "AML.ttl", format="turtle")
    (tmp_path / "KG_links.ttl").write_text("", encoding="utf-8")
    source = lambda name: {"path": name, "sha256": runner.digest((tmp_path / name).read_bytes())}
    manifest = {"source_commit": "synthetic", "supporting_graphs": [source("AML.ttl"), source("KG_links.ttl")],
                "cases": [{"id": "DEV", **source("case.ttl"), "split": "development", "request": "Assess the selected removal"},
                          {"id": "BLIND", "path": "must-not-open.ttl", "sha256": "0" * 64, "split": "holdout"}]}
    runner.write_json(tmp_path / "evaluation" / "scenarios.json", manifest)
    write_review(tmp_path, manifest)
    return tmp_path, manifest


def write_review(root, manifest):
    runner.write_json(root / "evaluation/development-source-review.json", {
        "schema_version": 1, "manifest_sha256": runner.digest((root / "evaluation/scenarios.json").read_bytes()),
        "cases": [{"id": case["id"], "source_sha256": case["sha256"], "source_conflicts": []}
                  for case in manifest["cases"] if case["split"] == "development"],
    })


def add_synthetic_workbook(root, manifest, *, shared=False):
    path = root / "requests.xlsx"
    main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    request = "Remove the selected synthetic asset"
    filename = "blind.ttl"
    if shared:
        cells = '<c r="B7" t="s"><v>0</v></c><c r="C7" t="s"><v>1</v></c>'
    else:
        cells = f'<c r="B7" t="inlineStr"><is><t>{request}</t></is></c><c r="C7" t="inlineStr"><is><t>{filename}</t></is></c>'
    with ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{main_ns}" xmlns:r="{rel_ns}"><sheets><sheet name="Cases" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{main_ns}"><sheetData><row r="7">{cells}</row></sheetData></worksheet>')
        if shared:
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{main_ns}"><si><r><t>Remove the selected </t></r><r><t>synthetic asset</t></r></si><si><t>{filename}</t></si></sst>')
    (root / filename).write_bytes((root / "case.ttl").read_bytes())
    manifest["cases"][1].update(path=filename, sha256=runner.digest((root / filename).read_bytes()), workbook_row=7)
    manifest["source"] = {"workbook": {"path": path.name, "sha256": runner.digest(path.read_bytes()),
                                       "sheet": "Cases", "columns": {"request": "B", "filename": "C"}}}
    runner.write_json(root / "evaluation/scenarios.json", manifest)
    write_review(root, manifest)
    return request


@pytest.mark.parametrize("legacy_path", ["RDF-based EC Senarios/EC01.ttl", "RDF-based EC Senarios/Applied_ECs.xlsx",
                                         "AML.ttl", "EC.ttl", "KG_links.ttl"])
def test_frozen_sources_resolve_after_rdf_relocation(tmp_path, legacy_path):
    source = b"frozen fixture"
    entry = {"path": legacy_path, "sha256": runner.digest(source)}
    relocated = tmp_path / "rdf" / Path(legacy_path).name
    relocated.parent.mkdir()
    relocated.write_bytes(source)

    assert runner.checked_source(tmp_path, entry) == relocated

    relocated.write_bytes(b"changed fixture")
    with pytest.raises(runner.EvaluationInputError, match="missing or has changed"):
        runner.checked_source(tmp_path, entry)


def test_preflight_preserves_relative_iris_after_relocation(synthetic_workspace):
    root, manifest = synthetic_workspace
    case = manifest["cases"][0]
    support = manifest["supporting_graphs"]
    old_snapshot = root / "RDF-based EC Senarios" / "EC01.ttl"
    old_snapshot.parent.mkdir()
    case["path"] = old_snapshot.relative_to(root).as_posix()
    old_snapshot.write_bytes((root / "case.ttl").read_bytes())
    old_support = root / support[0]["path"]
    relative_triple = b"\n<#relative> <urn:test:predicate> <urn:test:object> .\n"
    for path, entry in ((old_snapshot, case), (old_support, support[0])):
        contents = path.read_bytes() + relative_triple
        path.write_bytes(contents)
        entry["sha256"] = runner.digest(contents)
    original, _, _ = runner.preflight(root, case, support, False)

    relocated = root / "rdf"
    relocated.mkdir()
    for path in (old_snapshot, old_support, root / support[1]["path"]):
        path.rename(relocated / path.name)
    moved, _, _ = runner.preflight(root, case, support, False)

    assert set(moved.graph) == set(original.graph)
    for path in (old_snapshot, old_support):
        assert (URIRef(f"{path.as_uri()}#relative"), URIRef("urn:test:predicate"), URIRef("urn:test:object")) in moved.graph


def test_default_preflight_is_offline_and_uses_actual_metadata_index(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace
    monkeypatch.setattr(runner, "execute_live", lambda *a, **kw: pytest.fail("offline run attempted inference"))
    assert runner.main([], root=root) == 0
    summary = json.loads((root / "tmp/scenario-evaluation/summary.json").read_text())
    assert [case["id"] for case in summary["cases"]] == ["DEV"]
    assert summary["new_model_calls"] == 0
    record = json.loads((root / summary["cases"][0]["result_path"]).read_text())
    assert record["preflight"]["change_indices"] == [5]
    assert record["preflight"]["source_validation"] == "passed"
    assert record["preflight"]["explicit_target_neighborhood"][0]["interface_count"] == 0
    assert not (root / "tmp/scenario-evaluation/budget.json").exists()


def test_holdout_requires_matching_freeze_before_opening_any_case(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace
    monkeypatch.setattr(runner, "preflight", lambda *a: pytest.fail("holdout was opened before matching freeze"))
    assert runner.main(["--split", "holdout"], root=root) == 2
    assert runner.main(["--write-freeze", "tmp/freeze.json"], root=root) == 0
    (root / "llm4cia").mkdir()
    (root / "llm4cia" / "new.py").write_text("changed = True\n", encoding="utf-8")
    assert runner.main(["--split", "holdout", "--frozen-run", "tmp/freeze.json"], root=root) == 2


def test_live_cannot_disable_source_review_with_missing_path(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace
    monkeypatch.setattr(runner, "execute_live", lambda *a, **kw: pytest.fail("missing source audit attempted inference"))
    monkeypatch.setattr(runner, "preflight", lambda *a: pytest.fail("source opened without required audit"))
    assert runner.main(["--live", "--source-review", "missing-audit.json"], root=root) == 2


def test_live_review_must_cover_unselected_development_cases(synthetic_workspace, monkeypatch):
    root, manifest = synthetic_workspace
    manifest["cases"].append({**manifest["cases"][0], "id": "DEV2"})
    runner.write_json(root / "evaluation/scenarios.json", manifest)
    review_path = root / "evaluation/development-source-review.json"
    review = json.loads(review_path.read_text())
    review["manifest_sha256"] = runner.digest((root / "evaluation/scenarios.json").read_bytes())
    runner.write_json(review_path, review)
    monkeypatch.setattr(runner, "preflight", lambda *a: pytest.fail("partial audit opened a source"))
    assert runner.main(["--live", "--cases", "DEV"], root=root) == 2


@pytest.mark.parametrize("shared", [False, True])
def test_holdout_uses_original_frozen_workbook_request_once_across_output_dirs_and_new_freezes(synthetic_workspace, monkeypatch, shared):
    root, manifest = synthetic_workspace
    expected = add_synthetic_workbook(root, manifest, shared=shared)
    assert runner.main(["--write-freeze", "tmp/freeze.json"], root=root) == 0
    original = runner.preflight
    requests = []

    def observed(root, case, *args):
        attempt = runner.HoldoutAttempts(root).prior(case)
        assert attempt["status"] == "reserved_before_source_access"
        requests.append(case["request"])
        return original(root, case, *args)

    monkeypatch.setattr(runner, "preflight", observed)
    options = ["--split", "holdout", "--frozen-run", "tmp/freeze.json"]
    assert runner.main(options, root=root) == 0
    assert requests == [expected]
    assert runner.main(options + ["--output-dir", "tmp/another-output"], root=root) == 1
    before_runtime = runner.runtime_identity()
    monkeypatch.setattr(runner, "runtime_identity", lambda: {**before_runtime, "python": "changed runtime"})
    assert runner.main(["--write-freeze", "tmp/new-freeze.json"], root=root) == 0
    assert runner.main(["--split", "holdout", "--frozen-run", "tmp/new-freeze.json", "--output-dir", "tmp/third-output"], root=root) == 2
    assert requests == [expected]
    summary = json.loads((root / "tmp/another-output/summary.json").read_text())
    assert summary["cases"][0]["status"] == "holdout_already_attempted"
    assert summary["cases"][0]["source_reopened"] is False
    assert summary["request_protocol"] == "workbook"


def test_entire_holdout_cohort_uses_first_freeze_even_for_an_unattempted_case(synthetic_workspace, monkeypatch):
    root, manifest = synthetic_workspace
    add_synthetic_workbook(root, manifest)
    second_path = root / "blind2.ttl"
    second_path.write_bytes((root / "blind.ttl").read_bytes() + b"\n# second synthetic snapshot\n")
    manifest["cases"].append({"id": "BLIND2", "path": second_path.name,
                              "sha256": runner.digest(second_path.read_bytes()), "split": "holdout", "workbook_row": 8})
    runner.write_json(root / "evaluation/scenarios.json", manifest)
    write_review(root, manifest)
    assert runner.main(["--write-freeze", "tmp/freeze-a.json"], root=root) == 0
    assert runner.main(["--split", "holdout", "--cases", "BLIND", "--frozen-run", "tmp/freeze-a.json"], root=root) == 0
    registry = json.loads((root / "tmp/scenario-evaluation/holdout-attempts.json").read_text())
    assert registry["frozen_run_identity"] == json.loads((root / "tmp/freeze-a.json").read_text())["identity"]
    assert set(registry["attempts"]) == {"BLIND"}
    runtime = runner.runtime_identity()
    monkeypatch.setattr(runner, "runtime_identity", lambda: {**runtime, "python": "tuned runtime"})
    assert runner.main(["--write-freeze", "tmp/freeze-b.json"], root=root) == 0
    monkeypatch.setattr(runner, "workbook_request", lambda *a: pytest.fail("unattempted holdout workbook read after cohort tuning"))
    monkeypatch.setattr(runner, "preflight", lambda *a: pytest.fail("unattempted holdout snapshot read after cohort tuning"))
    assert runner.main(["--split", "holdout", "--cases", "BLIND2", "--frozen-run", "tmp/freeze-b.json"], root=root) == 2
    assert runner.HoldoutAttempts(root).prior(manifest["cases"][-1]) is None


def test_interrupted_holdout_attempt_is_consumed_before_workbook_open(synthetic_workspace, monkeypatch):
    root, manifest = synthetic_workspace
    add_synthetic_workbook(root, manifest)
    assert runner.main(["--write-freeze", "tmp/freeze.json"], root=root) == 0
    opens = []

    def interrupted(root, manifest, case):
        assert runner.HoldoutAttempts(root).prior(case)["status"] == "reserved_before_source_access"
        opens.append(1)
        raise KeyboardInterrupt

    monkeypatch.setattr(runner, "workbook_request", interrupted)
    options = ["--split", "holdout", "--frozen-run", "tmp/freeze.json"]
    with pytest.raises(KeyboardInterrupt):
        runner.main(options, root=root)
    assert runner.HoldoutAttempts(root).prior(manifest["cases"][1])["status"] == "interrupted"
    assert runner.main(options + ["--output-dir", "tmp/changed-output"], root=root) == 1
    assert opens == [1]


def test_runtime_version_drift_rejects_holdout_before_source_access(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace
    assert runner.main(["--write-freeze", "tmp/freeze.json"], root=root) == 0
    runtime = runner.runtime_identity()
    monkeypatch.setattr(runner, "runtime_identity", lambda: {**runtime, "installed_dependencies": {"openai": "different"}})
    monkeypatch.setattr(runner, "workbook_request", lambda *a: pytest.fail("workbook opened after runtime drift"))
    assert runner.main(["--split", "holdout", "--frozen-run", "tmp/freeze.json"], root=root) == 2
    assert not (root / "tmp/scenario-evaluation/holdout-attempts.json").exists()


def test_reviewed_input_conflict_blocks_paid_probe_even_if_partial_sources_allowed(synthetic_workspace, monkeypatch):
    root, manifest = synthetic_workspace
    runner.write_json(root / "evaluation/development-source-review.json", {
        "schema_version": 1, "manifest_sha256": runner.digest((root / "evaluation/scenarios.json").read_bytes()),
        "cases": [{"id": "DEV", "source_sha256": manifest["cases"][0]["sha256"],
                   "source_conflicts": [{"kind": "requested_value_differs_from_formal_change"}]}],
    })
    monkeypatch.setattr(runner, "execute_live", lambda *a, **kw: pytest.fail("conflicting input attempted inference"))
    assert runner.main(["--live", "--allow-source-incomplete"], root=root) == 0
    summary = json.loads((root / "tmp/scenario-evaluation/summary.json").read_text())
    assert summary["cases"][0]["status"] == "source_conflict"
    assert summary["budget"]["requests"] == []


def test_modified_source_is_rejected_before_any_inference(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace
    (root / "case.ttl").write_text("# modified frozen source\n", encoding="utf-8")
    monkeypatch.setattr(runner, "execute_live", lambda *a, **kw: pytest.fail("changed input attempted inference"))
    assert runner.main(["--live"], root=root) == 1
    summary = json.loads((root / "tmp/scenario-evaluation/summary.json").read_text())
    assert summary["cases"][0]["status"] == "failed"
    assert summary["budget"]["requests"] == []


def test_failure_preserves_usage_and_never_serializes_sdk_error(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace

    def fail(settings, client, metadata, *, usage_sink, **kwargs):
        result_paths = list((root / "tmp/scenario-evaluation").glob("*/live/DEV/result.json"))
        assert len(result_paths) == 1
        assert json.loads(result_paths[0].read_text())["status"] == "inference_started"
        usage_sink({"model_calls": 1, "usage_complete": False, "totals": {"input_tokens": None, "output_tokens": None}})
        raise RuntimeError("DO_NOT_PRINT_SECRET")

    monkeypatch.setattr(runner, "execute_live", fail)
    assert runner.main(["--live"], root=root) == 1
    summary = json.loads((root / "tmp/scenario-evaluation/summary.json").read_text())
    record = json.loads((root / summary["cases"][0]["result_path"]).read_text())
    assert record["error_type"] == "RuntimeError"
    assert record["usage"]["model_calls"] == 1
    assert "DO_NOT_PRINT_SECRET" not in json.dumps(record)


def test_resume_reports_zero_new_usage_without_presenting_fresh_measurement(synthetic_workspace, monkeypatch):
    root, _ = synthetic_workspace
    calls = []

    def complete(settings, client, metadata, **kwargs):
        calls.append(1)
        expected = metadata["selected_record_uris"]
        return {"selected_changes": [{"uri": uri} for uri in expected], "complete": True,
                "consistency_checked": True, "evidence_packets": [],
                "impact_json": {"analyzed_change_uris": expected, "change_analyses": [{"change_uri": uri} for uri in expected],
                                "affected_assets": [], "needs_more_evidence": False},
                "usage": {"model_calls": 2, "usage_complete": True, "totals": usage(3, 2)}}

    monkeypatch.setattr(runner, "execute_live", complete)
    assert runner.main(["--live"], root=root) == 0
    assert runner.main(["--live"], root=root) == 0
    assert calls == [1]
    summary = json.loads((root / "tmp/scenario-evaluation/summary.json").read_text())
    assert summary["new_model_calls"] == 0
    assert summary["cases"][0]["status"] == "reused_identical_run"
    assert summary["cases"][0]["original_usage"]["model_calls"] == 2


def test_result_validator_checks_real_uri_binding_not_just_reference_existence():
    result = {"selected_changes": [{"uri": "urn:change"}], "complete": True, "consistency_checked": True,
              "impact_json": {"analyzed_change_uris": ["urn:change"], "change_analyses": [{"change_uri": "urn:change"}],
                              "affected_assets": [{"asset_uri": "urn:asset", "evidence_refs": ["Q1:R1"]}]},
              "evidence_packets": [{"packet_id": "Q1", "raw_results": {"results": {"bindings": [{"other": {"type": "uri", "value": "urn:other"}}]}}}]}
    assert runner.validate_result(result, ["urn:change"])["errors"] == ["asset_not_bound_in_cited_row"]
