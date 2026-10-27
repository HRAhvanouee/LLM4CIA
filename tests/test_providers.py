"""Provider isolation tests; never use credentials or real provider requests."""

from dataclasses import replace

import pytest

from llm4cia.config import Settings
from llm4cia.providers import ModelProviderRegistry, ProviderError


@pytest.fixture
def settings(tmp_path):
    return Settings.from_env(tmp_path, environ={
        "KICONNECT_API_KEY": "synthetic-ki-test-secret",
        "KICONNECT_MODELS": "ki-one,ki-two",
        "OPENAI_API_KEY": "synthetic-openai-test-secret",
        "OPENAI_MODELS": "openai-one,openai-two",
        "LLM_TIMEOUT": "45",
    })


@pytest.mark.parametrize("provider,model", [("kiconnect", "ki-two"), ("openai", "openai-two")])
def test_model_factory_receives_only_selected_provider_settings(settings, provider, model):
    calls = []
    sentinel = object()

    def factory(**kwargs):
        calls.append(kwargs)
        return sentinel

    registry = ModelProviderRegistry(settings, model_factory=factory)
    assert registry.create_model(provider, model) is sentinel
    assert calls == [{
        "model": model,
        "api_key": settings.providers[provider].api_key,
        "base_url": settings.providers[provider].base_url,
        "timeout": 45,
        "max_tokens": 8000,
        "max_retries": 0,
        **({"use_responses_api": True, "output_version": "responses/v1"} if provider == "openai" else {}),
    }]
    assert "temperature" not in calls[0]


def test_default_selection_does_not_leak_model_between_providers(settings):
    registry = ModelProviderRegistry(settings)
    assert registry.get().name == "kiconnect"
    provider, model = registry.resolve("openai")
    assert provider.name == "openai"
    assert model == "openai-one"
    registry = ModelProviderRegistry(replace(settings, default_provider="openai"))
    assert registry.resolve()[0].name == "openai"


@pytest.mark.parametrize("provider,model", [("unknown", None), ("openai", "ki-one"), ("kiconnect", "openai-one"), ("openai", ""), (1, None), ("openai", [])])
def test_unknown_provider_and_cross_provider_models_fail_before_factory(settings, provider, model):
    def factory(**kwargs):
        pytest.fail("Invalid selection reached the factory")

    registry = ModelProviderRegistry(settings, model_factory=factory)
    with pytest.raises(ValueError):
        registry.create_model(provider, model)


def test_missing_key_fails_before_factory(settings):
    unconfigured = replace(settings.providers["openai"], api_key="")
    settings = replace(settings, providers={**settings.providers, "openai": unconfigured})
    registry = ModelProviderRegistry(settings, model_factory=lambda **kwargs: pytest.fail("Missing key reached factory"))
    with pytest.raises(ProviderError, match="OPENAI_API_KEY is not configured"):
        registry.create_model("openai")


def test_factory_error_does_not_expose_constructor_secrets(settings):
    def factory(**kwargs):
        raise RuntimeError(f"Failed with credential {kwargs['api_key']}")

    with pytest.raises(ProviderError) as caught:
        ModelProviderRegistry(settings, model_factory=factory).create_model("openai")
    assert settings.providers["openai"].api_key not in str(caught.value)
    assert caught.value.__suppress_context__


class Response:
    def __init__(self, payload=None, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.closed = False

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload

    def close(self):
        self.closed = True


@pytest.mark.parametrize("provider,model", [("kiconnect", "ki-one"), ("openai", "openai-two")])
def test_status_checks_models_with_selected_auth_and_bounded_timeout(settings, provider, model):
    calls = []
    response = Response({"data": [{"id": model}]})

    def get(url, **kwargs):
        calls.append((url, kwargs))
        return response

    status = ModelProviderRegistry(settings, http_get=get).status(provider, model)
    assert status["online"] is True
    assert status["available"] is True
    assert status["http_status"] == 200
    assert status["provider"] == provider
    assert calls == [(f"{settings.providers[provider].base_url}/models", {
        "headers": {"Authorization": f"Bearer {settings.providers[provider].api_key}"},
        "timeout": 4,
        "allow_redirects": False,
    })]
    assert response.closed
    assert settings.providers[provider].api_key not in repr(status)


@pytest.mark.parametrize("response", [
    Response({"data": []}),
    Response({"data": [{"id": "other-model"}]}),
    Response({"data": "invalid"}),
    Response({"error": "synthetic-openai-test-secret"}, 401),
    Response(ValueError("synthetic-openai-test-secret")),
    Response({"data": [{"id": "openai-one"}]}, 302),
])
def test_bad_model_listing_is_offline_and_secrets_are_not_echoed(settings, response):
    status = ModelProviderRegistry(settings, http_get=lambda *args, **kwargs: response).status("openai")
    assert status["online"] is False
    assert status["http_status"] == 503
    assert status["available"] is False
    assert settings.providers["openai"].api_key not in repr(status)
    assert response.closed


def test_status_network_error_is_safe(settings):
    def get(*args, **kwargs):
        raise OSError(f"Connection failed: {kwargs['headers']['Authorization']}")

    status = ModelProviderRegistry(settings, http_get=get).status("openai")
    assert status["http_status"] == 503
    assert settings.providers["openai"].api_key not in repr(status)


def test_status_missing_key_and_invalid_selection_make_no_requests(settings):
    settings = replace(settings, providers={**settings.providers, "openai": replace(settings.providers["openai"], api_key="")})
    registry = ModelProviderRegistry(settings, http_get=lambda *args, **kwargs: pytest.fail("Invalid/unconfigured selection made a request"))
    assert registry.status("openai")["http_status"] == 503
    assert registry.status("unknown")["http_status"] == 400
    assert registry.status("kiconnect", "openai-one")["http_status"] == 400


def test_list_shaped_ki_model_response_is_supported(settings):
    registry = ModelProviderRegistry(settings, http_get=lambda *args, **kwargs: Response([{"id": "ki-one"}]))
    assert registry.status("kiconnect")["online"] is True
