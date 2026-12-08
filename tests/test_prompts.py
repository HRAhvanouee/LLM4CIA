"""Cost-bounded role contracts and the exact query examples sent to A_Q."""

from pathlib import Path

import pytest
from rdflib import Graph, Namespace, RDF

from llm4cia import ontology, prompts
from llm4cia.graph import RDFLibGraphClient
from llm4cia.query import QueryProcessor


@pytest.mark.parametrize('prompt', [
    prompts.ORCHESTRATOR_PROMPT, prompts.SPARQL_AGENT_PROMPT,
    prompts.IMPACT_AGENT_PROMPT,
])
def test_prompt_budget_keeps_full_reference_context_out_of_each_model_call(prompt):
    # This is a cost regression guard, not a billed-token estimate.
    assert len(prompt) < 9000
    assert ontology.AML_ONTOLOGY_CONTEXT not in prompt
    assert ontology.EC_ONTOLOGY_CONTEXT not in prompt
    assert ontology.KG_LINKS_ONTOLOGY_CONTEXT not in prompt
    assert prompts.SCOPE_RULES in prompt
    assert prompts.ONTOLOGY_CONTEXT in prompt


@pytest.mark.parametrize('prompt', [prompts.ORCHESTRATOR_PROMPT, prompts.IMPACT_AGENT_PROMPT])
def test_readable_typed_bindings_and_uncertainty_contract_survive_prompt_reduction(prompt):
    assert prompts.EVIDENCE_RULES in prompt
    assert 'readable named bindings and explicit typed values' in prompt
    assert 'only in URI/datatype fields, never in literal values' in prompt
    assert 'full absolute URI after expansion' in prompt
    assert 'not part of that URI value' in prompt
    assert 'interfaceA and ownerA are different' in prompt
    assert 'actual values, not references to another value' in prompt
    assert 'packet metadata alone\nare not graph facts' in prompt
    assert 'terms[N]' not in prompt
    assert 'Expand dictionary IDs' not in prompt
    assert 'Qn:Rn row references' in prompt
    assert 'NOT_ESTABLISHED' in prompt
    assert 'Essential missing facts' in prompt or 'essential omissions' in prompt


@pytest.mark.parametrize('prompt', [prompts.ORCHESTRATOR_PROMPT, prompts.IMPACT_AGENT_PROMPT])
def test_analysis_and_existing_review_share_edge_and_severity_interpretation_contract(prompt):
    assert prompts.INTERPRETATION_RULES in prompt
    assert 'Without an established severity basis use UNKNOWN' in prompt
    assert 'direct mutation target is CONFIRMED' in prompt
    assert 'shared parent, not (A hasPart B)' in prompt
    assert 'same exact resource URI' in prompt
    assert 'ordering alone does not establish process flow' in prompt


def test_review_correction_preserves_scope_evidence_and_unresolved_gaps_in_same_call():
    prompt = prompts.ORCHESTRATOR_PROMPT
    assert '"corrected_impact":null' in prompt
    assert 'consistent describes the ORIGINAL validated impact' in prompt
    assert 'complete impact JSON object with all required fields' in prompt
    assert 'preserve exact selected-record coverage' in prompt
    assert 'discard essential missing\ninformation or hide truncation/budget/source gaps' in prompt
    assert 'corrected_impact\nmust be null' in prompt
    assert 'Do not request a separate correction call' in prompt


@pytest.mark.parametrize('left,right', [('urn:asset:left','urn:asset:right'), ('urn:other:1','urn:other:9')])
def test_shared_parent_regression_distinguishes_one_edge_from_a_real_two_edge_path(left,right):
    # This is the exact topology distinction in the compact interpretation
    # contract. The graph supports siblings and a two-edge structural path,
    # not a direct edge between the two assets or any physical propagation.
    graph = RDFLibGraphClient(Graph().parse(data=f'''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      <urn:parent> a aml:InternalElement ; aml:hasPart <{left}>, <{right}> .
      <{left}> a aml:InternalElement . <{right}> a aml:InternalElement .
    ''',format='turtle'))
    prefix = 'PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#> '
    assert graph.execute(prefix+f'ASK {{ <urn:parent> aml:hasPart <{left}>, <{right}> }}')['boolean']
    assert not graph.execute(prefix+f'ASK {{ <{left}> aml:hasPart <{right}> }}')['boolean']
    assert not graph.execute(prefix+f'ASK {{ <{right}> aml:hasPart <{left}> }}')['boolean']
    assert graph.execute(prefix+f'ASK {{ <{left}> ^aml:hasPart/aml:hasPart <{right}> }}')['boolean']


def test_query_role_receives_technical_schema_without_sending_examples_to_other_roles():
    assert prompts.QUERY_SCHEMA in prompts.SPARQL_AGENT_PROMPT
    assert prompts.CONNECTIVITY_QUERY not in prompts.ORCHESTRATOR_PROMPT
    assert prompts.CONNECTIVITY_QUERY not in prompts.IMPACT_AGENT_PROMPT
    for prefix in ('aml', 'aas', 'aax', 'ex', 'rdfs', 'xsd'):
        assert f'PREFIX {prefix}:' in prompts.SPARQL_AGENT_PROMPT
    assert 'RelationshipElement first/second are\nReferences, not target URIs' in prompts.SPARQL_AGENT_PROMPT


@pytest.mark.parametrize('query', [prompts.CONNECTIVITY_QUERY, prompts.ATTRIBUTES_QUERY])
def test_prompt_examples_pass_the_production_query_guards(query):
    processor = QueryProcessor()
    prepared = processor.prepare(query)
    processor.validate_scope(prepared, require_local_anchors=True)


def test_connectivity_prompt_example_follows_both_link_directions_and_typed_owners():
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      <urn:target> a aml:InternalElement ; aml:hasInterface <urn:i1>, <urn:i2> .
      <urn:i1> a aml:ExternalInterface . <urn:i2> a aml:ExternalInterface .
      <urn:left> a aml:InternalElement ; aml:hasInterface <urn:left-interface> ; aml:hasName "Left" .
      <urn:right> a aml:InternalElement ; aml:hasInterface <urn:right-interface> .
      <urn:left-interface> a aml:ExternalInterface . <urn:right-interface> a aml:ExternalInterface .
      <urn:l1> a aml:InternalLink ; aml:hasRefPartnerSideA <urn:i1> ; aml:hasRefPartnerSideB <urn:left-interface> .
      <urn:l2> a aml:InternalLink ; aml:hasRefPartnerSideA <urn:right-interface> ; aml:hasRefPartnerSideB <urn:i2> .
      <urn:template> a aml:SystemUnitClass ; aml:hasInterface <urn:left-interface> .
      <urn:self> a aml:InternalLink ; aml:hasRefPartnerSideA <urn:i1> ; aml:hasRefPartnerSideB <urn:i2> .
      <urn:unrelated> a aml:InternalElement ; aml:hasName "Left" .
    ''', format='turtle'))
    query = prompts.CONNECTIVITY_QUERY.replace('urn:verified-target', 'urn:target')
    rows = graph.execute(query)['results']['bindings']
    assert {row['neighbor']['value'] for row in rows} == {'urn:left', 'urn:right'}
    assert {row['link']['value'] for row in rows} == {'urn:l1', 'urn:l2'}
    assert all(row['target']['value'] == 'urn:target' for row in rows)
    assert {row['name']['value'] for row in rows if 'name' in row} == {'Left'}
    # The executable answer carries interfaces + link + owner for path provenance.
    assert all(all(row[field]['type'] == 'uri' for field in (
        'target', 'targetInterface', 'link', 'neighborInterface', 'neighbor'
    )) for row in rows)


def test_attribute_prompt_example_retains_lexical_value_type_unit_and_nested_attribute():
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      <urn:target> a aml:InternalElement ; aml:hasAttribute <urn:outer> .
      <urn:outer> a aml:Attribute ; aml:hasName "Measurements" ; aml:hasPart <urn:pressure>, <urn:child-element> .
      <urn:pressure> a aml:Attribute ; aml:hasName "Pressure" ; aml:hasAttributeValue "1" ; aml:hasDataType "xs:double" ; aml:hasUnitName "kPa" .
      <urn:child-element> a aml:InternalElement ; aml:hasName "Not an attribute" .
    ''', format='turtle'))
    query = prompts.ATTRIBUTES_QUERY.replace('urn:verified-target', 'urn:target')
    rows = graph.execute(query)['results']['bindings']
    assert {row['attribute']['value'] for row in rows} == {'urn:outer', 'urn:pressure'}
    pressure = next(row for row in rows if row['attribute']['value'] == 'urn:pressure')
    assert pressure['value'] == {'type': 'literal', 'value': '1'}
    assert pressure['declaredType']['value'] == 'xs:double'
    assert pressure['unit']['value'] == 'kPa'


@pytest.mark.integration
def test_short_connectivity_example_agrees_with_raw_fixture_adjacency():
    rdf = Path(__file__).resolve().parents[1] / 'rdf'
    client = RDFLibGraphClient.from_files([rdf / name for name in ('AML.ttl', 'EC.ttl', 'KG_links.ttl')])
    aml = Namespace('https://w3id.org/hsu-aut/AutomationML#')
    graph = client.graph
    adjacency = {}
    for link in graph.subjects(RDF.type, aml.InternalLink):
        for left in graph.objects(link, aml.hasRefPartnerSideA):
            for right in graph.objects(link, aml.hasRefPartnerSideB):
                for owner_left in graph.subjects(aml.hasInterface, left):
                    for owner_right in graph.subjects(aml.hasInterface, right):
                        if all((owner,RDF.type,aml.InternalElement) in graph for owner in (owner_left,owner_right)):
                            adjacency.setdefault(owner_left,set()).add(owner_right)
                            adjacency.setdefault(owner_right,set()).add(owner_left)
    assert adjacency
    target = sorted(adjacency)[0]
    query = prompts.CONNECTIVITY_QUERY.replace('<urn:verified-target>',target.n3())
    rows = client.execute_bounded(query,timeout=10)['results']['bindings']
    assert {row['neighbor']['value'] for row in rows} == {str(n) for n in adjacency[target] if n != target}
def test_sufficient_bounded_unknown_answer_has_an_explicit_stop_contract():
    from llm4cia.prompts import IMPACT_AGENT_PROMPT
    assert 'STOP RULE' in IMPACT_AGENT_PROMPT
    assert 'needs_more_evidence false and missing_information []' in IMPACT_AGENT_PROMPT
    assert 'retrieved negative evidence' in IMPACT_AGENT_PROMPT
    assert 'not to turn every graph neighbor into a physically established effect' in IMPACT_AGENT_PROMPT
