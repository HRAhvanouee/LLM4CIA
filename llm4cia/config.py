"""Typed project settings, loaded without mutating the process environment."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlparse

from dotenv import dotenv_values


KICONNECT_MODELS = (
    "mistralai-mistral-small-4-119b-2603",
    "qwen-qwen3-8-27b",
    "openai-gpt-oss-120b",
    "e5-mistral-7b-instruct",
    "text-embedding-3-small",
    "qwen-qwen3-embedding-8b",
    "its-sl-ai-gpt-6-luna",
    "its-sl-ai-gpt-6-sol",
)
KICONNECT_DEFAULT_MODEL = "its-sl-ai-gpt-6-sol"
# Configurable rather than inferred from an account's /models response.
OPENAI_MODELS = ("gpt-6-sol", "gpt-5.5", "gpt-5.4-mini")
OPENAI_DEFAULT_MODEL = "gpt-6-sol"
_LEGACY_GRAPH_FILES = frozenset({
    Path("AML.ttl"), Path("EC.ttl"), Path("KG_links.ttl"),
    *(Path("RDF-based EC Senarios") / f"EC{number:02d}.ttl" for number in range(1, 49)),
})


class ConfigurationError(ValueError):
    """A settings value is invalid; messages never include credential values."""


def _http_url(value: str, label: str) -> str:
    value = value.strip().rstrip("/")
    try:
        parsed = urlparse(value)
        valid = (
            parsed.scheme in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
            and not any(char.isspace() for char in value)
        )
        # Accessing port also validates malformed port strings.
        parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ConfigurationError(f"{label} must be an HTTP(S) URL without credentials, query, or fragment.")
    return value


@dataclass(frozen=True)
class ProviderSettings:
    name: str
    api_key: str = field(repr=False)
    base_url: str
    models: tuple[str, ...]
    default_model: str

    def __post_init__(self) -> None:
        name = self.name.strip().lower()
        if not name:
            raise ConfigurationError("A model provider name is required.")
        models = tuple(dict.fromkeys(model.strip() for model in self.models))
        if not models or any(not model or any(char.isspace() for char in model) for model in models):
            raise ConfigurationError(f"{name.upper()}_MODELS must contain non-empty model identifiers.")
        default_model = self.default_model.strip()
        if default_model not in models:
            raise ConfigurationError(f"{name.upper()}_MODEL must be included in {name.upper()}_MODELS.")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "api_key", self.api_key.strip())
        object.__setattr__(self, "base_url", _http_url(self.base_url, f"{name.upper()}_BASE_URL"))
        object.__setattr__(self, "models", models)
        object.__setattr__(self, "default_model", default_model)


def _integer(values: Mapping[str, str], name: str, default: int, minimum: int = 1) -> int:
    try:
        result = int(values.get(name, str(default)))
    except (TypeError, ValueError):
        raise ConfigurationError(f"{name} must be an integer greater than or equal to {minimum}.") from None
    if result < minimum:
        raise ConfigurationError(f"{name} must be an integer greater than or equal to {minimum}.")
    return result


def _timeout(values: Mapping[str, str], name: str, default: float) -> float:
    try:
        result = float(values.get(name, str(default)))
    except (TypeError, ValueError):
        raise ConfigurationError(f"{name} must be a positive finite number.") from None
    if not math.isfinite(result) or result <= 0:
        raise ConfigurationError(f"{name} must be a positive finite number.")
    return result


def _boolean(values: Mapping[str, str], name: str, default: bool) -> bool:
    value = values.get(name, str(default)).strip().lower()
    if value not in {"true", "false", "1", "0"}:
        raise ConfigurationError(f"{name} must be true or false.")
    return value in {"true", "1"}


def _graph_file_path(root: Path, value: str) -> Path:
    path = Path(value)
    configured = root / path
    # Existing .env files may still name the bundled graphs at their previous locations.
    if path in _LEGACY_GRAPH_FILES and not configured.exists():
        relocated = root / "rdf" / path.name
        if relocated.is_file():
            return relocated.resolve()
    return configured.resolve()


def _provider(
    values: Mapping[str, str],
    name: str,
    base_url: str,
    default_models: tuple[str, ...],
    default_model: str,
) -> ProviderSettings:
    prefix = name.upper()
    explicit_models = values.get(f"{prefix}_MODELS")
    explicit_default = values.get(f"{prefix}_MODEL")
    if name == "kiconnect" and explicit_default is None:
        explicit_default = values.get("DEFAULT_MODEL")
    if explicit_models is not None:
        models = tuple(item.strip() for item in explicit_models.split(","))
        chosen = explicit_default if explicit_default is not None else (default_model if default_model in models else models[0])
    else:
        chosen = explicit_default if explicit_default is not None else default_model
        models = default_models if chosen in default_models else (chosen, *default_models)
    return ProviderSettings(
        name=name,
        api_key=values.get(f"{prefix}_API_KEY", ""),
        base_url=values.get(f"{prefix}_BASE_URL", base_url),
        models=models,
        default_model=chosen,
    )


@dataclass(frozen=True)
class Settings:
    providers: Mapping[str, ProviderSettings]
    default_provider: str = "kiconnect"
    graphdb_endpoint: str = "http://localhost:7200/repositories/test"
    graphdb_timeout: float = 15
    max_cia_iterations: int = 3
    max_repeat_missing_task: int = 2
    max_stagnation_rounds: int = 2
    llm_timeout: float = 120
    llm_retries: int = 2
    max_result_rows: int = 50
    max_query_attempts: int = 3
    max_agent_steps: int = 12
    max_model_calls: int = 16
    max_output_tokens: int = 8000
    max_input_characters: int = 300000
    standard_retrieval: bool = True
    analysis_cache_size: int = 8
    analysis_cache_ttl: float = 900
    graph_files: tuple[Path, ...] = ()
    show_evidence_details: bool = False

    def __post_init__(self) -> None:
        providers = dict(self.providers)
        if not providers or any(name != provider.name for name, provider in providers.items()):
            raise ConfigurationError("Provider settings must be keyed by their provider name.")
        default_provider = self.default_provider.strip().lower()
        if default_provider not in providers:
            raise ConfigurationError("DEFAULT_PROVIDER must name a configured provider.")
        for name in (
            "max_cia_iterations", "max_repeat_missing_task", "max_stagnation_rounds",
            "max_result_rows", "max_query_attempts", "max_agent_steps", "max_model_calls", "max_output_tokens", "max_input_characters",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ConfigurationError(f"{name.upper()} must be a positive integer.")
        if isinstance(self.llm_retries, bool) or not isinstance(self.llm_retries, int) or self.llm_retries < 0:
            raise ConfigurationError("LLM_RETRIES must be a non-negative integer.")
        if not isinstance(self.standard_retrieval, bool):
            raise ConfigurationError("STANDARD_RETRIEVAL must be true or false.")
        if not isinstance(self.show_evidence_details, bool):
            raise ConfigurationError("SHOW_EVIDENCE_DETAILS must be true or false.")
        if isinstance(self.analysis_cache_size, bool) or not isinstance(self.analysis_cache_size, int) or self.analysis_cache_size < 0:
            raise ConfigurationError("ANALYSIS_CACHE_SIZE must be a non-negative integer.")
        for name in ("graphdb_timeout", "llm_timeout", "analysis_cache_ttl"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ConfigurationError(f"{name.upper()} must be a positive finite number.")
        object.__setattr__(self, "providers", MappingProxyType(providers))
        object.__setattr__(self, "default_provider", default_provider)
        object.__setattr__(self, "graphdb_endpoint", _http_url(self.graphdb_endpoint, "GRAPHDB_ENDPOINT"))
        object.__setattr__(self, "graph_files", tuple(Path(path) for path in self.graph_files))

    @classmethod
    def from_env(
        cls,
        root: Path | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> Settings:
        """Load .env < .env.local < OS environment, without setting os.environ.

        ``environ`` replaces the OS snapshot when supplied, so tests and callers
        can load a deterministic configuration. Values are literal dotenv values;
        implicit interpolation never consults unrelated process credentials.
        """
        root = Path(root).resolve() if root is not None else Path(__file__).resolve().parent.parent
        values: dict[str, str] = {}
        for filename in (".env", ".env.local"):
            path = root / filename
            if path.is_file():
                try:
                    parsed = dotenv_values(path, interpolate=False)
                except (OSError, UnicodeError):
                    raise ConfigurationError(f"Could not read {filename}.") from None
                values.update({key: value for key, value in parsed.items() if value is not None})
        values.update(dict(os.environ if environ is None else environ))

        graph_files_value = values.get("GRAPH_FILES", "").strip()
        graph_files: tuple[Path, ...] = ()
        if graph_files_value:
            separator = "," if "," in graph_files_value else os.pathsep
            paths = [item.strip() for item in graph_files_value.split(separator)]
            if any(not path for path in paths):
                raise ConfigurationError("GRAPH_FILES must contain non-empty paths.")
            graph_files = tuple(_graph_file_path(root, path) for path in paths)

        return cls(
            providers={
                "kiconnect": _provider(values, "kiconnect", "https://chat.kiconnect.nrw/api/v1", KICONNECT_MODELS, KICONNECT_DEFAULT_MODEL),
                "openai": _provider(values, "openai", "https://api.openai.com/v1", OPENAI_MODELS, OPENAI_DEFAULT_MODEL),
            },
            default_provider=values.get("DEFAULT_PROVIDER", values.get("LLM_PROVIDER", "kiconnect")),
            graphdb_endpoint=values.get("GRAPHDB_ENDPOINT", "http://localhost:7200/repositories/test"),
            graphdb_timeout=_timeout(values, "GRAPHDB_TIMEOUT", 15),
            max_cia_iterations=_integer(values, "MAX_CIA_ITERATIONS", 3),
            max_repeat_missing_task=_integer(values, "MAX_REPEAT_MISSING_TASK", 2),
            max_stagnation_rounds=_integer(values, "MAX_STAGNATION_ROUNDS", 2),
            llm_timeout=_timeout(values, "LLM_TIMEOUT", 120),
            llm_retries=_integer(values, "LLM_RETRIES", 2, minimum=0),
            max_result_rows=_integer(values, "MAX_RESULT_ROWS", 50),
            max_query_attempts=_integer(values, "MAX_QUERY_ATTEMPTS", 3),
            max_agent_steps=_integer(values, "MAX_AGENT_STEPS", 12),
            max_model_calls=_integer(values, "MAX_MODEL_CALLS", 16),
            max_output_tokens=_integer(values, "MAX_OUTPUT_TOKENS", 8000),
            max_input_characters=_integer(values, "MAX_INPUT_CHARACTERS", 300000),
            standard_retrieval=_boolean(values, "STANDARD_RETRIEVAL", True),
            analysis_cache_size=_integer(values, "ANALYSIS_CACHE_SIZE", 8, minimum=0),
            analysis_cache_ttl=_timeout(values, "ANALYSIS_CACHE_TTL", 900),
            graph_files=graph_files,
            show_evidence_details=_boolean(values, "SHOW_EVIDENCE_DETAILS", False),
        )
