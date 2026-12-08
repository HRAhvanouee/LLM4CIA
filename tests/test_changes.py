from pathlib import Path
import random

import pytest
from rdflib import BNode, Graph, Literal, Namespace, RDF, URIRef

from llm4cia.changes import AASChangeRepository, ChangeSelectionError
from llm4cia.graph import RDFLibGraphClient
from llm4cia.query import QueryProcessor


AAS = Namespace('https://admin-shell.io/aas/3/')
AML = Namespace('https://w3id.org/hsu-aut/AutomationML#')
EXT = Namespace('https://admin-shell.io/aas/3/extended/')


def make_graph(indices=(0, 1, 2, 3, 4, 5), list_id='main'):
    triples = []
    model, record_list = URIRef(f'urn:model:{list_id}'), URIRef(f'urn:list:{list_id}')
    triples.extend([
        (model, RDF.type, AAS.Submodel),
        (model, AAS.idShort, Literal('DeterministicEngineeringChange')),
        (model, AAS.submodelElement, record_list),
        (record_list, AAS.idShort, Literal('ChangeRecords')),
        (record_list, AAS.orderRelevant, Literal(True)),
    ])
    for serial, index in enumerate(indices):
        # URI/serialization order intentionally differs from the AAS index.
        record = URIRef(f'urn:record:{list_id}:{100 - serial}')
        operation, item, target_prop, reference = [URIRef(f'{record}:{part}') for part in ('op', 'item', 'target', 'reference')]
        target = URIRef(f'urn:asset:{list_id}:{serial}')
        identifier = f'asset-{list_id}-{serial}'
        triples.extend([
            (record_list, AAS.value, record), (record, AAS["index"], Literal(index)),
            (record, AAS.value, operation), (operation, AAS.idShort, Literal('ChangeType')),
            (operation, AAS.value, Literal('PATCH')),
            (record, AAS.value, item), (item, AAS.idShort, Literal('ItemChange')),
            (item, AAS.value, target_prop), (target_prop, AAS.idShort, Literal('AMLElement')),
            (target_prop, AAS.value, reference), (reference, RDF.type, AAS.Reference),
            (target, RDF.type, AML.InternalElement), (target, AML.hasID, Literal(identifier)),
            (target, AML.hasName, Literal(f'Asset {serial}')),
        ])
        for key_index, key_type, value in [(2, AAS.KeyType_FragmentReference, identifier), (0, AAS.KeyType_Submodel, f'urn:aml:{list_id}'), (1, AAS.KeyType_File, 'model.aml')]:
            key = URIRef(f'{reference}:key:{key_index}')
            triples.extend([(reference, AAS.key, key), (key, AAS["index"], Literal(key_index)), (key, AAS.keyType, key_type), (key, AAS.value, Literal(value))])
        for state, value in [('TechnicalDataCurrentState', 10), ('TechnicalDataChanges', 20)]:
            prop, state_ref, submodel, leaf = [URIRef(f'{record}:{state}:{part}') for part in ('property', 'ref', 'model', 'leaf')]
            triples.extend([
                (item, AAS.value, prop), (prop, AAS.idShort, Literal(state)), (prop, AAS.value, state_ref),
                (state_ref, EXT.resolvesTo, submodel), (submodel, AAS.submodelElement, leaf),
                (leaf, AAS.idShort, Literal('Speed')), (leaf, AAS.value, Literal(value)),
            ])
    random.Random(71).shuffle(triples)
    graph = Graph()
    for triple in triples:
        graph.add(triple)
    return graph


def test_selection_follows_metadata_not_uri_or_triple_order():
    repository = AASChangeRepository(RDFLibGraphClient(make_graph()))
    records = repository.select([5, 2, 5])
    assert [record['number'] for record in records] == [2, 5]
    assert [record['index'] for record in records] == [1, 4]
    assert [record['target_uris'] for record in records] == [['urn:asset:main:1'], ['urn:asset:main:4']]
    assert all(record['type'] == 'PATCH' and not record['warnings'] for record in records)
    assert records[0]['target_resolutions'] == [{'uri': 'urn:asset:main:1', 'match_methods': ['explicit_hasID']}]
    assert records[0]['retrieval_queries']
    assert records[0]['state_differences'] == [{
        'path': ['Speed'],
        'current_values': [{'type': 'literal', 'value': '10', 'datatype': 'http://www.w3.org/2001/XMLSchema#integer'}],
        'changed_values': [{'type': 'literal', 'value': '20', 'datatype': 'http://www.w3.org/2001/XMLSchema#integer'}],
        'kind': 'modified',
    }]
    assert not records[0]['blocking_warnings']
    for query in records[0]['retrieval_queries']:
        QueryProcessor().validate(query)
    assert [key['index'] for key in records[0]['target_keys']] == [0, 1, 2]
    assert any(fact['object'].get('value') == '10' for fact in records[0]['current_state'])
    assert any(fact['object'].get('value') == '20' for fact in records[0]['changed_state'])
    assert all(not fact['subject'].startswith('urn:record:main:100') for fact in records[0]['facts'])


def test_list_records_and_select_all_support_varied_size():
    repository = AASChangeRepository(RDFLibGraphClient(make_graph(tuple(range(7)))))
    assert [record['number'] for record in repository.list_records()] == list(range(1, 8))
    assert [record['number'] for record in repository.select()] == list(range(1, 8))


def test_non_contiguous_indices_preserve_gaps():
    repository = AASChangeRepository(RDFLibGraphClient(make_graph((0, 2, 6, 8, 11))))
    assert [record['number'] for record in repository.list_records()] == [1, 3, 7, 9, 12]
    assert repository.select([12])[0]['index'] == 11
    with pytest.raises(ChangeSelectionError, match='absent'):
        repository.select([2])


@pytest.mark.parametrize('numbers', [[], [0], [-1], [True], [1.5], ['1'], [9]])
def test_invalid_or_missing_numbers_do_not_fall_back_to_other_records(numbers):
    repository = AASChangeRepository(RDFLibGraphClient(make_graph()))
    with pytest.raises(ChangeSelectionError):
        repository.select(numbers)


def test_duplicate_and_missing_index_are_explicitly_ambiguous():
    graph = make_graph((0, 0, 2, 3, 4))
    with pytest.raises(ChangeSelectionError, match='Duplicate'):
        AASChangeRepository(RDFLibGraphClient(graph)).select([1])
    graph.remove((URIRef('urn:record:main:100'), AAS["index"], None))
    with pytest.raises(ChangeSelectionError, match='requires one valid'):
        AASChangeRepository(RDFLibGraphClient(graph)).select([3])


def test_multiple_lists_require_explicit_scope_for_number_selection():
    graph = make_graph() + make_graph(list_id='second')
    repository = AASChangeRepository(RDFLibGraphClient(graph))
    with pytest.raises(ChangeSelectionError, match='multiple'):
        repository.select([1])
    records = repository.select([1], list_uri='urn:list:second')
    assert len(records) == 1 and records[0]['target_uris'] == ['urn:asset:second:0']


def test_unknown_operation_and_blank_or_missing_target_are_not_guessed():
    graph = make_graph()
    operation = URIRef('urn:record:main:100:op')
    graph.set((operation, AAS.value, Literal('UNKNOWN')))
    graph.set((URIRef('urn:record:main:100:target'), AAS.value, Literal('')))
    graph.remove((URIRef('urn:record:main:99:target'), AAS.value, None))
    records = AASChangeRepository(RDFLibGraphClient(graph)).select([1, 2])
    assert records[0]['type'] == 'UNKNOWN'
    assert all(record['target_uris'] == [] and record['warnings'] for record in records)
    assert records[1]['target_terms'] == []


def test_absent_or_ambiguous_explicit_aml_identity_stays_unresolved():
    graph = make_graph()
    graph.remove((URIRef('urn:asset:main:0'), AML.hasID, None))
    graph.add((URIRef('urn:other'), RDF.type, AML.InternalElement))
    graph.add((URIRef('urn:other'), AML.hasID, Literal('asset-main-1')))
    records = AASChangeRepository(RDFLibGraphClient(graph)).select([1, 2])
    assert records[0]['target_uris'] == []
    assert set(records[1]['target_uris']) == {'urn:asset:main:1', 'urn:other'}
    assert all(any('ambiguous' in warning for warning in record['warnings']) for record in records)


def test_invalid_reference_key_order_never_establishes_a_target():
    graph = make_graph()
    graph.set((URIRef('urn:record:main:100:reference:key:2'), AAS['index'], Literal(1)))
    record = AASChangeRepository(RDFLibGraphClient(graph)).select([1])[0]
    assert record['target_uris'] == []
    assert any('ordered fragment keys' in warning for warning in record['warnings'])


def test_ambiguous_state_paths_are_not_reported_as_property_differences():
    graph = make_graph()
    state = URIRef('urn:record:main:100:TechnicalDataChanges:model')
    duplicate = URIRef('urn:duplicate-property')
    graph.add((state, AAS.submodelElement, duplicate))
    graph.add((duplicate, AAS.idShort, Literal('Speed')))
    graph.add((duplicate, AAS.value, Literal(99)))
    record = AASChangeRepository(RDFLibGraphClient(graph)).select([1])[0]
    assert not record['state_differences']
    assert any('ambiguous' in warning for warning in record['blocking_warnings'])


@pytest.mark.parametrize('operation, required', [('DELETE', False), ('PATCH', True), ('PUT', True), ('POST', True)])
def test_required_state_depends_on_operation(operation, required):
    graph = make_graph()
    graph.set((URIRef('urn:record:main:100:op'), AAS.value, Literal(operation)))
    current = URIRef('urn:record:main:100:TechnicalDataCurrentState:property')
    changed = URIRef('urn:record:main:100:TechnicalDataChanges:property')
    graph.remove((current, AAS.value, None))
    graph.remove((changed, AAS.value, None))
    record = AASChangeRepository(RDFLibGraphClient(graph)).select([1])[0]
    assert bool(record['blocking_warnings']) is required


def test_depth_and_fact_limits_are_visible():
    graph = RDFLibGraphClient(make_graph())
    record = AASChangeRepository(graph, max_depth=1).select([1])[0]
    assert any('limit' in warning for warning in record['warnings'])
    record = AASChangeRepository(graph, max_facts=5).select([1])[0]
    assert any('limit' in warning for warning in record['warnings'])


@pytest.mark.parametrize('predicate', [AAS.value, AAS.submodelElement, AAS.key, AAS.first, AAS.second, EXT.resolvesTo])
def test_blank_node_relations_branch_blocks_an_otherwise_resolved_delete(predicate):
    graph = make_graph()
    record_uri = URIRef('urn:record:main:100')
    graph.set((URIRef(f'{record_uri}:op'), AAS.value, Literal('DELETE')))
    relation_list, anonymous_relation = URIRef('urn:relation-list'), BNode()
    graph.add((URIRef(f'{record_uri}:item'), AAS.value, relation_list))
    graph.add((relation_list, AAS.idShort, Literal('AMLRelationsList')))
    graph.add((relation_list, predicate, anonymous_relation))
    graph.add((anonymous_relation, AAS.value, Literal('dependency information')))
    record = AASChangeRepository(RDFLibGraphClient(graph)).select([1])[0]
    assert record['type'] == 'DELETE' and record['target_uris'] == ['urn:asset:main:0']
    assert any('skolemize' in warning and 'stable IRIs' in warning for warning in record['blocking_warnings'])
    assert any(fact['object'].get('type') == 'bnode' for fact in record['facts'])
    assert all('_:' not in query for query in record['retrieval_queries'])


def test_nonempty_relationship_endpoints_and_ordered_keys_are_preserved_generically():
    graph = make_graph()
    record_uri = URIRef('urn:record:main:100')
    relation_list, relation = URIRef('urn:selected-relations'), URIRef('urn:relationship')
    graph.add((URIRef(f'{record_uri}:item'), AAS.value, relation_list))
    graph.add((relation_list, AAS.idShort, Literal('AMLRelationsList')))
    graph.add((relation_list, AAS.value, relation))
    graph.add((relation, RDF.type, AAS.RelationshipElement))
    for side in ('first', 'second'):
        reference, key = URIRef(f'urn:endpoint:{side}'), URIRef(f'urn:key:{side}')
        graph.add((relation, AAS[side], reference))
        graph.add((reference, RDF.type, AAS.Reference))
        graph.add((reference, AAS.key, key))
        graph.add((key, AAS['index'], Literal(0)))
        graph.add((key, AAS.keyType, AAS.KeyType_GlobalReference))
        graph.add((key, AAS.value, Literal(f'urn:asset:{side}')))
    record = AASChangeRepository(RDFLibGraphClient(graph)).select([1])[0]
    assert record['relation_lists'][0]['member_count'] == 1
    assert record['relation_lists'][0]['fully_retrieved']
    values = {fact['object']['value'] for fact in record['facts']}
    assert {'urn:asset:first', 'urn:asset:second'} <= values


def test_empty_fully_retrieved_relation_list_is_explicit_context():
    graph = make_graph()
    relation_list = URIRef('urn:empty-relations')
    graph.add((URIRef('urn:record:main:100:item'), AAS.value, relation_list))
    graph.add((relation_list, AAS.idShort, Literal('AMLRelationsList')))
    record = AASChangeRepository(RDFLibGraphClient(graph)).select([1])[0]
    assert record['relation_lists'] == [{'uri': str(relation_list), 'members': [], 'fully_retrieved': True, 'member_count': 0}]


def test_real_turtle_first_and_third_records_resolve_correctly():
    rdf = Path(__file__).resolve().parents[1] / 'rdf'
    graph = RDFLibGraphClient.from_files([rdf / name for name in ('AML.ttl', 'EC.ttl', 'KG_links.ttl')])
    records = AASChangeRepository(graph).select([1, 3])
    assert [record['index'] for record in records] == [0, 2]
    assert [record['type'] for record in records] == ['PATCH', 'DELETE']
    assert all(len(record['target_uris']) == 1 for record in records)
    assert all(record['target_resolutions'][0]['match_methods'] == ['exact_uri_fragment'] for record in records)
    assert all(record['facts'] and record['current_state'] for record in records)
    assert records[0]['changed_state']
    assert not records[1]['changed_state']
    assert any('no resolved technical property' in warning for warning in records[1]['warnings'])
    assert not records[1]['blocking_warnings']
    assert records[0]['state_requirements'] == {'current_state':True,'changed_state':True}
    assert records[1]['state_requirements'] == {'current_state':False,'changed_state':False}
    assert any(delta['path'][-1] == 'State' and delta['current_values'][0]['value'] == '20.0' and delta['changed_values'][0]['value'] == '30.0' for delta in records[0]['state_differences'])
    name_query = 'SELECT ?name WHERE { <' + records[1]['target_uris'][0] + '> aml:hasName ?name }'
    assert graph.execute(name_query)['results']['bindings'][0]['name']['value'] == 'PS1_Pumpe'
