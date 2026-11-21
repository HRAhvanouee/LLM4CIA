from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from threading import Event

import pytest
from rdflib import Graph, URIRef, Literal

from llm4cia.cache import AnalysisCache, request_key
from llm4cia.config import Settings
from llm4cia.graph import RDFLibGraphClient


def result(**kwargs):
    return {"complete": True, "consistency_checked": True, "nested": {"refs": ["Q1:R1"]}, **kwargs}


def test_cached_snapshots_are_isolated_and_lru_is_bounded():
    cache = AnalysisCache(max_entries=2)
    original = result()
    cache.run("a", lambda: original)
    original['nested']['refs'].append('external mutation')
    value, status = cache.run("a", lambda: pytest.fail('Cache miss'))
    assert status == 'hit' and value['nested']['refs'] == ['Q1:R1']
    value['nested']['refs'].clear()
    assert cache.run('a', lambda: None)[0]['nested']['refs'] == ['Q1:R1']
    cache.run('b', result)
    cache.run('a', result)
    cache.run('c', result)
    assert cache.run('b', result)[1] == 'miss'


@pytest.mark.parametrize('value', [result(complete=False), result(consistency_checked=False)])
def test_partial_or_unreviewed_answers_are_never_persisted(value):
    cache = AnalysisCache()
    assert cache.run('a', lambda: deepcopy(value))[1] == 'miss'
    assert cache.run('a', lambda: deepcopy(value))[1] == 'miss'


def test_cache_ttl_expiry_and_explicit_disable():
    now = [1]
    cache = AnalysisCache(ttl=5, clock=lambda: now[0])
    cache.run('a', result)
    now[0] = 6
    assert cache.run('a', result)[1] == 'miss'
    assert AnalysisCache(max_entries=0).run('a', result)[1] == 'disabled'
    assert cache.run(None, result)[1] == 'disabled'


def test_concurrent_identical_requests_share_one_computation():
    cache = AnalysisCache()
    entered, release = Event(), Event()
    calls = []
    def compute():
        calls.append(1)
        entered.set()
        assert release.wait(3)
        return result()
    with ThreadPoolExecutor(max_workers=3) as pool:
        owner = pool.submit(cache.run, 'a', compute)
        assert entered.wait(3)
        waiter = pool.submit(cache.run, 'a', compute)
        # An unrelated request must not wait for the owner.
        assert pool.submit(cache.run, 'b', result).result(timeout=2)[1] == 'miss'
        release.set()
        statuses = [owner.result(timeout=2)[1], waiter.result(timeout=2)[1]]
    assert calls == [1] and statuses[0] == 'miss' and statuses[1] in {'coalesced', 'hit'}


def test_failed_computation_is_retryable():
    cache = AnalysisCache()
    def broken():
        raise RuntimeError('safe failure')
    with pytest.raises(RuntimeError):
        cache.run('a', broken)
    assert cache.run('a', result)[1] == 'miss'


def test_changed_snapshot_during_computation_is_not_persisted():
    cache = AnalysisCache()
    assert cache.run('a', result, is_current=lambda: False)[1] == 'miss'
    assert cache.run('a', result)[1] == 'miss'


def test_graph_mutation_with_equal_triple_count_invalidates_request_key(tmp_path):
    settings = Settings.from_env(tmp_path, environ={'OPENAI_API_KEY': 'offline-test-secret'})
    provider = settings.providers['openai']
    graph = RDFLibGraphClient(Graph().parse(data='<urn:a> <urn:p> "old" .', format='turtle'))
    def key(**kwargs):
        return request_key(graph, settings, kwargs.get('provider', provider), kwargs.get('request','Analyze change 1'), kwargs.get('model','gpt-6-sol'), kwargs.get('numbers',(1,)), kwargs.get('list_uri'), include_evidence_details=kwargs.get('include_evidence_details', True))
    first = key()
    assert first == key()
    graph.graph.set((URIRef('urn:a'), URIRef('urn:p'), Literal('new')))
    assert len(graph.graph) == 1 and key() != first
    baseline = key()
    assert key(request='Analyze change 3') != baseline
    assert key(model='other-model') != baseline
    assert key(numbers=(3,)) != baseline
    assert key(list_uri='urn:list:other') != baseline
    assert key(include_evidence_details=False) != baseline
    assert key(provider=replace(provider, api_key='different-offline-key')) != baseline
    assert request_key(object(), settings, provider, 'Analyze', 'gpt-6-sol', None, None) is None
    assert 'offline-test-secret' not in baseline
