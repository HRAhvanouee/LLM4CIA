"""Configuration tests use temporary files and synthetic credential values."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from llm4cia.config import (
    ConfigurationError,
    KICONNECT_DEFAULT_MODEL,
    KICONNECT_MODELS,
    ProviderSettings,
    Settings,
)


def test_default_settings_preserve_ki_models_and_allow_unconfigured_startup(tmp_path):
    settings = Settings.from_env(tmp_path, environ={})
    assert settings.default_provider == "kiconnect"
    assert settings.providers["kiconnect"].models == KICONNECT_MODELS
    assert settings.providers["kiconnect"].default_model == KICONNECT_DEFAULT_MODEL
    assert settings.providers["openai"].default_model == "gpt-6-sol"
    assert all(not provider.api_key for provider in settings.providers.values())
    assert settings.graph_files == ()
    assert settings.max_query_attempts == 3
    assert settings.max_agent_steps == 12
    assert settings.show_evidence_details is False


def test_env_file_precedence_without_process_mutation(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("OPENAI_API_KEY=base-test-secret\nLLM_TIMEOUT=11\nMAX_CIA_ITERATIONS=4\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("OPENAI_API_KEY=local-test-secret\nLLM_TIMEOUT=21\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "process-test-secret")
    monkeypatch.setenv("LLM_TIMEOUT", "31")
    local = Settings.from_env(tmp_path, environ={})
    process = Settings.from_env(tmp_path)
    assert local.providers["openai"].api_key == "local-test-secret"
    assert local.llm_timeout == 21
    assert local.max_cia_iterations == 4
    assert process.providers["openai"].api_key == "process-test-secret"
    assert process.llm_timeout == 31
    assert __import__("os").environ["OPENAI_API_KEY"] == "process-test-secret"


def test_explicit_environ_overrides_local_file(tmp_path):
    (tmp_path / ".env.local").write_text("DEFAULT_PROVIDER=kiconnect\nOPENAI_API_KEY=file-test-secret\nSHOW_EVIDENCE_DETAILS=true\n", encoding="utf-8")
    assert Settings.from_env(tmp_path, environ={}).show_evidence_details is True
    settings = Settings.from_env(tmp_path, environ={
        "DEFAULT_PROVIDER": "openai", "OPENAI_API_KEY": "env-test-secret", "SHOW_EVIDENCE_DETAILS": "false",
    })
    assert settings.default_provider == "openai"
    assert settings.providers["openai"].api_key == "env-test-secret"
    assert settings.show_evidence_details is False


def test_frozen_settings_and_secret_safe_repr(tmp_path):
    settings = Settings.from_env(tmp_path, environ={"OPENAI_API_KEY": "test-secret-never-in-repr"})
    assert "test-secret-never-in-repr" not in repr(settings)
    assert "test-secret-never-in-repr" not in repr(settings.providers["openai"])
    with pytest.raises(FrozenInstanceError):
        settings.llm_timeout = 5
    with pytest.raises(TypeError):
        settings.providers["extra"] = settings.providers["openai"]


@pytest.mark.parametrize(
    "name,value",
    [
        ("MAX_CIA_ITERATIONS", "0"),
        ("MAX_CIA_ITERATIONS", "not-a-number"),
        ("MAX_REPEAT_MISSING_TASK", "-1"),
        ("MAX_STAGNATION_ROUNDS", "1.5"),
        ("MAX_RESULT_ROWS", "0"),
        ("MAX_QUERY_ATTEMPTS", "0"),
        ("MAX_AGENT_STEPS", "0"),
        ("LLM_RETRIES", "-1"),
        ("LLM_TIMEOUT", "0"),
        ("GRAPHDB_TIMEOUT", "-1"),
        ("GRAPHDB_TIMEOUT", "nan"),
        ("LLM_TIMEOUT", "inf"),
    ],
)
def test_invalid_numbers_fail_before_app_start(tmp_path, name, value):
    with pytest.raises(ConfigurationError, match=name):
        Settings.from_env(tmp_path, environ={name: value})


def test_zero_llm_retries_is_supported(tmp_path):
    assert Settings.from_env(tmp_path, environ={"LLM_RETRIES": "0"}).llm_retries == 0


@pytest.mark.parametrize("name,value", [
    ("DEFAULT_PROVIDER", "unknown"),
    ("OPENAI_MODELS", ""),
    ("OPENAI_MODELS", "alpha,,beta"),
    ("KICONNECT_MODELS", "model with spaces"),
    ("OPENAI_BASE_URL", "file:///tmp/local"),
    ("OPENAI_BASE_URL", "https://user:test-secret@api.example/v1"),
    ("KICONNECT_BASE_URL", "https://api.example:bad/v1"),
    ("GRAPHDB_ENDPOINT", "http://localhost/query?token=test-secret"),
])
def test_malformed_provider_configuration_is_rejected_safely(tmp_path, name, value):
    with pytest.raises(ConfigurationError) as caught:
        Settings.from_env(tmp_path, environ={name: value})
    assert "test-secret" not in str(caught.value)


def test_model_lists_defaults_and_legacy_alias(tmp_path):
    settings = Settings.from_env(tmp_path, environ={
        "OPENAI_MODELS": "alpha,beta,alpha",
        "OPENAI_MODEL": "beta",
        "KICONNECT_MODELS": "ki-alpha,ki-beta",
        "DEFAULT_MODEL": "ki-beta",
    })
    assert settings.providers["openai"].models == ("alpha", "beta")
    assert settings.providers["openai"].default_model == "beta"
    assert settings.providers["kiconnect"].default_model == "ki-beta"
    assert Settings.from_env(tmp_path, environ={"OPENAI_MODELS": "alpha,beta"}).providers["openai"].default_model == "alpha"


def test_custom_default_model_alone_is_added_to_allowlist(tmp_path):
    settings = Settings.from_env(tmp_path, environ={"OPENAI_MODEL": "deployment-specific-model"})
    assert settings.providers["openai"].default_model == "deployment-specific-model"
    assert "deployment-specific-model" in settings.providers["openai"].models


def test_explicit_default_must_belong_to_explicit_models(tmp_path):
    with pytest.raises(ConfigurationError, match="OPENAI_MODEL"):
        Settings.from_env(tmp_path, environ={"OPENAI_MODELS": "alpha,beta", "OPENAI_MODEL": "gamma"})


def test_graph_files_resolve_from_project_root(tmp_path):
    absolute = tmp_path / "data" / "changes.ttl"
    settings = Settings.from_env(tmp_path, environ={"GRAPH_FILES": f"data/model.ttl,{absolute}"})
    assert settings.graph_files == ((tmp_path / "data/model.ttl").resolve(), absolute.resolve())
    with pytest.raises(ConfigurationError, match="GRAPH_FILES"):
        Settings.from_env(tmp_path, environ={"GRAPH_FILES": "model.ttl,,changes.ttl"})


def test_legacy_graph_paths_use_relocated_files_only_when_the_original_path_is_missing(tmp_path):
    rdf = tmp_path / "rdf"
    rdf.mkdir()
    for name in ("AML.ttl", "EC.ttl", "KG_links.ttl", "custom.ttl", "EC01.ttl", "EC02.ttl", "EC49.ttl"):
        (rdf / name).touch()
    (tmp_path / "AML.ttl").touch()
    legacy_scenarios = tmp_path / "RDF-based EC Senarios"
    legacy_scenarios.mkdir()
    (legacy_scenarios / "EC02.ttl").touch()
    (tmp_path / ".env").write_text(
        f"GRAPH_FILES=AML.ttl,EC.ttl,KG_links.ttl,custom.ttl,other/EC.ttl,{tmp_path / 'EC.ttl'},"
        "RDF-based EC Senarios/EC01.ttl,RDF-based EC Senarios/EC02.ttl,RDF-based EC Senarios/EC49.ttl\n",
        encoding="utf-8",
    )

    settings = Settings.from_env(tmp_path, environ={})

    assert settings.graph_files == (
        tmp_path / "AML.ttl", rdf / "EC.ttl", rdf / "KG_links.ttl", tmp_path / "custom.ttl",
        tmp_path / "other/EC.ttl", tmp_path / "EC.ttl",
        rdf / "EC01.ttl", legacy_scenarios / "EC02.ttl", legacy_scenarios / "EC49.ttl",
    )


def test_direct_dataclass_construction_validates_limits_and_mapping(tmp_path):
    settings = Settings.from_env(tmp_path, environ={})
    with pytest.raises(ConfigurationError):
        replace(settings, max_agent_steps=False)
    with pytest.raises(ConfigurationError):
        replace(settings, llm_timeout=float("nan"))
    with pytest.raises(ConfigurationError):
        replace(settings, providers={"wrong-name": settings.providers["openai"]})


def test_provider_url_normalization_and_immutable_model_tuple():
    provider = ProviderSettings("openai", "synthetic-test-secret", "https://api.example/v1/", ["alpha", "alpha"], "alpha")
    assert provider.base_url == "https://api.example/v1"
    assert provider.models == ("alpha",)


def test_cost_limits_load_without_switching_the_requested_model(tmp_path):
    settings = Settings.from_env(tmp_path, environ={
        'MAX_MODEL_CALLS':'7', 'MAX_OUTPUT_TOKENS':'4000', 'STANDARD_RETRIEVAL':'false',
        'ANALYSIS_CACHE_SIZE':'0', 'ANALYSIS_CACHE_TTL':'30',
    })
    assert (settings.max_model_calls, settings.max_output_tokens) == (7,4000)
    assert not settings.standard_retrieval and settings.analysis_cache_size == 0
    assert settings.analysis_cache_ttl == 30
    assert settings.providers['openai'].default_model == 'gpt-6-sol'


@pytest.mark.parametrize('name,value', [
    ('MAX_MODEL_CALLS','0'), ('MAX_OUTPUT_TOKENS','-1'), ('MAX_INPUT_CHARACTERS','0'), ('STANDARD_RETRIEVAL','maybe'),
    ('ANALYSIS_CACHE_SIZE','-1'), ('ANALYSIS_CACHE_TTL','nan'),
    ('SHOW_EVIDENCE_DETAILS', 'maybe'),
])
def test_invalid_cost_controls_rejected(tmp_path,name,value):
    with pytest.raises(ConfigurationError):
        Settings.from_env(tmp_path,environ={name:value})
