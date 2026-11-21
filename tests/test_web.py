"""Route and presentation tests with injected, entirely offline collaborators."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from llm4cia.config import Settings
from llm4cia.graph import GraphQueryError
from llm4cia.agents import RateLimitError, QuotaExceededError
from llm4cia.providers import ModelProviderRegistry, ProviderError
from llm4cia.web import MAX_REQUEST_CHARS, create_app


class FakeService:
    def __init__(self):
        self.calls = []
        self.failure = None

    def analyze(self, **kwargs):
        self.calls.append(kwargs)
        if self.failure:
            raise self.failure
        return {"success": True, "query": "SELECT ?s WHERE { ?s ?p ?o }", "results": "Result 1: s=urn:test", "impact": "اثر تغییر", "summary": "Summary"}


class FakeGraph:
    def __init__(self):
        self.failure = None

    def status(self):
        if self.failure:
            raise self.failure
        return {"online": True, "status": "online", "backend": "graphdb", "endpoint": "http://localhost:7200/repositories/test"}


class FakeRegistry(ModelProviderRegistry):
    def __init__(self, settings):
        super().__init__(settings)
        self.calls = []
        self.online = True

    def status(self, provider=None, model=None):
        selected, model_name = self.resolve(provider, model)
        self.calls.append((provider, model))
        return {"online": self.online and bool(selected.api_key), "model": model_name, "available": self.online, "error": "private-synthetic-diagnostic"}


@pytest.fixture
def collaborators(tmp_path):
    settings = Settings.from_env(tmp_path, environ={
        "KICONNECT_API_KEY": "ki-synthetic-secret",
        "KICONNECT_MODELS": "ki-one,ki-two",
        "OPENAI_API_KEY": "openai-synthetic-secret",
        "OPENAI_MODELS": "openai-one,openai-two",
        "DEFAULT_PROVIDER": "openai",
    })
    service = FakeService()
    graph = FakeGraph()
    registry = FakeRegistry(settings)
    app = create_app(settings=settings, service=service, registry=registry, graph_client=graph)
    app.config["TESTING"] = True
    return SimpleNamespace(settings=settings, service=service, graph=graph, registry=registry, app=app, client=app.test_client())


def test_template_and_static_assets_preserve_ui_and_add_provider_selection(collaborators):
    response = collaborators.client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'id="provider"' in html
    assert 'id="model"' in html
    assert 'id="changeNumbers"' in html
    assert 'id="queryPacket" class="query-packet-select" disabled' in html
    assert 'id="copyQueryButton" class="copy-btn" onclick="copyQuery()" disabled' in html
    assert "KI:connect" in html and "OpenAI" in html
    assert 'value="openai" selected' in html
    assert 'href="/static/app.css"' in html
    assert 'src="/static/app.js"' in html
    assert "Generated SPARQL" in html and "Change Impact Analysis" in html
    assert '"show_evidence_details": false' in html
    assert 'id="resultCount"' not in html
    assert "openai-synthetic-secret" not in html
    css = collaborators.client.get("/static/app.css")
    javascript = collaborators.client.get("/static/app.js")
    assert css.status_code == javascript.status_code == 200
    code = javascript.get_data(as_text=True)
    assert "innerHTML" not in code
    assert "textContent" in code
    assert "change_indices: changeIndices" in code


def test_provider_metadata_and_health_are_safe_and_match_default_provider(collaborators):
    metadata = collaborators.client.get("/providers").get_json()
    assert metadata["default_provider"] == "openai"
    assert metadata["providers"]["kiconnect"]["models"] == ["ki-one", "ki-two"]
    assert metadata["providers"]["openai"]["default_model"] == "openai-one"
    assert metadata["providers"]["openai"]["configured"] is True
    health = collaborators.client.get("/health").get_json()
    assert health["status"] == "running"
    assert health["provider"] == "openai"
    assert health["models"] == ["openai-one", "openai-two"]
    for payload in (metadata, health):
        assert "openai-synthetic-secret" not in repr(payload)
        assert "ki-synthetic-secret" not in repr(payload)
        assert "api_key" not in repr(payload)
    assert collaborators.service.calls == collaborators.registry.calls == []


@pytest.mark.parametrize("provider,model", [("kiconnect", "ki-two"), ("openai", "openai-two")])
def test_analyze_forwards_selected_provider_model_and_change_records(collaborators, provider, model):
    response = collaborators.client.post("/analyze", json={"request": "  Review tank changes  ", "provider": provider, "model": model, "change_indices": [1, 3]})
    assert response.status_code == 200
    assert collaborators.service.calls == [{
        "user_request": "Review tank changes", "provider": provider, "model": model,
        "change_indices": [1, 3], "include_evidence_details": False,
    }]
    assert response.get_json()["change_indices"] == [1, 3]
    assert response.get_json()["provider"] == provider
    assert "اثر تغییر" in response.get_data(as_text=True)


def test_natural_language_selection_uses_provider_specific_defaults(collaborators):
    response = collaborators.client.post("/analyze", json={"request": "Analyze the first and third changes", "provider": "kiconnect"})
    assert response.status_code == 200
    assert collaborators.service.calls[0] == {
        "user_request": "Analyze the first and third changes", "provider": "kiconnect", "model": "ki-one",
        "change_indices": None, "include_evidence_details": False,
    }


def test_legacy_request_shape_uses_server_default(collaborators):
    response = collaborators.client.post("/analyze", json={"request": "Review changes"})
    assert response.status_code == 200
    assert collaborators.service.calls[0]["provider"] == "openai"
    assert collaborators.service.calls[0]["model"] == "openai-one"


@pytest.mark.parametrize("payload", [[], "scalar", 1, True, None])
def test_analyze_requires_json_object(collaborators, payload):
    response = collaborators.client.post("/analyze", data=__import__("json").dumps(payload), content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["success"] is False
    assert collaborators.service.calls == []


def test_malformed_json_is_a_safe_client_error(collaborators):
    response = collaborators.client.post("/analyze", data='{"request":', content_type="application/json")
    assert response.status_code == 400


@pytest.mark.parametrize("extra", [
    {"request": ""},
    {"request": []},
    {"request": "a" * (MAX_REQUEST_CHARS + 1)},
    {"provider": "unknown"},
    {"provider": {}},
    {"provider": ""},
    {"provider": "openai", "model": "ki-one"},
    {"model": []},
    {"model": ""},
    {"change_indices": "1,3"},
    {"change_indices": [0]},
    {"change_indices": [-1]},
    {"change_indices": [True]},
    {"change_indices": [1.0]},
    {"change_indices": [1, 1]},
    {"change_indices": [1, "3"]},
    {"change_indices": list(range(1, 1002))},
    {"change_list_uri": []},
    {"change_list_uri": " "},
    {"change_list_uri": "u" * 2049},
])
def test_invalid_requests_do_not_reach_service(collaborators, extra):
    response = collaborators.client.post("/analyze", json={"request": "Analyze changes", **extra})
    assert response.status_code == 400
    assert collaborators.service.calls == []


def test_missing_provider_key_is_service_unavailable_without_model_call(tmp_path):
    settings = Settings.from_env(tmp_path, environ={})
    service = FakeService()
    app = create_app(settings, service=service, registry=FakeRegistry(settings), graph_client=FakeGraph())
    response = app.test_client().post("/analyze", json={"request": "Analyze changes"})
    assert response.status_code == 503
    assert "KICONNECT_API_KEY is not configured" in response.get_json()["error"]
    assert service.calls == []


def test_change_list_uri_is_forwarded_only_when_supplied(collaborators):
    response = collaborators.client.post("/analyze", json={"request": "Analyze changes", "change_indices": [1], "change_list_uri": " urn:list "})
    assert response.status_code == 200
    assert collaborators.service.calls[0]["change_list_uri"] == "urn:list"


@pytest.mark.parametrize("failure,status", [
    (ValueError("private-synthetic-diagnostic"), 400),
    (ProviderError("private-synthetic-diagnostic"), 503),
    (RuntimeError("private-synthetic-diagnostic"), 503),
    (GraphQueryError("private-synthetic-diagnostic"), 502),
    (OSError("private-synthetic-diagnostic"), 502),
    (RateLimitError("private-synthetic-diagnostic"), 429),
    (QuotaExceededError("private-synthetic-diagnostic"), 429),
])
def test_service_exceptions_never_echo_diagnostics(collaborators, failure, status):
    collaborators.service.failure = failure
    response = collaborators.client.post("/analyze", json={"request": "Analyze changes"})
    assert response.status_code == status
    assert response.get_json()["success"] is False
    assert "private-synthetic-diagnostic" not in response.get_data(as_text=True)


def test_early_budget_exhaustion_is_explicit_and_sanitized(collaborators):
    from llm4cia.agents import AgentBudgetExceededError
    collaborators.service.failure = AgentBudgetExceededError('private-synthetic-diagnostic')
    response = collaborators.client.post('/analyze',json={'request':'Analyze changes'})
    assert response.status_code == 422
    assert response.get_json()['error_type'] == 'analysis_budget'
    assert 'private-synthetic-diagnostic' not in response.get_data(as_text=True)


def test_provider_aware_model_status_and_sanitized_failures(collaborators):
    response = collaborators.client.get("/model-status?provider=kiconnect&model=ki-two")
    assert response.status_code == 200
    assert response.get_json()["provider"] == "kiconnect"
    assert collaborators.registry.calls == [("kiconnect", "ki-two")]
    collaborators.registry.online = False
    response = collaborators.client.get("/model-status?provider=openai&model=openai-one")
    assert response.status_code == 503
    assert "private-synthetic-diagnostic" not in response.get_data(as_text=True)
    assert collaborators.client.get("/model-status?provider=openai&model=ki-one").status_code == 400


def test_graph_status_success_and_sanitized_failure(collaborators):
    assert collaborators.client.get("/graphdb-status").status_code == 200
    collaborators.graph.failure = OSError("private-synthetic-diagnostic")
    response = collaborators.client.get("/graphdb-status")
    assert response.status_code == 503
    assert response.get_json()["online"] is False
    assert "private-synthetic-diagnostic" not in response.get_data(as_text=True)


def test_changes_catalog_excludes_verbose_facts_and_needs_no_model(collaborators, monkeypatch):
    import llm4cia.web

    class FakeRepository:
        def __init__(self, graph):
            assert graph is collaborators.graph

        def list_records(self, list_uri=None):
            assert list_uri == "urn:list"
            return [{"number": 3, "index": 2, "uri": "urn:record:3", "list_uri": "urn:list", "type": "PATCH", "target_uris": ["urn:tank"], "warnings": [], "facts": [{"verbose": True}]}]

    monkeypatch.setattr(llm4cia.web, "AASChangeRepository", FakeRepository)
    response = collaborators.client.get("/changes?list_uri=urn:list")
    assert response.status_code == 200
    catalog = response.get_json()
    assert catalog["records"][0]["number"] == 3
    assert "facts" not in catalog["records"][0]
    assert collaborators.service.calls == []


def test_legacy_launcher_import_and_function_delegate_without_network(monkeypatch):
    import llm4cia.web

    service = FakeService()
    fake_app = SimpleNamespace(extensions={"llm4cia": {"service": service}})
    monkeypatch.setattr(llm4cia.web, "create_app", lambda: fake_app)
    source = Path(__file__).resolve().parent.parent / "LLM4CIAN.py"
    spec = importlib.util.spec_from_file_location("llm4cia_legacy_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.app is fake_app
    result = module.run_llm4cia("Analyze changes", "openai-two", provider="openai", change_indices=[2])
    assert result["success"] is True
    assert service.calls == [{"user_request": "Analyze changes", "model": "openai-two", "provider": "openai", "change_indices": [2]}]
