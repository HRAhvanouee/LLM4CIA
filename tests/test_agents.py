"""Agent role/repair/retry tests using synthetic in-memory dependencies only."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from llm4cia.agents import AgentBudgetExceededError, AgentError, AgentTeam, QueryGenerationError, QuotaExceededError, RateLimitError, RetryPolicy, normalize_content, parse_agent_json
from llm4cia.config import Settings
from llm4cia.evidence import EvidenceStore
from llm4cia.graph import GraphQueryError, RDFLibGraphClient
from llm4cia.prompts import ONTOLOGY_CONTEXT, SPARQL_AGENT_PROMPT


QUERY = "PREFIX local: <urn:local:>\nSELECT ?asset WHERE { ?asset local:property ?value }"
RAW = {"head": {"vars": ["asset"]}, "results": {"bindings": [{"asset": {"type": "uri", "value": "urn:asset:changed"}}]}}


class ScriptedAgent:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def invoke(self, payload, config=None):
        self.calls.append((payload, config))
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        if callable(output):
            output = output(payload)
        return {"messages": [SimpleNamespace(content=output)]}


class Graph:
    def __init__(self, outputs=None):
        self.outputs = list(outputs or [RAW])
        self.calls = []

    def execute(self, query):
        self.calls.append(query)
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return output


@pytest.fixture
def settings(tmp_path):
    return Settings.from_env(tmp_path, environ={
        "OPENAI_API_KEY": "synthetic-model-secret", "OPENAI_MODELS": "synthetic-model",
        "MAX_AGENT_STEPS": "9", "LLM_RETRIES": "0", "MAX_QUERY_ATTEMPTS": "3",
    })


def team(settings, orchestrator=(), query=(), impact=(), graph=None):
    agents = [ScriptedAgent(orchestrator), ScriptedAgent(query), ScriptedAgent(impact)]
    created = []
    selected = []

    def create(**kwargs):
        created.append(kwargs)
        return agents[len(created) - 1]

    def model_factory(provider, model):
        selected.append((provider, model))
        return "synthetic-llm"

    instance = AgentTeam(
        settings, SimpleNamespace(create_model=model_factory), graph or Graph(), "openai", "synthetic-model",
        EvidenceStore(), agent_factory=create,
    )
    return instance, agents, created, selected


def test_planning_uses_real_orchestration_role_and_bounded_selected_context(settings):
    instance, agents, created, selected = team(settings, orchestrator=[json.dumps({"retrieval_tasks": ["Resolve selected target", "Resolve selected target", "Retrieve interfaces", "Retrieve owners", "Extra"]})])
    tasks = instance.plan("Analyze this modification", '{"selected_change_uris":["urn:change:chosen"]}')
    assert tasks == ["Resolve selected target", "Retrieve interfaces", "Retrieve owners"]
    payload, config = agents[0].calls[0]
    assert "TASK=PLAN" in payload["messages"][0]["content"]
    assert "urn:change:chosen" in payload["messages"][0]["content"]
    assert config["recursion_limit"] == 9
    assert config["callbacks"][0].tracker is instance.usage_tracker
    assert selected == [("openai", "synthetic-model")]
    assert created[0]["tools"] == []
    assert [tool.__name__ for tool in created[1]["tools"]] == ["lookup_schema"]
    assert created[2]["tools"][0].__name__ == "inspect_dependencies"
    assert "ReferenceElement" in created[1]["system_prompt"]


@pytest.mark.parametrize('bad', [
    'SELECT ?asset WHERE { BIND(<urn:target> AS ?target) { ?asset <urn:p> ?related . FILTER(?related = ?target) } UNION { ?asset <urn:q> ?related } }',
    'SELECT ?asset WHERE { VALUES ?asset { <urn:target> } { ?asset <urn:p> ?value } UNION { ?asset <urn:q> ?value } }',
])
def test_live_union_scope_and_late_anchor_failures_are_repaired_before_execution(settings, bad):
    class LocalGraph(Graph):
        def execute_bounded(self, query, timeout):
            assert timeout == settings.graphdb_timeout
            return self.execute(query)
    graph = LocalGraph()
    instance, agents, _, _ = team(settings, query=[bad, QUERY], graph=graph)
    packet = instance.retrieve('Retrieve the selected target dependency')
    assert packet['row_count'] == 1
    assert len(graph.calls) == 1
    assert len(agents[1].calls) == 2
    assert instance.retrieval_diagnostics[0]['status'] == 'failed'
    assert 'UNION' in agents[1].calls[1][0]['messages'][0]['content']


@pytest.mark.parametrize("mode,uris", [("CIA", ["urn:change:selected"]), ("INFORMATIONAL", []), ("NEEDS_SELECTION", [])])
def test_scope_resolution_uses_only_catalog_and_original_request(settings, mode, uris):
    instance, agents, _, _ = team(settings, orchestrator=['```json\n' + json.dumps({"mode": mode, "change_uris": uris}) + '\n```'])
    resolved = instance.resolve_scope("Which modification affects this target?", '{"uri":"urn:change:selected"}')
    assert resolved == {"mode": mode, "change_uris": uris}
    assert instance.user_request == "Which modification affects this target?"
    content = agents[0].calls[0][0]["messages"][0]["content"]
    assert "TASK=RESOLVE_SCOPE" in content
    assert "COMPACT_CHANGE_RECORD_CATALOG" in content
    assert instance.graph_client.calls == []


@pytest.mark.parametrize("payload", [
    {}, {"mode": [], "change_uris": []}, {"mode": "CIA", "change_uris": []},
    {"mode": "INFORMATIONAL", "change_uris": ["urn:change:unselected"]},
    {"mode": "CIA", "change_uris": "urn:change:selected"},
])
def test_invalid_scope_shapes_fail_before_graph_or_planning(settings, payload):
    instance, _, _, _ = team(settings, orchestrator=[json.dumps(payload)])
    with pytest.raises(AgentError, match="scope decision"):
        instance.resolve_scope("Request", "Catalog")
    assert instance.graph_client.calls == []


def test_real_scope_resolver_accepts_only_exact_file_identity_from_native_catalog(settings):
    from llm4cia.scope import ChangeScopeResolver
    file_uri = "file:///workspace/export/https%3A%2F%2Fexample.test%2FChangeRecords%5B0%5D.None"
    records = [{"uri": file_uri, "list_uri": "file:///workspace/export/list", "number": 1, "type": "PATCH",
                "target_uris": ["urn:asset:pump"], "facts": [], "state_differences": []}]
    instance, agents, _, _ = team(settings, orchestrator=[json.dumps({"mode": "CIA", "change_uris": [file_uri]})])
    selected = ChangeScopeResolver().resolve("Analyze the pump modification", records, None, instance)
    assert selected == records
    assert len(agents[0].calls) == 1
    assert instance.graph_client.calls == []


@pytest.mark.parametrize("catalog", [
    "", "Not a JSON catalog", "[]",
    '{"uri":"file:///workspace/export/record"}',
    '["file:///workspace/export/record"]',
    '[{"uri":"file:///workspace/export/record"}]',
])
def test_file_scope_decision_rejects_empty_or_forged_catalog_text(settings, catalog):
    file_uri = "file:///workspace/export/record"
    instance, _, _, _ = team(settings, orchestrator=[json.dumps({"mode": "CIA", "change_uris": [file_uri]})])
    with pytest.raises(AgentError, match="scope decision"):
        instance.resolve_scope("Analyze the pump modification", catalog)


def test_file_scope_decision_rejects_unlisted_file_even_with_a_valid_catalog(settings):
    from llm4cia.scope import ChangeScopeResolver
    record = {"uri": "file:///workspace/export/selected", "list_uri": "urn:list", "number": 1, "type": "PATCH", "target_uris": []}
    instance, _, _, _ = team(settings, orchestrator=[json.dumps({"mode": "CIA", "change_uris": ["file:///workspace/export/unselected"]})])
    with pytest.raises(AgentError, match="scope decision"):
        instance.resolve_scope("Analyze the pump modification", ChangeScopeResolver._catalog([record]))


def test_prompt_uses_the_actual_singular_aas_reference_vocabulary():
    mandatory = ONTOLOGY_CONTEXT.split("MANDATORY SEMANTIC CORRECTIONS:", 1)[1]
    assert "aas:key entries" in mandatory
    assert "aas:keyType" in mandatory
    assert "aas:index" in mandatory
    assert "aas:KeyType_FragmentReference" in mandatory
    assert "aas:keys" not in mandatory
    assert "aas:type" not in mandatory
    assert "Do not use LIMIT or OFFSET" in SPARQL_AGENT_PROMPT


def test_validation_repairs_query_then_executes_once_with_custom_prefix_intact(settings):
    graph = Graph()
    instance, agents, _, _ = team(settings, query=["DELETE WHERE { ?s ?p ?o }", QUERY], graph=graph)
    packet = instance.retrieve("Fetch the selected target")
    assert len(graph.calls) == 1
    assert "PREFIX local: <urn:local:>" in graph.calls[0]
    assert packet["packet_id"] == "Q1"
    assert len(agents[1].calls) == 2
    repair = agents[1].calls[1][0]["messages"][0]["content"]
    assert "PREVIOUS_QUERY_ERROR" in repair
    assert "Invalid SPARQL syntax" in repair


def test_execution_failure_reaches_repair_as_sanitized_actual_error(settings):
    graph = Graph([GraphQueryError("Endpoint failed with synthetic-model-secret Bearer extra-token"), RAW])
    instance, agents, _, _ = team(settings, query=[QUERY, QUERY], graph=graph)
    instance.retrieve("Fetch relationships")
    repair = agents[1].calls[1][0]["messages"][0]["content"]
    assert "Endpoint failed" in repair
    assert "synthetic-model-secret" not in repair
    assert "extra-token" not in repair
    assert len(graph.calls) == 2
    assert len(instance.store.packets) == 1


def test_invalid_query_attempts_are_bounded(settings):
    graph = Graph()
    instance, agents, _, _ = team(settings, query=["bad syntax"] * 3, graph=graph)
    with pytest.raises(QueryGenerationError, match="3 attempts"):
        instance.retrieve("Fetch target")
    assert len(agents[1].calls) == 3
    assert graph.calls == []
    assert instance.store.packets == []


@pytest.mark.parametrize("count", [51, 130])
def test_complete_returned_rows_are_partitioned_without_hiding_evidence(settings, count):
    rows = [{"asset": {"type": "uri", "value": f"urn:asset:item:{number}"}} for number in range(count)]
    graph = Graph([{"head": {"vars": ["asset"]}, "results": {"bindings": rows}}])
    instance, _, _, _ = team(settings, query=[QUERY], graph=graph)
    first = instance.retrieve("Retrieve explicitly scoped engineering assets")
    packets = instance.store.packets
    assert first["total_row_count"] == count
    assert first["packet_ids"] == [packet["packet_id"] for packet in packets]
    assert len(graph.calls) == 1
    assert sum(packet["row_count"] for packet in packets) == count
    assert all(not packet["truncated"] for packet in packets)
    observed = set()
    for packet in packets:
        for index, binding in enumerate(packet["raw_results"]["results"]["bindings"], 1):
            uri = binding["asset"]["value"]
            observed.add(uri)
            assert instance.store.validates_asset_reference(f"{packet['packet_id']}:R{index}", uri)
    assert observed == {row["asset"]["value"] for row in rows}


@pytest.mark.parametrize("sliced", [QUERY + " LIMIT 1", QUERY + " OFFSET 0", "SELECT ?asset WHERE { { SELECT ?asset WHERE { ?asset ?p ?o } LIMIT 1 } }"])
def test_model_generated_result_slices_are_repaired_before_graph_execution(settings, sliced):
    graph = Graph()
    instance, agents, _, _ = team(settings, query=[sliced, QUERY], graph=graph)
    instance.retrieve("Retrieve complete scoped evidence")
    assert graph.calls == [QUERY]
    repair = agents[1].calls[1][0]["messages"][0]["content"]
    assert "LIMIT/OFFSET" in repair


def test_limit_keyword_inside_literal_is_allowed(settings):
    query = 'SELECT ?asset WHERE { ?asset ?p "LIMIT OFFSET" }'
    graph = Graph()
    instance, _, _, _ = team(settings, query=[query], graph=graph)
    instance.retrieve("Find the explicitly named literal")
    assert graph.calls == [query]


def test_oversized_returned_results_are_repaired_before_any_packet_is_registered(settings):
    graph = Graph()
    instance, agents, _, _ = team(settings, query=[QUERY, QUERY], graph=graph)
    too_many = [{"asset": {"type": "uri", "value": f"urn:many:{number}"}} for number in range(instance.max_total_rows + 1)]
    graph.outputs = [{"head": {"vars": ["asset"]}, "results": {"bindings": too_many}}, RAW]
    returned = instance.retrieve("Retrieve narrowly scoped evidence")
    assert returned["packet_id"] == "Q1"
    assert len(instance.store.packets) == 1
    assert instance.store.packets[0]["raw_results"] == RAW
    assert "exceeding evidence capacity" in agents[1].calls[1][0]["messages"][0]["content"]


def test_dependency_capacity_error_is_explicit_and_no_partial_rows_enter_store(settings):
    graph = Graph()
    instance, _, _, _ = team(settings, graph=graph)
    too_many = [{"asset": {"type": "uri", "value": f"urn:many:{number}"}} for number in range(instance.max_total_rows + 1)]
    graph.outputs = [{"head": {"vars": ["asset"]}, "results": {"bindings": too_many}}]
    text = instance.inspect_dependencies("urn:asset:changed")
    assert text.startswith("ERROR:")
    assert "No partial evidence was recorded" in text
    assert instance.store.packets == []
    assert f"LIMIT {instance.max_total_rows + 1}" in graph.calls[0]
    assert "UNRESOLVED RETRIEVAL REQUIREMENTS" in instance.store.context()


def test_dependency_tool_records_same_store_ids_and_projects_source_uri(settings):
    graph = Graph([RAW, RAW])
    instance, _, _, _ = team(settings, query=[QUERY], graph=graph)
    instance.retrieve("Initial retrieval")
    text = instance.inspect_dependencies("urn:asset:changed")
    assert "RECORDED EVIDENCE Q2" in text
    assert "Q2:R1" in text
    assert "DEP:" not in text
    assert "BIND(<urn:asset:changed> AS ?resource)" in graph.calls[1]
    assert len(instance.store.packets) == 2
    assert instance.store.validates_asset_reference("Q2:R1", "urn:asset:changed")


def test_dependency_query_executes_scoped_relations_on_a_real_offline_graph(settings):
    from rdflib import Graph as RDFGraph

    rdf = RDFGraph().parse(data="""@prefix ex: <urn:example:> .
      ex:target ex:connected ex:neighbor .
      ex:owner ex:contains ex:target .
      ex:unrelated ex:connected ex:elsewhere .
    """, format="turtle")
    instance, _, _, _ = team(settings, graph=RDFLibGraphClient(rdf))
    output = instance.inspect_dependencies("urn:example:target")
    rows = instance.store.packets[0]["raw_results"]["results"]["bindings"]
    assert {item["related"]["value"] for item in rows} == {"urn:example:neighbor", "urn:example:owner"}
    assert all(item["resource"]["value"] == "urn:example:target" for item in rows)
    assert "urn:example:unrelated" not in output


@pytest.mark.parametrize("uri", ["asset label", "urn:x> } UNION { ?s ?p ?o", None, "http://example.test/\nx"])
def test_unsafe_dependency_uri_never_reaches_graph(settings, uri):
    graph = Graph()
    instance, _, _, _ = team(settings, graph=graph)
    assert instance.inspect_dependencies(uri).startswith("ERROR:")
    assert graph.calls == []


def test_dependency_failures_return_no_secret_text_or_false_evidence(settings):
    instance, _, _, _ = team(settings, graph=Graph([RuntimeError("synthetic-model-secret")]))
    text = instance.inspect_dependencies("urn:asset:changed")
    assert "synthetic-model-secret" not in text
    assert text.startswith("ERROR:")
    assert instance.store.packets == []


def test_analysis_sees_original_scope_and_records_dependencies_during_invocation(settings):
    instance, agents, _, _ = team(settings)
    instance.store.add(QUERY, RAW)

    def impact(payload):
        assert "urn:change:selected" in payload["messages"][0]["content"]
        assert "Q1:R1" in payload["messages"][0]["content"]
        assert "Q2:R1" in instance.inspect_dependencies("urn:asset:changed")
        return [{"type": "text", "text": '{"impact_level":"LOW","detail":"literal { braces }"}'}]

    agents[2].outputs.append(impact)
    parsed = instance.analyze("Original request", '{"selected_change_uris":["urn:change:selected"]}')
    assert parsed["detail"] == "literal { braces }"
    assert instance.last_analysis_packet_count == 2
    assert len(instance.store.packets) == 2


def test_summary_cannot_append_new_model_written_impact_claims(settings):
    instance, agents, _, _ = team(settings, orchestrator=[json.dumps({"consistent": True, "issues": [], "summary": "Invented unsupported engineering conclusion"})])
    text = instance.summarize("Request", {"impact_level": "LOW", "needs_more_evidence": False, "affected_assets": []}, 2)
    assert instance.consistency_checked is True
    assert instance.consistency_issues == []
    assert "Impact level: LOW" in text
    assert "Invented unsupported" not in text
    assert "TASK=FINAL_CONSISTENCY" in agents[0].calls[0][0]["messages"][0]["content"]


def test_consistency_issues_are_exposed_to_service(settings):
    instance, _, _, _ = team(settings, orchestrator=[json.dumps({"consistent": False, "issues": ["Selected record coverage is incomplete."], "summary": "Incomplete."})])
    text = instance.summarize("Request", {"impact_level": "UNKNOWN", "needs_more_evidence": False, "affected_assets": []}, 1)
    assert instance.consistency_issues == ["Selected record coverage is incomplete."]
    assert "Additional evidence required: yes" in text


@pytest.mark.parametrize("output", [RuntimeError("synthetic-model-secret"), "not JSON", '{"consistent":"true","issues":[]}'])
def test_summary_failure_preserves_analysis_with_safe_deterministic_fallback(settings, output):
    instance, _, _, _ = team(settings, orchestrator=[output])
    text = instance.summarize("Request", {"impact_level": "MEDIUM", "needs_more_evidence": True, "affected_assets": []}, 3)
    assert "Impact level: MEDIUM" in text
    assert "synthetic-model-secret" not in text
    assert instance.consistency_checked is False
    assert instance.consistency_error


def test_unavailable_consistency_cannot_be_summarized_as_complete(settings):
    instance, _, _, _ = team(settings, orchestrator=["invalid JSON"])
    text = instance.summarize("Request", {"impact_level": "LOW", "needs_more_evidence": False, "affected_assets": []}, 1)
    assert "Additional evidence required: yes" in text


def correction_impact():
    return {
        "impact_level": "UNKNOWN", "needs_more_evidence": False,
        "analyzed_change_uris": ["urn:change:selected"],
        "change_analyses": [{"change_uri": "urn:change:selected", "impact_summary": "Direct target is identified; physical severity is unknown."}],
        "missing_information": [], "affected_assets": [],
        "direct_impact": "The selected target is changed.",
        "indirect_impact": "The two resources are siblings; no parent-child effect is asserted.",
        "evidence_summary": "Existing graph rows establish shared ownership, not physical severity.",
        "recommendation": "Validate process consequences separately.",
    }


def test_review_exposes_separate_correction_without_mutating_or_certifying_original(settings):
    original = {"impact_level": "HIGH", "needs_more_evidence": False, "affected_assets": []}
    corrected = correction_impact()
    issues = ["Siblings were incorrectly described as parent and child.", "Physical severity is not established by the graph."]
    instance, agents, _, _ = team(settings, orchestrator=[json.dumps({"consistent": False, "issues": issues, "corrected_impact": corrected})])
    summary = instance.summarize("Request", original, 1)
    assert original == {"impact_level": "HIGH", "needs_more_evidence": False, "affected_assets": []}
    assert instance.correction_candidate == corrected
    assert instance.consistency_issues == instance.corrected_issues == issues
    assert not instance.correction_accepted
    assert instance.consistency_checked and not instance.correction_error
    assert "flagged issues" in summary and "Additional evidence required: yes" in summary
    assert len(agents[0].calls) == instance.usage_report["model_calls"] == 1


@pytest.mark.parametrize("candidate", [[], "JSON text", True, {},
    {**correction_impact(), "needs_more_evidence": "false"},
    {**correction_impact(), "change_analyses": ["not an object"]},
    {**correction_impact(), "affected_assets": [{"asset_uri": "urn:x", "asset_name": "x", "impact_kind": "DIRECT", "evidence_status": "CONFIRMED", "evidence_refs": "Q1:R1"}]},
    {**correction_impact(), "extra_score": float("nan")},
])
def test_malformed_correction_keeps_original_review_issues(settings, candidate):
    instance, _, _, _ = team(settings, orchestrator=[json.dumps({"consistent": False, "issues": ["Original unsupported interpretation."], "corrected_impact": candidate})])
    instance.summarize("Request", {"impact_level": "HIGH", "needs_more_evidence": False}, 1)
    assert instance.consistency_checked
    assert instance.consistency_issues == ["Original unsupported interpretation."]
    assert instance.correction_candidate is None and instance.correction_error
    assert instance.corrected_issues == []


@pytest.mark.parametrize("consistent,issues", [(True, []), (False, []), (False, [" "])])
def test_correction_requires_a_concrete_failure_of_original_impact(settings, consistent, issues):
    instance, _, _, _ = team(settings, orchestrator=[json.dumps({"consistent": consistent, "issues": issues, "corrected_impact": correction_impact()})])
    instance.summarize("Request", {"impact_level": "UNKNOWN", "needs_more_evidence": False}, 1)
    assert instance.correction_candidate is None
    assert instance.correction_error


def test_adopted_correction_has_explicit_summary_and_next_review_resets_candidate(settings):
    instance, _, _, _ = team(settings, orchestrator=[
        json.dumps({"consistent": False, "issues": ["Unsupported severity."], "corrected_impact": correction_impact()}),
        json.dumps({"consistent": True, "issues": [], "corrected_impact": None}),
    ])
    original = {"impact_level": "HIGH", "needs_more_evidence": False}
    instance.summarize("Request", original, 1)
    # These assignments model the service's independent validation/adoption.
    instance.consistency_issues = []
    instance.correction_accepted = True
    summary = instance._deterministic_summary(instance.correction_candidate, 1)
    assert "corrected and validated" in summary
    assert "Impact level: UNKNOWN" in summary
    instance.summarize("Request", correction_impact(), 1)
    assert instance.correction_candidate is None and instance.corrected_issues == []
    assert not instance.correction_accepted


@pytest.mark.parametrize("text", ['{"note":"a } then { brace","value":1}', '```json\n{"note":"a } brace"}\n```', 'Preface\n{"note":"{", "value":1} trailing'])
def test_json_decoder_handles_braces_in_strings_and_wrappers(text):
    assert isinstance(parse_agent_json(text), dict)


def test_structured_text_blocks_are_read_without_stringifying_images():
    assert normalize_content([{"type": "image", "image_url": "ignored"}, {"type": "text", "text": "a"}, {"type": "output_text", "text": {"value": "b"}}]) == "a\nb"
    with pytest.raises(AgentError):
        parse_agent_json("invalid {")
    assert normalize_content([{"type": [], "text": "invalid block"}]) == ""


class ProviderFailure(RuntimeError):
    status_code = 429


def test_rate_limit_backoff_is_bounded_and_sleep_is_injectable():
    sleeps = []
    calls = []

    def action():
        calls.append(1)
        if len(calls) < 3:
            raise ProviderFailure("Bearer private-value")
        return "success"

    assert RetryPolicy(retries=2, base_delay=2, max_delay=3, sleep=sleeps.append).run(action) == "success"
    assert sleeps == [2, 3]
    assert len(calls) == 3


def test_exhausted_rate_limit_has_safe_error():
    def action():
        raise ProviderFailure("Bearer private-value")

    with pytest.raises(RateLimitError) as caught:
        RetryPolicy(retries=1, sleep=lambda value: None).run(action)
    assert "private-value" not in str(caught.value)


def test_quota_failure_is_immediate_and_never_sleeps():
    calls = []

    def action():
        calls.append(1)
        raise ProviderFailure("insufficient_quota Bearer private-value")

    with pytest.raises(QuotaExceededError):
        RetryPolicy(retries=4, sleep=lambda value: pytest.fail("Quota errors must not sleep")).run(action)
    assert len(calls) == 1


def test_repeating_identical_retrieval_task_reuses_model_and_evidence(settings):
    instance, agents, _, _ = team(settings, query=[QUERY])
    first = instance.retrieve("Retrieve selected target")
    repeated = instance.retrieve("Retrieve selected target")
    assert first["packet_ids"] == repeated["packet_ids"] == ["Q1"]
    assert len(agents[1].calls) == len(instance.graph_client.calls) == len(instance.store.packets) == 1
    assert instance.usage_report["model_calls"] == 1
    assert instance.usage_report["task_cache_hits"] == 1
    repeated["raw_results"]["results"]["bindings"].clear()
    assert instance.retrieve("Retrieve selected target")["total_row_count"] == 1


def test_prepared_retrieval_uses_no_model_and_reuses_exact_cited_rows(settings):
    instance, agents, _, _ = team(settings)
    first = instance.retrieve_prepared("Explicit target identity", QUERY)
    repeated = instance.retrieve_prepared("Same path needed by review", QUERY)
    assert first["packet_ids"] == repeated["packet_ids"] == ["Q1"]
    assert instance.store.validates_asset_reference("Q1:R1", "urn:asset:changed")
    assert len(instance.graph_client.calls) == len(instance.store.packets) == 1
    assert all(not agent.calls for agent in agents)
    assert instance.usage_report["model_calls"] == 0
    assert instance.usage_report["query_cache_hits"] == 1


@pytest.mark.parametrize("bad", ["DELETE WHERE { ?s ?p ?o }", QUERY + " LIMIT 1", "bad SPARQL"])
def test_prepared_paths_still_validate_before_touching_graph(settings, bad):
    instance, agents, _, _ = team(settings)
    with pytest.raises(QueryGenerationError, match="prepared graph retrieval"):
        instance.retrieve_prepared("Unsafe path", bad)
    assert instance.graph_client.calls == []
    assert instance.store.packets == []
    assert all(not agent.calls for agent in agents)


def test_prepared_query_failure_or_capacity_overflow_cannot_be_cached(settings):
    graph = Graph([GraphQueryError("synthetic-model-secret"), RAW])
    instance, _, _, _ = team(settings, graph=graph)
    with pytest.raises(QueryGenerationError) as caught:
        instance.retrieve_prepared("Read source", QUERY)
    assert "synthetic-model-secret" not in str(caught.value)
    assert instance.retrieve_prepared("Read source", QUERY)["packet_id"] == "Q1"
    assert len(graph.calls) == 2
    assert len(instance.store.packets) == 1


def test_prepared_and_generated_identical_queries_share_evidence_without_new_ids(settings):
    instance, _, _, _ = team(settings, query=[QUERY])
    prepared = instance.retrieve_prepared("Prepared fact", QUERY)
    generated = instance.retrieve("Additional request for identical fact")
    assert prepared["packet_ids"] == generated["packet_ids"]
    assert len(instance.graph_client.calls) == len(instance.store.packets) == 1


def test_dependency_tool_reuses_prior_exact_query_and_compact_packet_context(settings):
    instance, _, _, _ = team(settings)
    first = instance.inspect_dependencies("urn:asset:changed")
    repeated = instance.inspect_dependencies("urn:asset:changed")
    assert "RECORDED EVIDENCE Q1" in first and "Q1:R1" in repeated
    assert len(instance.graph_client.calls) == len(instance.store.packets) == 1
    assert instance.usage_report["query_cache_hits"] == 1
    assert instance.usage_report["model_calls"] == 0


def test_query_reuse_does_not_cross_request_teams(settings):
    first, _, _, _ = team(settings)
    second, _, _, _ = team(settings)
    first.retrieve_prepared("Read", QUERY)
    second.retrieve_prepared("Read", QUERY)
    assert len(first.graph_client.calls) == len(second.graph_client.calls) == 1
    assert first.usage_report["query_cache_hits"] == second.usage_report["query_cache_hits"] == 0


def test_agent_fallback_budget_stops_before_another_injected_agent_invocation(settings):
    instance, agents, _, _ = team(replace(settings, max_model_calls=1), orchestrator=['{"retrieval_tasks":["Read graph"]}'], query=[QUERY])
    instance.plan("Request")
    with pytest.raises(AgentBudgetExceededError, match="budget is exhausted"):
        instance.retrieve("Read graph")
    assert not agents[1].calls
    assert instance.usage_report["model_calls"] == 1
    assert instance.usage_report["budget_exhausted"]


def test_budget_error_is_not_retried_or_disguised_as_provider_failure():
    calls = []
    def action():
        calls.append(1)
        raise AgentBudgetExceededError("Call budget exhausted")
    with pytest.raises(AgentBudgetExceededError):
        RetryPolicy(retries=3, sleep=lambda _: pytest.fail("Budget exhaustion must not sleep")).run(action)
    assert len(calls) == 1


def test_actual_langchain_tool_followup_cannot_bypass_model_call_budget(settings):
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    class ToolModel(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self
    model = ToolModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "inspect_dependencies", "args": {"resource_uri": "urn:asset:changed"}, "id": "inspect-1", "type": "tool_call"}],
                  usage_metadata={"input_tokens": 20, "output_tokens": 10, "total_tokens": 30}),
        AIMessage(content='{"impact_level":"UNKNOWN"}'),
    ])
    instance = AgentTeam(
        replace(settings, max_model_calls=1), SimpleNamespace(create_model=lambda *_: model), Graph(),
        "openai", "gpt-6-sol", EvidenceStore(),
    )
    with pytest.raises(AgentBudgetExceededError, match="budget is exhausted"):
        instance.analyze("Inspect the selected target")
    assert model.i == 1
    assert len(instance.store.packets) == 1  # The actual tool ran, then next inference was refused.
    report = instance.usage_report
    assert report["model_calls"] == 1
    assert report["totals"]["total_tokens"] == 30
    assert report["calls"][0]["source"] == "model_callback"


def test_injected_agent_input_limit_checks_initial_text_before_invoking(settings):
    instance, agents, _, _ = team(replace(settings, max_input_characters=5), query=[QUERY])
    with pytest.raises(AgentBudgetExceededError, match="input-character limit"):
        instance.retrieve("large graph request")
    assert not agents[1].calls
    assert instance.usage_report["model_calls"] == 0
    assert instance.usage_report["input_character_limit_reached"]


def test_query_agent_schema_tool_is_local_context_without_kg_execution(settings):
    instance, agents, created, _ = team(settings)
    lookup = created[1]["tools"][0]
    context = lookup("aas_references")
    assert "aas:keyType" in context and "aas:index" in context
    assert "inspect_dependencies" not in [tool.__name__ for tool in created[1]["tools"]]
    assert instance.graph_client.calls == []
    assert instance.store.packets == []
    assert instance.usage_report["model_calls"] == 0
    assert all(not agent.calls for agent in agents)


def test_actual_local_schema_tool_followup_is_covered_by_same_call_budget(settings):
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    class ToolModel(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self
    model = ToolModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "lookup_schema", "args": {"topic": "aas_references"}, "id": "schema-1", "type": "tool_call"}]),
        AIMessage(content=QUERY),
    ])
    graph = Graph()
    instance = AgentTeam(
        replace(settings, max_model_calls=1), SimpleNamespace(create_model=lambda *_: model), graph,
        "openai", "gpt-6-sol", EvidenceStore(),
    )
    with pytest.raises(AgentBudgetExceededError, match="budget is exhausted"):
        instance.retrieve("Resolve an AAS reference")
    assert model.i == 1
    assert graph.calls == []
    assert instance.store.packets == []
    assert instance.usage_report["model_calls"] == 1
