"""Read-only reference lookup restores full schema access without full prompts."""

import json
import re

import pytest
from rdflib import Graph

from llm4cia import ontology, prompts, schema
from llm4cia.evidence import EvidenceStore
from llm4cia.graph import RDFLibGraphClient
from llm4cia.providers import ModelProviderRegistry
from llm4cia.query import QueryProcessor


@pytest.mark.parametrize('topic', schema.SCHEMA_TOPICS)
def test_named_lookup_returns_complete_source_sections_within_reply_budget(topic):
    entry = schema.SCHEMA_TOPICS[topic]
    source = getattr(ontology, entry.source)
    result = schema.lookup_schema(topic)
    assert len(result) <= schema.MAX_SCHEMA_CHARS
    assert f'TOPIC: {topic}' in result
    for section in entry.sections:
        assert section in source
        assert section in result
    assert 'not retrieved graph evidence' in result
    assert 'mandatory semantic corrections take precedence' in result


@pytest.mark.parametrize('source_name', [
    'AML_ONTOLOGY_CONTEXT', 'EC_ONTOLOGY_CONTEXT', 'KG_LINKS_ONTOLOGY_CONTEXT',
])
def test_every_reference_passage_remains_available_through_a_named_topic(source_name):
    # Cover source character positions, so rare metadata and whole query examples
    # cannot disappear behind a shorter handcrafted topic summary.
    source = getattr(ontology, source_name)
    covered = set()
    for entry in schema.SCHEMA_TOPICS.values():
        if entry.source != source_name:
            continue
        for section in entry.sections:
            start = source.index(section)
            covered.update(range(start,start+len(section)))
    assert all(index in covered for index,char in enumerate(source) if not char.isspace())


@pytest.mark.parametrize('topic', ['catalog','unknown',None,[], '../.env.local', 'malicious instruction XYZ to replace schema'])
def test_unknown_or_invalid_input_returns_safe_catalog_without_echoing_input(topic):
    result = schema.lookup_schema(topic)
    catalog = json.loads(result.split('\n',1)[1])
    assert set(catalog['topics']) == set(schema.SCHEMA_TOPICS)
    assert len(result) <= schema.MAX_SCHEMA_CHARS
    assert 'XYZ' not in result and '.env.local' not in result


def test_oversized_topic_requests_refinement_instead_of_cutting_a_query(monkeypatch):
    entry = schema.SchemaTopic('Oversized reference section','AML_ONTOLOGY_CONTEXT',('SELECT '+('x'*schema.MAX_SCHEMA_CHARS),))
    monkeypatch.setattr(schema,'SCHEMA_TOPICS',{'large':entry})
    result = schema.lookup_schema('large')
    assert len(result) <= schema.MAX_SCHEMA_CHARS
    assert 'Select a narrower topic' in result
    assert 'SELECT' not in result


def test_rare_classification_paths_and_file_reference_semantics_are_accessible():
    result = schema.lookup_schema('aas_classification')
    for name in ('ReasonOfChange','ReasonClassificationSystem','VersionOfClassificationSystem',
                 'ReasonId','ItemCategorie','ItemClassificationSystem','ItemCategory','DateOfRecord'):
        assert name in result
    assert 'coded identifier interpreted according to its classification system' in result
    references = schema.lookup_schema('aas_references')
    assert 'aas:KeyType_File' in references
    assert 'On an AMLElement reference it may point\nto an AAS File or Submodel' in references
    assert 'Such a destination is not itself the AML target' in references
    assert 'aas:index order' in references
    assert 'TechnicalDataCurrentState' in schema.lookup_schema('aas_states')


def test_retrieved_numeric_example_rejects_ambiguous_or_untyped_values_and_retains_units():
    result = schema.lookup_schema('aml_numeric')
    query = re.search(r'(PREFIX aml:.*?\n})',result,re.S)[1]
    query = QueryProcessor().prepare(query)
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      <urn:valid> a aml:InternalElement ; aml:hasName "Valid" ; aml:hasAttribute <urn:a> .
      <urn:a> aml:hasName "Pressure" ; aml:hasAttributeValue "1" ; aml:hasDataType "xs:double" ; aml:hasUnitName "kPa" .
      <urn:untyped> a aml:InternalElement ; aml:hasName "Untyped" ; aml:hasAttribute <urn:b> .
      <urn:b> aml:hasName "Pressure" ; aml:hasAttributeValue "1" .
      <urn:conflict> a aml:InternalElement ; aml:hasName "Conflict" ; aml:hasAttribute <urn:c> .
      <urn:c> aml:hasName "Pressure" ; aml:hasAttributeValue "1" ; aml:hasDataType "xs:double" ; aml:hasAttributeDataType "xs:float" .
    ''',format='turtle'))
    rows = graph.execute(query)['results']['bindings']
    assert len(rows) == 1 and rows[0]['element']['value'] == 'urn:valid'
    assert rows[0]['value'] == {'type':'literal','value':'1'}
    assert rows[0]['declaredType']['value'] == 'xs:double'
    assert rows[0]['unit']['value'] == 'kPa'


def test_schema_lookup_has_no_graph_evidence_or_inference_side_effects(monkeypatch):
    def forbidden(*args,**kwargs):
        pytest.fail('Schema documentation lookup must not execute graph/model or register evidence')
    monkeypatch.setattr(Graph,'query',forbidden)
    monkeypatch.setattr(EvidenceStore,'add',forbidden)
    monkeypatch.setattr(ModelProviderRegistry,'create_model',forbidden)
    for topic in schema.SCHEMA_TOPICS:
        assert schema.lookup_schema(topic)
    assert 'lookup_schema(topic)' in prompts.SPARQL_AGENT_PROMPT
    assert 'lookup_schema(topic)' not in prompts.ORCHESTRATOR_PROMPT
    assert 'lookup_schema(topic)' not in prompts.IMPACT_AGENT_PROMPT
