import pytest
from pathlib import Path

from rdflib import Graph, Namespace, RDF

from llm4cia.query import QueryProcessor, QueryValidationError
from llm4cia.graph import RDFLibGraphClient


@pytest.fixture
def processor():
    return QueryProcessor()


@pytest.mark.parametrize("source", [
    'PREFIX custom: <urn:custom:> SELECT ?s WHERE { ?s custom:property ?v }',
    'BASE <https://example.org/base/> PREFIX custom: <custom/> SELECT ?s WHERE { ?s custom:p <relative> }',
    'PREFIX aml: <urn:custom-aml:> SELECT ?s WHERE { ?s aml:property ?v }',
])
def test_prepare_preserves_custom_prologue(processor, source):
    assert processor.prepare(source) == source


@pytest.mark.parametrize("source, expected", [
    ('QUERY:\nPREFIX custom: <urn:custom:>\nSELECT ?s WHERE { ?s custom:p ?o }\nPURPOSE:\nTest\nRESULTS:\nnone', 'PREFIX custom: <urn:custom:>\nSELECT ?s WHERE { ?s custom:p ?o }'),
    ('Here is the query:\n```sparql\nPREFIX custom: <urn:custom:>\nASK { ?s custom:p ?o }\n```\nNotes', 'PREFIX custom: <urn:custom:>\nASK { ?s custom:p ?o }'),
    ('SELECT ?s WHERE { ?s ?p "PURPOSE: keep this string" }', 'SELECT ?s WHERE { ?s ?p "PURPOSE: keep this string" }'),
])
def test_clean_agent_envelope(processor, source, expected):
    assert processor.prepare(source) == expected


def test_known_prefixes_restored_without_reading_strings(processor):
    query = processor.prepare('SELECT ?s WHERE { ?s aml:hasName "ex:unrelated" }')
    assert query.startswith('PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>')
    assert 'PREFIX ex:' not in query


@pytest.mark.parametrize("query", [
    '', 'not a query', 'SELECT WHERE {', 'SELECT * WHERE { ?s missing:p ?o }',
    'INSERT DATA { <urn:s> <urn:p> <urn:o> }',
    'DELETE WHERE { ?s ?p ?o }',
    'SELECT * WHERE { ?s ?p ?o }; DROP ALL',
    'CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }',
    'DESCRIBE <urn:s>',
    'SELECT * WHERE { SERVICE <https://example.org/> { ?s ?p ?o } }',
    'ASK { SERVICE SILENT <https://example.org/> { ?s ?p ?o } }',
    'SELECT * FROM <https://example.org/data.ttl> WHERE { ?s ?p ?o }',
    'SELECT * FROM NAMED <urn:named> WHERE { GRAPH ?g { ?s ?p ?o } }',
])
def test_rejects_invalid_or_network_capable_queries(processor, query):
    with pytest.raises(QueryValidationError):
        processor.prepare(query)


@pytest.mark.parametrize("query", [
    'ASK { ?s ?p "SERVICE" }',
    '# SERVICE <https://example.org/>\nSELECT * WHERE { ?s ?p ?o }',
    'SELECT * WHERE { ?s <urn:SERVICE> ?o }',
    'PREFIX SERVICE: <urn:service:> SELECT * WHERE { ?s SERVICE:p ?o }',
    'SELECT ?s WHERE { ?s ?p """line one\nRESULTS: literal\nSERVICE""" }',
    'SELECT ?s WHERE { ?s ?p ?n FILTER(?n < 3) }',
])
def test_keywords_inside_literals_iris_comments_are_not_policy_violations(processor, query):
    processor.prepare(query)


def test_normalize_and_prepare_are_idempotent(processor):
    first = processor.prepare('SELECT ?s WHERE { ?s aml:hasName ?name }')
    assert processor.prepare(first) == first


@pytest.mark.parametrize("value", [None, 123, {}, []])
def test_non_text_queries_rejected(processor, value):
    with pytest.raises(QueryValidationError):
        processor.prepare(value)


@pytest.mark.parametrize('query', [
    'SELECT * WHERE { BIND(<urn:target> AS ?target) { ?owner <urn:p> ?value FILTER(?owner = ?target) } UNION { ?other <urn:p> ?value } }',
    'SELECT * WHERE { VALUES ?target { <urn:target> } { ?owner <urn:p> ?value BIND(IF(?owner = ?target, ?value, ?owner) AS ?asset) } UNION { ?other <urn:p> ?value } }',
    'SELECT * WHERE { ?target <urn:kind> <urn:asset> . { ?owner <urn:p> ?value FILTER(?owner = ?target) } UNION { ?other <urn:p> ?value } }',
])
def test_scope_guard_rejects_outer_only_expression_bindings(processor, query):
    processor.validate(query)  # Syntax is legal; scope policy is separate.
    with pytest.raises(QueryValidationError, match=r'UNION branch FILTER/BIND reads \?target.*outside'):
        processor.validate_scope(query)


@pytest.mark.parametrize('query', [
    'SELECT * WHERE { BIND(<urn:target> AS ?target) { VALUES ?target { <urn:target> } ?target <urn:p> ?owner FILTER(?owner != ?target) } UNION { BIND(<urn:target> AS ?target) ?target <urn:p> ?owner } }',
    'SELECT * WHERE { BIND(<urn:target> AS ?target) { ?target <urn:p> ?owner FILTER(?owner != ?target) } UNION { ?target <urn:q> ?owner } }',
    'SELECT * WHERE { BIND(<urn:target> AS ?target) { ?owner <urn:p> ?value FILTER EXISTS { ?target <urn:p> ?value } } UNION { ?owner <urn:q> ?value FILTER NOT EXISTS { ?target <urn:q> ?value } } }',
    'SELECT * WHERE { VALUES ?target { <urn:target> } ?target (<urn:p>|<urn:q>) ?owner }',
    'SELECT * WHERE { { <urn:target> ?predicate ?related BIND("OUTGOING" AS ?direction) } UNION { ?related ?predicate <urn:target> BIND("INCOMING" AS ?direction) } }',
])
def test_scope_guard_preserves_legal_local_and_exists_bindings(processor, query):
    processor.validate_scope(query)


def test_local_anchor_policy_rejects_a_late_join_only_when_requested(processor):
    query = 'SELECT * WHERE { VALUES ?target { <urn:target> } { ?target <urn:p> ?owner } UNION { ?target <urn:q> ?owner } }'
    processor.validate_scope(query)
    with pytest.raises(QueryValidationError, match='Move or repeat VALUES inside each branch'):
        processor.validate_scope(query, require_local_anchors=True)


@pytest.mark.parametrize('query', [
    'SELECT * WHERE { VALUES ?target { <urn:target> } { VALUES ?target { <urn:target> } ?target <urn:p> ?owner } UNION { VALUES ?target { <urn:target> } ?target <urn:q> ?owner } }',
    'SELECT * WHERE { VALUES (?target) { (<urn:target>) } { VALUES (?target) { (<urn:target>) } ?target <urn:p> ?owner } UNION { VALUES (?target ?kind) { (<urn:target> <urn:asset>) } ?target <urn:q> ?owner } }',
    'SELECT * WHERE { BIND(<urn:target> AS ?target) { BIND(<urn:target> AS ?target) ?target <urn:p> ?owner } UNION { <urn:target> <urn:q> ?owner } }',
    'SELECT * WHERE { VALUES ?target { <urn:target> } ?target (<urn:p>|<urn:q>) ?owner }',
    'SELECT * WHERE { { ?owner <urn:p> ?value } UNION { VALUES ?owner { <urn:specific> } ?owner <urn:q> ?value } }',
    'SELECT * WHERE { VALUES ?target { <urn:target> } { ?owner <urn:p> ?value FILTER EXISTS { ?target <urn:p> ?value } } UNION { ?owner <urn:q> ?value FILTER NOT EXISTS { ?target <urn:q> ?value } } }',
])
def test_local_anchor_policy_accepts_repeated_anchors_and_finite_paths(processor, query):
    processor.validate_scope(query, require_local_anchors=True)


def test_actual_link_subgraph_exposes_lost_union_target_and_local_values_fix(processor):
    aml = Namespace('https://w3id.org/hsu-aut/AutomationML#')
    root = Path(__file__).resolve().parents[1]
    source = Graph().parse(root / 'rdf' / 'AML.ttl', format='turtle')
    link = sorted(source.subjects(RDF.type, aml.InternalLink))[0]
    side_a, side_b = source.value(link, aml.hasRefPartnerSideA), source.value(link, aml.hasRefPartnerSideB)
    target, neighbor = source.value(predicate=aml.hasInterface, object=side_a), source.value(predicate=aml.hasInterface, object=side_b)
    assert target is not None and neighbor is not None and target != neighbor
    graph = Graph()
    for triple in [
        (link, RDF.type, aml.InternalLink), (link, aml.hasRefPartnerSideA, side_a), (link, aml.hasRefPartnerSideB, side_b),
        (target, RDF.type, aml.InternalElement), (neighbor, RDF.type, aml.InternalElement),
        (target, aml.hasInterface, side_a), (neighbor, aml.hasInterface, side_b),
    ]:
        assert triple in source
        graph.add(triple)
    connected = '''
      ?link a aml:InternalLink ; aml:hasRefPartnerSideA ?interfaceA ; aml:hasRefPartnerSideB ?interfaceB .
      ?ownerA a aml:InternalElement ; aml:hasInterface ?interfaceA .
      ?ownerB a aml:InternalElement ; aml:hasInterface ?interfaceB .
      FILTER(?ownerA = ?target || ?ownerB = ?target)
      BIND(IF(?ownerA = ?target, ?ownerB, ?ownerA) AS ?asset)
    '''
    prefix = f'PREFIX aml: <{aml}> SELECT ?asset WHERE {{ '
    bad = prefix + f'BIND({target.n3()} AS ?target) {{ BIND(?target AS ?asset) }} UNION {{ {connected} }} }}'
    client = RDFLibGraphClient(graph)
    bad_assets = {row['asset']['value'] for row in client.execute(bad)['results']['bindings'] if 'asset' in row}
    assert str(neighbor) not in bad_assets
    with pytest.raises(QueryValidationError, match='outer BIND is not branch correlation'):
        processor.validate_scope(bad)
    values = f'VALUES ?target {{ {target.n3()} }}'
    corrected = prefix + f'{{ {values} BIND(?target AS ?asset) }} UNION {{ {values} {connected} }} }}'
    processor.validate_scope(corrected, require_local_anchors=True)
    corrected_assets = {row['asset']['value'] for row in client.execute(corrected)['results']['bindings'] if 'asset' in row}
    assert str(neighbor) in corrected_assets
