from pathlib import Path

import pytest
from rdflib import Graph

from llm4cia.changes import AASChangeRepository
from llm4cia.graph import RDFLibGraphClient
from llm4cia.query import QueryProcessor
from llm4cia.retrieval import standard_plan


def test_standard_queries_preserve_typed_paths_units_and_exact_scope():
    graph = RDFLibGraphClient(Graph().parse(data='''
    @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
    <urn:target> a aml:InternalElement ; aml:hasName "Target" ; aml:hasInterface <urn:i1> ; aml:hasAttribute <urn:attr> .
    <urn:neighbor> a aml:InternalElement ; aml:hasName "Neighbor" ; aml:hasInterface <urn:i2>, <urn:i3> .
    <urn:second> a aml:InternalElement ; aml:hasInterface <urn:i4> .
    <urn:unrelated> a aml:InternalElement ; aml:hasName "Target" ; aml:hasInterface <urn:iu> .
    <urn:parent> a aml:InternalElement ; aml:hasPart <urn:target> .
    <urn:template> a aml:SystemUnitClass ; aml:hasInterface <urn:i2> .
    <urn:i1> a aml:ExternalInterface . <urn:i2> a aml:ExternalInterface .
    <urn:i3> a aml:ExternalInterface . <urn:i4> a aml:ExternalInterface .
    <urn:link1> a aml:InternalLink ; aml:hasRefPartnerSideA <urn:i1> ; aml:hasRefPartnerSideB <urn:i2> .
    <urn:link2> a aml:InternalLink ; aml:hasRefPartnerSideA <urn:i4> ; aml:hasRefPartnerSideB <urn:i3> .
    <urn:attr> a aml:Attribute ; aml:hasName "State" ; aml:hasAttributeValue "20" ; aml:hasDataType "xs:float" ; aml:hasUnitName "%" .
    ''', format='turtle'))
    tasks = standard_plan([{'target_uris':['urn:target']}])
    results = []
    for task in tasks:
        QueryProcessor().validate_scope(task.query, require_local_anchors=True)
        results.append(graph.execute(task.query)['results']['bindings'])
    assert any(row.get('related',{}).get('value') == 'urn:parent' and row['direction']['value'] == 'INCOMING' for row in results[0])
    attr = next(row for row in results[1] if row['attribute']['value'] == 'urn:attr')
    assert attr['value']['value'] == '20' and attr['declaredType']['value'] == 'xs:float' and attr['unit']['value'] == '%'
    assert attr['rdfDatatype']['value'].endswith('#string')
    assert {(row['parent']['value'],row['child']['value']) for row in results[2]} == {('urn:parent','urn:target')}
    assert {row['neighbor']['value'] for row in results[3]} == {'urn:neighbor'}
    assert {row['secondNeighbor']['value'] for row in results[3]} == {'urn:second'}
    assert {row['target']['value'] for rows in results for row in rows} == {'urn:target'}
    assert all('urn:unrelated' not in str(row) and 'urn:template' not in str(row) for row in results[3])
    assert len(results[4]) == 1 and results[4][0]['interfaceCount']['value'] == '1'
    assert results[4][0]['internalLinkCount']['value'] == '1'


@pytest.mark.parametrize('records', [[],[{}],[{'target_uris':[]}],[{'target_uris':['urn:a','urn:b']}],[{'target_uris':['bad URI']}],[{'target_uris':['urn:a> ?s ?p ?o']} ]])
def test_unresolved_or_unsafe_scopes_retain_agent_fallback(records):
    assert standard_plan(records) is None


@pytest.mark.integration
def test_real_turtle_templates_preserve_known_neighbors_and_state_metadata():
    rdf = Path(__file__).resolve().parents[1] / 'rdf'
    graph = RDFLibGraphClient.from_files(rdf / name for name in ('AML.ttl', 'EC.ttl', 'KG_links.ttl'))
    records = AASChangeRepository(graph).select([1,3])
    tasks = standard_plan(records)
    results = [graph.execute_bounded(task.query, timeout=15)['results']['bindings'] for task in tasks]
    targets = {record['target_uris'][0] for record in records}
    assert {row['target']['value'] for row in results[0]} == targets
    state = [row for row in results[1] if row.get('attributeName',{}).get('value') == 'State']
    assert any(row.get('value',{}).get('value') == '20' and row.get('unit',{}).get('value') == '%' for row in state)
    assert {row['neighbor']['value'].rsplit('#',1)[-1] for row in results[3]} == {
      '95bfd3bc-125f-4dbd-9a3e-b1316ac9335e','b80dee94-c671-42db-9aa0-429167c1ee48','b593944b-a888-4572-a192-09c4b66591ac'
    }
    assert len(results[3]) == 14
    coverage = {row['target']['value']:row for row in results[4]}
    assert set(coverage) == targets
    no_links = records[1]['target_uris'][0]
    assert coverage[no_links]['interfaceCount']['value'] == '2'
    assert coverage[no_links]['internalLinkCount']['value'] == '0'


def test_shared_parent_does_not_create_a_fabricated_sibling_edge():
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      <urn:parent> a aml:InternalElement ; aml:hasPart <urn:first>, <urn:second> .
      <urn:first> a aml:InternalElement . <urn:second> a aml:InternalElement .
    ''',format='turtle'))
    task = standard_plan([{'target_uris':['urn:first']},{'target_uris':['urn:second']}])[2]
    rows = graph.execute(task.query)['results']['bindings']
    assert {(r['subject']['value'],r['predicate']['value'],r['object']['value']) for r in rows} == {
        ('urn:parent','https://w3id.org/hsu-aut/AutomationML#hasPart','urn:first'),
        ('urn:parent','https://w3id.org/hsu-aut/AutomationML#hasPart','urn:second'),
    }
    assert all(r['subject'] == r['parent'] and r['object'] == r['child'] for r in rows)
