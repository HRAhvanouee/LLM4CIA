from pathlib import Path
from unittest.mock import Mock
from urllib.error import URLError

import pytest
from rdflib import Graph

from llm4cia.graph import GraphDBClient, GraphQueryError, GraphTimeoutError, RDFLibGraphClient
from llm4cia.query import QueryValidationError


@pytest.fixture
def offline():
    graph = Graph().parse(data='@prefix ex: <urn:example:> . ex:s ex:p "value" .', format='turtle')
    return RDFLibGraphClient(graph)


def test_offline_select_ask_and_status(offline):
    result = offline.execute('SELECT ?s ?o WHERE { ?s <urn:example:p> ?o }')
    assert result['head']['vars'] == ['s', 'o']
    assert result['results']['bindings'] == [{'s': {'type': 'uri', 'value': 'urn:example:s'}, 'o': {'type': 'literal', 'value': 'value'}}]
    assert offline.execute('ASK { <urn:example:s> ?p ?o }')['boolean'] is True
    assert offline.execute('ASK { <urn:missing> ?p ?o }')['boolean'] is False
    assert offline.status() == {'backend': 'rdflib', 'online': True, 'status': 'online', 'triple_count': 1}


def test_empty_graph_is_online():
    graph = RDFLibGraphClient()
    assert graph.status()['triple_count'] == 0
    assert graph.execute('ASK { ?s ?p ?o }')['boolean'] is False


@pytest.mark.parametrize('query', [
    'DELETE WHERE { ?s ?p ?o }',
    'SELECT * WHERE { SERVICE <https://example.org/> { ?s ?p ?o } }',
    'ASK FROM <https://example.org/data.ttl> { ?s ?p ?o }',
])
def test_clients_validate_before_any_graph_access(monkeypatch, offline, query):
    network = Mock()
    monkeypatch.setattr('llm4cia.graph.SPARQLWrapper', network)
    local = Mock()
    monkeypatch.setattr(offline.graph, 'query', local)
    for client in (offline, GraphDBClient('http://localhost:7200/repositories/test')):
        with pytest.raises(QueryValidationError):
            client.execute(query)
    network.assert_not_called()
    local.assert_not_called()


@pytest.mark.parametrize('endpoint', ['', 'not-a-url', 'file:///tmp/data', 'http://host:bad'])
def test_graphdb_rejects_invalid_endpoint(endpoint):
    with pytest.raises(ValueError):
        GraphDBClient(endpoint)


@pytest.mark.parametrize('timeout', [0, -1, True, float('inf'), float('nan'), '15'])
def test_graphdb_rejects_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        GraphDBClient('http://localhost:7200/repositories/test', timeout=timeout)


def test_graphdb_posts_with_timeout_and_returns_sparql_json(monkeypatch):
    wrapper = Mock()
    wrapper.query.return_value.convert.return_value = {'head': {}, 'boolean': False}
    factory = Mock(return_value=wrapper)
    monkeypatch.setattr('llm4cia.graph.SPARQLWrapper', factory)
    client = GraphDBClient('https://localhost:7200/repositories/test', timeout=2.3)
    assert client.execute('ASK { ?s ?p ?o }')['boolean'] is False
    wrapper.setTimeout.assert_called_once_with(3)
    wrapper.setMethod.assert_called_once_with('POST')
    wrapper.setReturnFormat.assert_called_once_with('json')
    assert client.status()['online'] is True


@pytest.mark.parametrize('error', [TimeoutError('secret'), URLError(TimeoutError('secret'))])
def test_graphdb_timeout_is_safe_and_specific(monkeypatch, error):
    wrapper = Mock()
    wrapper.query.side_effect = error
    monkeypatch.setattr('llm4cia.graph.SPARQLWrapper', Mock(return_value=wrapper))
    client = GraphDBClient('https://user:secret@localhost:7200/repositories/test?token=secret')
    with pytest.raises(GraphTimeoutError, match='timed out'):
        client.execute('ASK { ?s ?p ?o }')
    status = client.status()
    assert status['online'] is False
    assert 'secret' not in str(status)
    assert status['endpoint'] == 'https://localhost:7200/repositories/test'


@pytest.mark.parametrize('payload', [None, [], {}, {'results': {}}, {'boolean': 'yes'}])
def test_graphdb_rejects_malformed_results(monkeypatch, payload):
    wrapper = Mock()
    wrapper.query.return_value.convert.return_value = payload
    monkeypatch.setattr('llm4cia.graph.SPARQLWrapper', Mock(return_value=wrapper))
    with pytest.raises(GraphQueryError, match='invalid SPARQL JSON'):
        GraphDBClient('http://localhost:7200/repositories/test').execute('ASK { ?s ?p ?o }')


def test_graphdb_error_does_not_return_provider_exception_details(monkeypatch):
    wrapper = Mock()
    wrapper.query.side_effect = RuntimeError('Authorization: secret')
    monkeypatch.setattr('llm4cia.graph.SPARQLWrapper', Mock(return_value=wrapper))
    status = GraphDBClient('http://localhost:7200/repositories/test').status()
    assert status['online'] is False
    assert 'Authorization' not in status['error']


def test_local_files_load_as_union(tmp_path):
    paths = [tmp_path / 'one.ttl', tmp_path / 'two.ttl']
    paths[0].write_text('<urn:s> <urn:p> <urn:o> .', encoding='utf-8')
    paths[1].write_text('<urn:o> <urn:p> "value" .', encoding='utf-8')
    graph = RDFLibGraphClient.from_files(paths)
    result = graph.execute('SELECT ?value WHERE { <urn:s> <urn:p>/<urn:p> ?value }')
    assert result['results']['bindings'][0]['value']['value'] == 'value'


def test_local_files_report_parse_or_missing_sources(tmp_path):
    with pytest.raises(GraphQueryError, match='At least one'):
        RDFLibGraphClient.from_files([])
    with pytest.raises(GraphQueryError, match='does not exist'):
        RDFLibGraphClient.from_files([tmp_path / 'missing.ttl'])
    broken = tmp_path / 'broken.ttl'
    broken.write_text('not turtle', encoding='utf-8')
    with pytest.raises(GraphQueryError, match='Could not parse'):
        RDFLibGraphClient.from_files([broken])


def test_real_turtle_union_crosslinks():
    rdf = Path(__file__).resolve().parents[1] / 'rdf'
    graph = RDFLibGraphClient.from_files([rdf / name for name in ('AML.ttl', 'EC.ttl', 'KG_links.ttl')])
    result = graph.execute('''SELECT ?source ?target ?name WHERE {
      ?source ex:refersToAMLElement ?target .
      ?target a aml:InternalElement ; aml:hasName ?name .
    } LIMIT 3''')
    assert len(result['results']['bindings']) == 3
