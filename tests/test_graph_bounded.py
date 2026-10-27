import math
import time

import pytest
from rdflib import Graph

from llm4cia.graph import GraphTimeoutError, RDFLibGraphClient
from llm4cia.graph_worker import run_query


def client():
    return RDFLibGraphClient(Graph().parse(data='<urn:a> <urn:connected> <urn:b> .', format='turtle'))


def test_isolated_query_returns_actual_typed_bindings_and_ask():
    graph = client()
    result = graph.execute_bounded('SELECT ?asset WHERE { ?asset <urn:connected> <urn:b> }', timeout=15)
    assert result['results']['bindings'] == [{'asset': {'type': 'uri', 'value': 'urn:a'}}]
    assert graph.execute_bounded('ASK { <urn:a> <urn:connected> <urn:b> }', timeout=15)['boolean']


def test_native_worker_preserves_standard_union_bindings_and_datatypes():
    graph = RDFLibGraphClient(Graph().parse(data='''
      @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
      <urn:a> <urn:p> "1.5"^^xsd:double ; <urn:q> <urn:b> .
      <urn:c> <urn:p> 8 .
    ''', format='turtle'))
    query = '''SELECT ?s ?v WHERE {
      { VALUES ?s { <urn:a> } ?s <urn:p> ?v }
      UNION
      { VALUES ?s { <urn:a> } ?s <urn:q> ?v }
    }'''
    native = graph.execute_bounded(query, timeout=15)['results']['bindings']
    assert len(native) == 2 and {row['s']['value'] for row in native} == {'urn:a'}
    assert any(row['v']['type'] == 'uri' and row['v']['value'] == 'urn:b' for row in native)
    assert any(row['v'].get('datatype') == 'http://www.w3.org/2001/XMLSchema#double' and float(row['v']['value']) == 1.5 for row in native)


def test_local_deadline_terminates_worker_instead_of_leaking_a_query_thread():
    graph = client()
    started = time.monotonic()
    with pytest.raises(GraphTimeoutError, match='timed out'):
        graph.execute_bounded('SELECT ?s ?p ?o WHERE { ?s ?p ?o }', timeout=0.00001)
    assert time.monotonic() - started < 4


@pytest.mark.parametrize('timeout', [0, -1, True, None, math.nan, math.inf, '15'])
def test_invalid_local_query_deadlines_fail_before_starting_worker(timeout):
    with pytest.raises(ValueError):
        client().execute_bounded('ASK {}', timeout=timeout)


@pytest.mark.parametrize('snapshot, expected', [('<urn:a> <urn:p> <urn:b> .', 'ok'), ('invalid RDF input', 'error')])
def test_worker_serializes_safe_results_and_closes_connection(snapshot, expected):
    class Connection:
        closed = False
        sent = None
        def send(self, value):
            self.sent = value
        def close(self):
            self.closed = True
    connection = Connection()
    run_query(connection, snapshot, 'ASK { ?s ?p ?o }')
    assert connection.closed and connection.sent[0] == expected
    if expected == 'ok':
        assert connection.sent[1]['boolean']
    else:
        assert connection.sent[1] is None
