import re
from pathlib import Path

import pytest

from rdflib import Graph, Literal, Namespace, RDF, URIRef

import Ontology
from llm4cia import ontology
from llm4cia.graph import RDFLibGraphClient


@pytest.fixture(scope='module')
def real_graph():
    rdf = Path(__file__).resolve().parents[1] / 'rdf'
    return RDFLibGraphClient.from_files([rdf / name for name in ('AML.ttl', 'EC.ttl', 'KG_links.ttl')])


def ec_example(heading):
    section = ontology.EC_ONTOLOGY_CONTEXT.split(heading, 1)[1]
    match = re.search(r'(PREFIX aas:.*?\n}\nORDER BY [^\n]+)', section, re.S)
    assert match is not None
    return match[1]


def aml_example(heading):
    section = ontology.AML_ONTOLOGY_CONTEXT.split(heading, 1)[1]
    match = re.search(r'(PREFIX aml:.*?\n})', section, re.S)
    assert match is not None
    return match[1]


def test_legacy_imports_preserve_context_identity():
    for name in ('AML_ONTOLOGY_CONTEXT', 'EC_ONTOLOGY_CONTEXT', 'KG_LINKS_ONTOLOGY_CONTEXT'):
        assert getattr(Ontology, name) is getattr(ontology, name)


def test_complete_subtree_example_includes_root_and_descendants():
    section = ontology.AML_ONTOLOGY_CONTEXT.split('When the user asks for the complete subtree including the root:')[1]
    query = re.search(r'(PREFIX aml:.*?\n})', section, re.S)[1]
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      <urn:root> a aml:InternalElement ; aml:hasName "Tank1_T1" ; aml:hasPart <urn:child> .
      <urn:child> a aml:InternalElement ; aml:hasPart <urn:grandchild> .
      <urn:grandchild> a aml:InternalElement .
    ''', format='turtle'))
    rows = graph.execute(query)['results']['bindings']
    assert {row['element']['value'] for row in rows} == {'urn:root', 'urn:child', 'urn:grandchild'}


def test_numeric_attribute_example_matches_typed_numeric_values():
    section = ontology.AML_ONTOLOGY_CONTEXT.split('"Find all engineering elements with Pressure = 1."')[1]
    query = re.search(r'(PREFIX aml:.*?\n})', section, re.S)[1]
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
      <urn:tank> a aml:InternalElement ; aml:hasName "Tank" ; aml:hasAttribute <urn:pressure> .
      <urn:pressure> aml:hasName "Pressure" ; aml:hasAttributeValue "1.0"^^xsd:double .
      <urn:other> a aml:InternalElement ; aml:hasName "Other" ; aml:hasAttribute <urn:other-pressure> .
      <urn:other-pressure> aml:hasName "Pressure" ; aml:hasAttributeValue 2 .
    ''', format='turtle'))
    assert [row['element']['value'] for row in graph.execute(query)['results']['bindings']] == ['urn:tank']


def test_ec_numbering_example_uses_explicit_aas_index(real_graph):
    query = ec_example('Known working SPARQL pattern for finding ChangeRecord entries:')
    rows = real_graph.execute(query)['results']['bindings']
    assert rows
    assert all(int(row['changeNumber']['value']) == int(row['recordIndex']['value']) + 1 for row in rows)
    assert [int(row['recordIndex']['value']) for row in rows] == sorted(int(row['recordIndex']['value']) for row in rows)


def test_ec_reference_example_returns_ordered_structured_keys(real_graph):
    query = ec_example('Known working semantic pattern for reading the ordered AML target reference:')
    rows = real_graph.execute(query)['results']['bindings']
    assert rows
    for record in {row['changeRecord']['value'] for row in rows}:
        keys = [row for row in rows if row['changeRecord']['value'] == record]
        indices = [int(row['keyIndex']['value']) for row in keys]
        assert indices == sorted(indices)
        assert all(row['reference']['type'] == 'uri' and row['keyValue']['type'] == 'literal' for row in keys)
        types = {row['keyType']['value'] for row in keys}
        assert 'https://admin-shell.io/aas/3/KeyType_Submodel' in types
        assert 'https://admin-shell.io/aas/3/KeyType_FragmentReference' in types


def test_ec_current_state_example_reads_properties_after_reference_resolution(real_graph):
    aas = Namespace('https://admin-shell.io/aas/3/')
    extended = Namespace('https://admin-shell.io/aas/3/extended/')
    graph = real_graph.graph
    candidates = []
    for change_list in graph.subjects(aas.idShort, Literal('ChangeRecords')):
        for record in graph.objects(change_list, aas.value):
            for item in graph.objects(record, aas.value):
                if (item, aas.idShort, Literal('ItemChange')) not in graph:
                    continue
                for state_element in graph.objects(item, aas.value):
                    state_name = graph.value(state_element, aas.idShort)
                    if str(state_name) not in {'TechnicalDataCurrentState', 'TechnicalDataChanges'}:
                        continue
                    for reference in graph.objects(state_element, aas.value):
                        for technical_submodel in graph.objects(reference, extended.resolvesTo):
                            candidates.append((record, technical_submodel, str(state_name)))
    rows, seen_states = [], set()
    example = ec_example('Known working pattern for reading resolved current/new technical properties:')
    for record, technical_submodel, state_name in sorted(candidates):
        if state_name in seen_states:
            continue
        query = example.replace('<urn:verified-change-record>', record.n3()).replace('<urn:verified-technical-submodel>', technical_submodel.n3())
        rows.extend(real_graph.execute(query)['results']['bindings'])
        seen_states.add(state_name)
    assert rows
    assert {'TechnicalDataCurrentState', 'TechnicalDataChanges'} <= {row['stateName']['value'] for row in rows}
    assert all(row['stateReference']['value'] != row['technicalSubmodel']['value'] for row in rows)
    assert all(row['value']['type'] == 'literal' and row['property']['type'] == 'uri' for row in rows)


def test_ec_context_has_no_conflicting_direct_target_guidance():
    context = ontology.EC_ONTOLOGY_CONTEXT
    assert '?element aas:value ?target' not in context
    assert 'SELECT ?target' not in context
    assert 'not a direct AML target URI or target identifier literal' in context
    assert 'is aas:index + 1' in context
    assert 'Such a destination is not itself the AML target' in context
    assert 'their aas:value is an\naas:Reference, not a technical property value' in context


def test_real_flat_membership_example_excludes_nested_elements_from_roots(real_graph):
    aml = Namespace('https://w3id.org/hsu-aut/AutomationML#')
    graph = real_graph.graph
    members = {element for hierarchy in graph.subjects(RDF.type, aml.InstanceHierarchy) for element in graph.objects(hierarchy, aml.hasInternalElement)}
    expected = {element for element in members if (element, RDF.type, aml.InternalElement) in graph and not any((parent, RDF.type, aml.InternalElement) in graph for parent in graph.subjects(aml.hasPart, element))}
    assert expected and members - expected
    query = aml_example('Known SPARQL pattern for finding the top-level engineering elements:')
    actual = {row['element']['value'] for row in real_graph.execute(query)['results']['bindings']}
    assert actual == {str(element) for element in expected}


def test_numeric_example_requires_typed_or_explicitly_declared_numeric_values():
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
      @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
      <urn:declared> a aml:InternalElement ; aml:hasName "Declared" ; aml:hasAttribute <urn:a> .
      <urn:a> aml:hasName "Pressure" ; aml:hasAttributeValue "1" ; aml:hasDataType "xs:double" ; aml:hasUnitName "kPa" .
      <urn:untyped> a aml:InternalElement ; aml:hasName "Untyped" ; aml:hasAttribute <urn:b> .
      <urn:b> aml:hasName "Pressure" ; aml:hasAttributeValue "1" .
      <urn:string> a aml:InternalElement ; aml:hasName "String" ; aml:hasAttribute <urn:c> .
      <urn:c> aml:hasName "Pressure" ; aml:hasAttributeValue "1" ; aml:hasDataType "xs:string" .
      <urn:invalid> a aml:InternalElement ; aml:hasName "Invalid" ; aml:hasAttribute <urn:d> .
      <urn:d> aml:hasName "Pressure" ; aml:hasAttributeValue "invalid" ; aml:hasDataType "xs:double" .
      <urn:conflicting> a aml:InternalElement ; aml:hasName "Conflicting" ; aml:hasAttribute <urn:e> .
      <urn:e> aml:hasName "Pressure" ; aml:hasAttributeValue "1" ; aml:hasDataType "xs:double" ; aml:hasAttributeDataType "xs:float" .
    ''', format='turtle'))
    query = aml_example('"Find all engineering elements with Pressure = 1."')
    rows = graph.execute(query)['results']['bindings']
    assert len(rows) == 1 and rows[0]['element']['value'] == 'urn:declared'
    assert rows[0]['value'] == {'type': 'literal', 'value': '1'}
    assert rows[0]['unit']['value'] == 'kPa'


def test_numeric_example_reads_actual_lexical_values_and_retains_declared_type(real_graph):
    query = aml_example('"Find all engineering elements with Pressure = 1."')
    rows = real_graph.execute(query)['results']['bindings']
    assert rows
    assert all(row['value']['value'] == '1' and not row['value'].get('datatype') for row in rows)
    assert all(float(row['numericValue']['value']) == 1 and row['declaredType']['value'].startswith('xs:') for row in rows)
    assert all(row['unit']['value'] == 'kPa' for row in rows)


def test_anchored_nested_attribute_example_distinguishes_attribute_containment(real_graph):
    aml = Namespace('https://w3id.org/hsu-aut/AutomationML#')
    graph = real_graph.graph
    candidates = sorted((element, direct, child) for element in graph.subjects(RDF.type, aml.InternalElement) for direct in graph.objects(element, aml.hasAttribute) for child in graph.objects(direct, aml.hasPart) if (child, RDF.type, aml.Attribute) in graph)
    assert candidates
    element, direct, child = candidates[0]
    query = aml_example('Anchored pattern for direct attributes and one discovered nesting level:').replace('<urn:verified-target>', element.n3())
    found = {row['attribute']['value'] for row in real_graph.execute(query)['results']['bindings']}
    assert str(direct) in found and str(child) in found
    assert (child, RDF.type, aml.InternalElement) not in graph


def test_anchored_connectivity_examples_match_actual_link_ownership(real_graph):
    aml = Namespace('https://w3id.org/hsu-aut/AutomationML#')
    graph = real_graph.graph
    adjacency = {}
    edge_facts = {}
    for link in graph.subjects(RDF.type, aml.InternalLink):
        for interface_a in graph.objects(link, aml.hasRefPartnerSideA):
            for interface_b in graph.objects(link, aml.hasRefPartnerSideB):
                for owner_a in graph.subjects(aml.hasInterface, interface_a):
                    for owner_b in graph.subjects(aml.hasInterface, interface_b):
                        if all((owner, RDF.type, aml.InternalElement) in graph for owner in (owner_a, owner_b)):
                            adjacency.setdefault(owner_a, set()).add(owner_b)
                            adjacency.setdefault(owner_b, set()).add(owner_a)
                            edge_facts[(owner_a, owner_b)] = link
                            edge_facts[(owner_b, owner_a)] = link
    target = sorted(adjacency)[0]
    one_hop = aml_example('Efficient anchored one-hop asset connectivity query:').replace('<urn:verified-target>', target.n3())
    rows = real_graph.execute_bounded(one_hop, timeout=5)['results']['bindings']
    assert {row['neighbor']['value'] for row in rows} == {str(neighbor) for neighbor in adjacency[target] if neighbor != target}
    two_hop = aml_example('Efficient anchored two-hop candidate connectivity query:').replace('<urn:verified-target>', target.n3())
    actual = {(row['middle']['value'], row['neighbor']['value']) for row in real_graph.execute_bounded(two_hop, timeout=5)['results']['bindings']}
    expected = {(str(middle), str(neighbor)) for middle in adjacency[target] for neighbor in adjacency.get(middle, set()) if neighbor != target}
    assert actual == expected
