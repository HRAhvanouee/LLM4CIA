from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from llm4cia.config import Settings
from llm4cia.service import CIAService


def complete(**extra):
    return {"impact_level": "LOW", "needs_more_evidence": False, "missing_information": [],
            "affected_assets": [], "direct_impact": "No confirmed direct effect.",
            "indirect_impact": "No confirmed indirect effect.", "evidence_summary": "Source graph checked.",
            "recommendation": "Review before applying changes.", **extra}


def incomplete(task="Retrieve target dependencies"):
    return complete(needs_more_evidence=True, missing_information=[{
        "information_needed": "Dependency evidence", "why_needed": "Explicit path required",
        "retrieval_task_for_sparql_agent": task,
    }])


class Repository:
    def __init__(self, records=()):
        self.records = list(records)
        self.selected = None
        self.list_uri = None

    def list_records(self, list_uri=None):
        self.list_uri = list_uri
        return deepcopy(self.records)

    def select(self, numbers, list_uri=None):
        self.selected, self.list_uri = numbers, list_uri
        return [deepcopy(record) for record in self.records if record["number"] in numbers]


class Team:
    def __init__(self, store, outputs, plan=None, **kwargs):
        self.store = store
        self.outputs = deepcopy(outputs)
        self.tasks = []
        self.seen = []
        self.contexts = []
        self.plan_value = ["Retrieve minimum sufficient engineering evidence"] if plan is None else plan
        self.consistency_checked = True
        self.consistency_issues = []

    def plan(self, request, change_context=""):
        self.contexts.append(change_context)
        return self.plan_value

    def retrieve(self, task):
        self.tasks.append(task)
        return self.store.add("SELECT ?asset WHERE { ?asset ?p ?o }", {
            "head": {"vars": ["asset"]},
            "results": {"bindings": [{"asset": {"type": "uri", "value": "urn:asset:target"}}]},
        }, source_task=task)

    def analyze(self, request, change_context=""):
        self.seen.append(len(self.store.packets))
        self.contexts.append(change_context)
        return deepcopy(self.outputs[min(len(self.seen) - 1, len(self.outputs) - 1)])

    def summarize(self, request, impact, rounds):
        return "Deterministic test summary"


def make_service(tmp_path, outputs, records=(), plan=None, **settings_overrides):
    settings = replace(Settings.from_env(root=tmp_path, environ={}), **settings_overrides)
    repo = Repository(records)
    teams = []
    def factory(**kwargs):
        team = Team(outputs=outputs, plan=plan, **kwargs)
        teams.append(team)
        return team
    registry = SimpleNamespace(resolve=lambda provider, model: (SimpleNamespace(name=provider or "kiconnect"), model or "mock-model"))
    service = CIAService(settings, registry, object(), team_factory=factory, change_repository=repo)
    return service, repo, teams


def test_complete_first_pass_preserves_legacy_response_and_explicit_provider(tmp_path):
    service, _, teams = make_service(tmp_path, [complete()])
    result = service.analyze("Assess the engineering impact", model="model-x", provider="openai")
    assert result["complete"]
    assert result["provider"] == "openai"
    assert result["model"] == "model-x"
    assert result["iterations"] == 1
    assert result["evidence_packet_count"] == teams[0].seen[-1]
    assert {"query", "results", "impact", "impact_json", "summary", "agents"} <= result.keys()


def test_last_iteration_never_retrieves_unanalyzed_evidence(tmp_path):
    service, _, teams = make_service(tmp_path, [incomplete()], max_cia_iterations=1)
    result = service.analyze("Analyze")
    assert len(teams[0].tasks) == 1
    assert teams[0].seen == [result["evidence_packet_count"]]
    assert result["analysis_status"] == "incomplete"
    assert "iteration limit" in result["early_stop_reasons"][0]


def test_followup_evidence_is_included_in_next_analysis(tmp_path):
    service, _, teams = make_service(tmp_path, [incomplete(), complete()])
    result = service.analyze("Analyze")
    assert result["complete"] and result["iterations"] == 2
    assert teams[0].seen == [1, 2]


def test_new_missing_tasks_with_same_count_are_not_treated_as_stagnation(tmp_path):
    service, _, _ = make_service(tmp_path, [incomplete("a"), incomplete("b"), incomplete("c"), complete()],
                                 max_cia_iterations=4, max_stagnation_rounds=1)
    result = service.analyze("Analyze")
    assert result["complete"] and result["iterations"] == 4


def test_repeated_task_is_bounded(tmp_path):
    service, _, teams = make_service(tmp_path, [incomplete()], max_cia_iterations=10, max_repeat_missing_task=1, max_stagnation_rounds=9)
    result = service.analyze("Analyze")
    assert len(teams[0].tasks) == 2
    assert "repetition limit" in result["early_stop_reasons"][0]


def test_unchanged_requirements_have_a_stagnation_stop(tmp_path):
    service, _, _ = make_service(tmp_path, [incomplete()], max_cia_iterations=8, max_stagnation_rounds=1)
    result = service.analyze("Analyze")
    assert "persisted" in result["early_stop_reasons"][0]


def test_each_request_owns_its_store_and_team(tmp_path):
    service, _, teams = make_service(tmp_path, [complete()])
    first, second = service.analyze("First run"), service.analyze("Second run")
    assert first["evidence_packet_count"] == second["evidence_packet_count"] == 1
    assert teams[0].store is not teams[1].store


def record(number):
    return {"uri": f"urn:record:{number}", "list_uri": "urn:list", "index": number - 1,
            "number": number, "type": "PATCH", "target_uris": [f"urn:asset:{number}"], "warnings": [],
            "facts": [{"subject": f"urn:asset:{number}", "predicate": "urn:property", "object": {"type": "literal", "value": "1"}}]}


def test_generic_selection_uses_metadata_and_excludes_unrequested_change_context(tmp_path):
    records = [record(index) for index in range(1, 8)]
    result_json = complete(analyzed_change_uris=["urn:record:2", "urn:record:6"], change_analyses=[
        {"change_uri": f"urn:record:{n}", "impact_summary": "Checked against graph"} for n in (2, 6)
    ])
    service, repo, teams = make_service(tmp_path, [result_json], records=records)
    result = service.analyze("Analyze changes 2 and 6")
    assert repo.selected == [2, 6]
    assert [r["number"] for r in result["selected_changes"]] == [2, 6]
    assert result["complete"]
    assert all("urn:record:1" not in context and "urn:record:7" not in context for context in teams[0].contexts)


@pytest.mark.parametrize("reported, explained", [
    (["urn:record:1"], [1]),
    (["urn:record:1", "urn:record:2", "urn:record:3"], [1, 2, 3]),
    (["urn:record:1", "urn:record:3"], [1]),
    (None, None),
])
def test_missing_or_extra_change_coverage_cannot_be_complete(tmp_path, reported, explained):
    output = complete(analyzed_change_uris=reported, change_analyses=[
        {"change_uri": f"urn:record:{number}", "impact_summary": "Checked"} for number in (explained or [])
    ] if explained is not None else None)
    service, _, _ = make_service(tmp_path, [output], records=[record(1), record(2), record(3)], max_cia_iterations=1)
    result = service.analyze("changes 1 and 3")
    assert not result["complete"]
    assert all(item["change_uri"] != "urn:record:2" for item in result["impact_json"]["change_analyses"])


def test_list_uri_disambiguation_is_forwarded(tmp_path):
    service, repo, _ = make_service(tmp_path, [complete()])
    service.analyze("Analyze", change_list_uri="urn:list:x")
    assert repo.list_uri == "urn:list:x"


def test_record_warnings_keep_analysis_incomplete(tmp_path):
    source = record(1)
    source["warnings"] = ["Missing operation"]
    output = complete(analyzed_change_uris=[source["uri"]], change_analyses=[{"change_uri": source["uri"], "impact_summary": "Checked"}])
    service, _, _ = make_service(tmp_path, [output], records=[source], max_cia_iterations=1)
    assert not service.analyze("change 1")["complete"]


@pytest.mark.parametrize("user_text", ["", "   ", None, 123])
def test_empty_and_invalid_requests_rejected_before_calls(tmp_path, user_text):
    service, _, teams = make_service(tmp_path, [complete()])
    with pytest.raises(ValueError):
        service.analyze(user_text)
    assert not teams


def test_invalid_plan_is_actionable(tmp_path):
    service, _, _ = make_service(tmp_path, [complete()], plan=[])
    with pytest.raises(RuntimeError, match="actionable"):
        service.analyze("Analyze")


def test_consistency_failure_preserves_analysis_and_marks_incomplete(tmp_path):
    service, _, teams = make_service(tmp_path, [complete()])
    factory = service.team_factory
    def inconsistent(**kwargs):
        team = factory(**kwargs)
        team.consistency_checked = False
        team.consistency_issues = ["Unsupported final claim"]
        return team
    service.team_factory = inconsistent
    result = service.analyze("Analyze")
    assert not result["complete"]
    assert result["impact_json"] and "consistency check" in result["early_stop_reasons"][0]


def test_informational_request_does_not_ingest_unrequested_change_facts(tmp_path):
    service, _, teams = make_service(tmp_path, [complete()], records=[record(1), record(2)])
    factory = service.team_factory
    def informational(**kwargs):
        team = factory(**kwargs)
        team.resolve_scope = lambda *args, **kwargs: {"mode": "INFORMATIONAL", "change_uris": []}
        return team
    service.team_factory = informational
    result = service.analyze("Show the tank properties")
    assert result["complete"] and result["selected_changes"] == []
    assert len(teams[0].store.packets) == 1
    assert all(packet["source_task"] != "selected_change_context" for packet in teams[0].store.packets)


def test_nonexistent_change_scope_cannot_be_reported_complete(tmp_path):
    output = complete(analyzed_change_uris=["urn:made-up"], change_analyses=[{"change_uri": "urn:made-up", "impact_summary": "Invented"}])
    service, _, _ = make_service(tmp_path, [output], max_cia_iterations=1)
    result = service.analyze("Show properties")
    assert not result["complete"]
    assert result["impact_json"]["analyzed_change_uris"] == []


def test_unnumbered_semantic_selection_only_ingests_the_resolved_subset(tmp_path):
    output = complete(analyzed_change_uris=["urn:record:4"], change_analyses=[{"change_uri": "urn:record:4", "impact_summary": "Checked"}])
    service, _, teams = make_service(tmp_path, [output], records=[record(n) for n in range(1, 6)])
    factory = service.team_factory
    def select_four(**kwargs):
        team = factory(**kwargs)
        team.resolve_scope = lambda *args, **kwargs: {"mode": "CIA", "change_uris": ["urn:record:4"]}
        return team
    service.team_factory = select_four
    result = service.analyze("Analyze the requested replacement")
    assert result["complete"] and [r["number"] for r in result["selected_changes"]] == [4]
    context_packets = [p for p in teams[0].store.packets if p["source_task"] == "selected_change_context"]
    assert len(context_packets) == 1
    assert 'urn:record:1' not in str(context_packets)


def test_exhausted_query_repair_returns_explicit_incomplete_analysis(tmp_path):
    from llm4cia.agents import QueryGenerationError
    service, _, teams = make_service(tmp_path, [complete()], max_cia_iterations=10)
    factory = service.team_factory
    def failed_retrieval(**kwargs):
        team = factory(**kwargs)
        team.retrieve = lambda *args: (_ for _ in ()).throw(QueryGenerationError('Budget exhausted'))
        return team
    service.team_factory = failed_retrieval
    result = service.analyze('Analyze')
    assert not result['complete']
    assert result['impact_json']['needs_more_evidence']
    assert any('budget' in item['information_needed'] for item in result['impact_json']['missing_information'])
    assert result['iterations'] == 1
    assert len(teams[0].seen) == 1


@pytest.mark.parametrize('stage', ['plan','retrieve','analyze'])
def test_model_budget_retains_partial_evidence_and_never_claims_completeness(tmp_path,stage):
    from llm4cia.agents import AgentBudgetExceededError
    service,_,teams = make_service(tmp_path,[complete()],max_cia_iterations=5)
    factory = service.team_factory
    def limited(**kwargs):
        team = factory(**kwargs)
        setattr(team,stage,lambda *args,**kwargs: (_ for _ in ()).throw(AgentBudgetExceededError('Call or output limit')))
        team.summarize = lambda *args: pytest.fail('Do not spend another inference after budget exhaustion')
        return team
    service.team_factory = limited
    result = service.analyze('Analyze')
    assert not result['complete'] and not result['consistency_checked']
    assert result['impact_json']['needs_more_evidence']
    assert result['impact_json']['affected_assets'] == []
    assert any('budget' in stop for stop in result['early_stop_reasons'])
    assert len(teams) == 1


def test_standard_paths_skip_paid_planning_and_query_generation(tmp_path):
    selected = record(1)
    selected['target_uris'] = ['urn:asset:target']
    output = complete(analyzed_change_uris=[selected['uri']],change_analyses=[{'change_uri':selected['uri'],'impact_summary':'Source facts checked.'}])
    service,_,teams = make_service(tmp_path,[output],records=[selected])
    factory = service.team_factory
    prepared = []
    def structured(**kwargs):
        team = factory(**kwargs)
        team.plan = lambda *args,**kwargs: pytest.fail('No paid plan for recognized paths')
        original = team.retrieve
        def execute(task,query):
            prepared.append(query)
            return original(task)
        team.retrieve_prepared = execute
        return team
    service.team_factory = structured
    result = service.analyze('Analyze change 1')
    assert result['complete'] and result['planning_strategy'] == 'standard'
    assert len(prepared) == 5 and len(teams[0].tasks) == 5


def test_failed_standard_path_keeps_generated_repair_fallback(tmp_path):
    from llm4cia.agents import QueryGenerationError
    selected = record(1)
    selected['target_uris'] = ['urn:asset:target']
    output = complete(analyzed_change_uris=[selected['uri']],change_analyses=[{'change_uri':selected['uri'],'impact_summary':'Checked.'}])
    service,_,teams = make_service(tmp_path,[output],records=[selected])
    factory = service.team_factory
    def with_failure(**kwargs):
        team = factory(**kwargs)
        team.retrieve_prepared = lambda *args: (_ for _ in ()).throw(QueryGenerationError('Narrow required'))
        return team
    service.team_factory = with_failure
    result = service.analyze('change 1')
    assert result['complete'] and len(teams[0].tasks) == 5


def test_complete_cache_hit_has_zero_new_model_usage_and_preserves_answer(tmp_path):
    from llm4cia.providers import ModelProviderRegistry
    from llm4cia.graph import RDFLibGraphClient
    from rdflib import Graph, URIRef, Literal
    service,_,teams = make_service(tmp_path,[complete()])
    service.registry = ModelProviderRegistry(service.settings)
    service.graph_client = RDFLibGraphClient(Graph().parse(data='<urn:s> <urn:p> "old" .',format='turtle'))
    first = service.analyze('Analyze')
    again = service.analyze('Analyze')
    assert again['cache']['hit'] and again['usage']['model_calls'] == 0
    assert again['impact_json'] == first['impact_json'] and len(teams) == 1
    again['impact_json']['affected_assets'].append({'changed':True})
    assert service.analyze('Analyze')['impact_json']['affected_assets'] == []
    service.graph_client.graph.set((URIRef('urn:s'),URIRef('urn:p'),Literal('changed')))
    assert not service.analyze('Analyze')['cache']['hit'] and len(teams) == 2


@pytest.mark.parametrize('candidate_kind', ['valid','bad-citation','wrong-scope','unresolved-source'])
def test_final_review_repairs_interpretation_only_with_valid_existing_evidence(tmp_path,candidate_kind):
    service,_,teams = make_service(tmp_path,[complete(impact_level='HIGH')])
    factory = service.team_factory
    def reviewing(**kwargs):
        team = factory(**kwargs)
        def review(request,impact,rounds):
            team.consistency_issues = ['Severity unsupported by graph relationships alone.']
            team.correction_candidate = complete(impact_level='UNKNOWN')
            if candidate_kind == 'bad-citation':
                team.correction_candidate['affected_assets'] = [{'asset_uri':'urn:asset:target','asset_name':'Target','impact_kind':'DIRECT','evidence_status':'CONFIRMED','evidence_refs':['Q999:R1']}]
            elif candidate_kind == 'wrong-scope':
                team.correction_candidate['analyzed_change_uris'] = ['urn:unselected']
                team.correction_candidate['change_analyses'] = [{'change_uri':'urn:unselected','impact_summary':'Unrequested.'}]
            elif candidate_kind == 'unresolved-source':
                team.store.mark_incomplete('Essential retrieval was not fulfilled.','Retrieve missing required facts.')
            return 'Original review flagged issues.'
        team.summarize = review
        return team
    service.team_factory = reviewing
    result = service.analyze('Analyze')
    assert len(teams) == 1 and len(teams[0].seen) == 1
    if candidate_kind == 'valid':
        assert result['complete'] and result['final_review_corrected']
        assert result['impact_json']['impact_level'] == 'UNKNOWN'
        assert result['review_corrections'] == ['Severity unsupported by graph relationships alone.']
    else:
        assert not result['complete'] and not result['final_review_corrected']
        assert result['impact_json']['needs_more_evidence']


def test_validator_only_citation_gap_goes_to_existing_review_without_new_retrieval(tmp_path):
    invalid = complete(affected_assets=[{'asset_uri':'urn:asset:target','asset_name':'Target','impact_kind':'DIRECT','evidence_status':'CONFIRMED','evidence_refs':['Q1:R1','Q99:R1']}])
    service,_,teams = make_service(tmp_path,[invalid],max_cia_iterations=3)
    factory = service.team_factory
    def reviewing(**kwargs):
        team = factory(**kwargs)
        def review(*args):
            team.consistency_issues = ['Invalid extra asset citation.']
            corrected = deepcopy(invalid)
            corrected['affected_assets'][0]['evidence_refs'] = ['Q1:R1']
            team.correction_candidate = corrected
            return 'Citation assignment reviewed.'
        team.summarize = review
        return team
    service.team_factory = reviewing
    result = service.analyze('Analyze')
    assert len(teams[0].tasks) == 1 and len(teams[0].seen) == 1
    assert result['complete'] and result['final_review_corrected']
    assert result['impact_json']['affected_assets'][0]['evidence_refs'] == ['Q1:R1']


def test_model_context_distinguishes_operation_requirements_from_optional_warnings():
    source = record(1)
    source.update(type='DELETE',state_requirements={'current_state':False,'changed_state':False},warnings=['Optional prior properties unresolved.'],blocking_warnings=[])
    context = CIAService._record_context([source])
    assert 'state_requirements' in context and 'blocking_warnings' in context
    assert '"current_state": false' in context and '"blocking_warnings": []' in context
