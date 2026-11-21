"""Flask adapters for the CIA service and provider-aware browser interface."""

from __future__ import annotations

from typing import Any

from flask import Flask, jsonify, render_template, request

from ..agents import AgentBudgetExceededError, QuotaExceededError, RateLimitError
from ..changes import AASChangeRepository
from ..config import Settings
from ..graph import GraphDBClient, GraphQueryError, RDFLibGraphClient
from ..providers import ModelProviderRegistry, ProviderError


MAX_REQUEST_CHARS = 20_000
MAX_CHANGE_RECORDS = 1_000
PROVIDER_LABELS = {"kiconnect": "KI:connect", "openai": "OpenAI"}


def _provider_metadata(settings: Settings) -> dict[str, dict[str, Any]]:
    return {
        name: {
            "name": name,
            "label": PROVIDER_LABELS.get(name, name),
            "models": list(provider.models),
            "default_model": provider.default_model,
            "configured": bool(provider.api_key),
        }
        for name, provider in settings.providers.items()
    }


def _change_indices(value: Any) -> list[int] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > MAX_CHANGE_RECORDS:
        raise ValueError("change_indices must be a list of at most 1000 positive change record numbers.")
    if any(isinstance(index, bool) or not isinstance(index, int) or index <= 0 for index in value):
        raise ValueError("Change record numbers must be positive integers.")
    if len(set(value)) != len(value):
        raise ValueError("Each change record number must appear only once.")
    return value or None


def create_app(settings=None, service=None, registry=None, graph_client=None) -> Flask:
    settings = settings if settings is not None else Settings.from_env()
    registry = registry if registry is not None else ModelProviderRegistry(settings)
    if graph_client is None:
        graph_client = (
            RDFLibGraphClient.from_files(settings.graph_files)
            if settings.graph_files
            else GraphDBClient(settings.graphdb_endpoint, settings.graphdb_timeout)
        )
    if service is None:
        from ..service import CIAService

        service = CIAService(settings, registry, graph_client)

    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = 1_000_000
    app.extensions["llm4cia"] = {
        "settings": settings,
        "registry": registry,
        "graph_client": graph_client,
        "service": service,
    }

    def error(message: str, status: int):
        return jsonify({"success": False, "error": message}), status

    @app.get("/")
    def index():
        providers = _provider_metadata(settings)
        selected = settings.providers[settings.default_provider]
        return render_template(
            "index.html",
            providers=providers,
            default_provider=settings.default_provider,
            models=selected.models,
            default_model=selected.default_model,
            show_evidence_details=settings.show_evidence_details,
            ui_config={
                "providers": providers, "default_provider": settings.default_provider,
                "show_evidence_details": settings.show_evidence_details,
            },
        )

    @app.get("/providers")
    def providers():
        return jsonify({"default_provider": settings.default_provider, "providers": _provider_metadata(settings)})

    @app.get("/health")
    def health():
        selected = settings.providers[settings.default_provider]
        return jsonify({
            "status": "running",
            "architecture": "langchain-subagents-iterative-cia",
            "graphdb": settings.graphdb_endpoint,
            "graph_backend": "rdflib" if settings.graph_files else "graphdb",
            "kiconnect_base_url": settings.providers["kiconnect"].base_url if "kiconnect" in settings.providers else None,
            "provider": settings.default_provider,
            "default_provider": settings.default_provider,
            "models": list(selected.models),
            "providers": _provider_metadata(settings),
            "max_cia_iterations": settings.max_cia_iterations,
            "agents": ["orchestrator", "sparql_query_agent", "change_impact_agent"],
        })

    @app.get("/changes")
    def changes():
        try:
            records = AASChangeRepository(graph_client).list_records(request.args.get("list_uri"))
            fields = ("number", "index", "uri", "list_uri", "type", "target_uris", "warnings")
            catalog = [{key: record[key] for key in fields if key in record} for record in records]
            return jsonify({"records": catalog, "numbering": "Number N identifies explicit AAS list index N-1."})
        except ValueError:
            return error("Change records could not be identified unambiguously. Check list metadata and the selected list URI.", 400)
        except Exception:
            return error("Change records are unavailable. Check GraphDB or the configured local Turtle files.", 503)

    @app.get("/graphdb-status")
    def graphdb_status():
        try:
            raw = graph_client.status()
            status = {key: raw[key] for key in ("online", "status", "backend", "endpoint", "triple_count", "responded") if key in raw}
            status.setdefault("online", False)
            status.setdefault("status", "online" if status["online"] else "offline")
            if not status["online"]:
                status["error"] = "Knowledge graph unavailable. Check GraphDB or the configured local Turtle files."
            return jsonify(status), 200 if status["online"] else 503
        except Exception:
            return jsonify({"online": False, "status": "offline", "error": "Knowledge graph unavailable. Check GraphDB or the configured local Turtle files."}), 503

    @app.get("/model-status")
    def model_status():
        provider = request.args.get("provider")
        model = request.args.get("model")
        try:
            selected, model_name = registry.resolve(provider, model)
        except (ValueError, TypeError, AttributeError):
            return jsonify({"online": False, "status": "offline", "error": "Unknown AI provider or model."}), 400
        try:
            raw = registry.status(selected.name, model_name)
            status = {
                "online": bool(raw.get("online")),
                "status": "online" if raw.get("online") else "offline",
                "provider": selected.name,
                "model": model_name,
                "endpoint": selected.base_url,
                "available": bool(raw.get("available")),
                "configured": bool(selected.api_key),
            }
            if not status["online"]:
                status["error"] = (
                    f"{selected.name.upper()}_API_KEY is not configured."
                    if not selected.api_key
                    else "Selected model unavailable. Check provider access, configuration, and model availability."
                )
            return jsonify(status), 200 if status["online"] else 503
        except Exception:
            return jsonify({"online": False, "status": "offline", "provider": selected.name, "model": model_name, "error": "Model status unavailable. Check provider configuration and connectivity."}), 503

    @app.post("/analyze")
    def analyze():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object containing an analysis request.", 400)
        prompt = data.get("request", data.get("user_request"))
        if not isinstance(prompt, str) or not prompt.strip():
            return error("Enter a non-empty analysis request.", 400)
        prompt = prompt.strip()
        if len(prompt) > MAX_REQUEST_CHARS:
            return error("Analysis request must be at most 20000 characters.", 400)
        provider = data.get("provider")
        model = data.get("model")
        if provider is not None and (not isinstance(provider, str) or not provider.strip()):
            return error("Select a valid AI provider.", 400)
        if model is not None and (not isinstance(model, str) or not model.strip()):
            return error("Select a valid AI model.", 400)
        try:
            selected, model_name = registry.resolve(provider, model)
        except (ValueError, TypeError, AttributeError):
            return error("Unknown AI provider or model for the selected provider.", 400)
        try:
            indices = _change_indices(data.get("change_indices"))
        except ValueError as exc:
            return error(str(exc), 400)
        change_list_uri = data.get("change_list_uri")
        if change_list_uri is not None:
            if not isinstance(change_list_uri, str) or not change_list_uri.strip() or len(change_list_uri) > 2048:
                return error("change_list_uri must be a non-empty URI string of at most 2048 characters.", 400)
            change_list_uri = change_list_uri.strip()
        if not selected.api_key:
            return error(f"{selected.name.upper()}_API_KEY is not configured.", 503)
        try:
            arguments = {
                "user_request": prompt, "model": model_name, "provider": selected.name,
                "change_indices": indices, "include_evidence_details": settings.show_evidence_details,
            }
            if change_list_uri is not None:
                arguments["change_list_uri"] = change_list_uri
            result = service.analyze(**arguments)
            if not isinstance(result, dict):
                return error("Analysis service returned an invalid response.", 502)
            payload = {**result, "provider": selected.name, "model": model_name}
            payload.setdefault("success", True)
            payload.setdefault("change_indices", indices or [])
            return jsonify(payload)
        except AgentBudgetExceededError:
            return jsonify({"success": False, "error": "The inference budget was reached before change selection could finish. Narrow the request or adjust MAX_MODEL_CALLS/MAX_OUTPUT_TOKENS.", "error_type": "analysis_budget"}), 422
        except (RateLimitError, QuotaExceededError):
            return jsonify({"success": False, "error": "The selected provider's rate or quota limit was reached. Retry later or select another provider.", "error_type": "rate_limit"}), 429
        except ProviderError:
            return error("The selected model could not be initialized. Check provider configuration and API access.", 503)
        except GraphQueryError:
            return error("Knowledge graph query failed. Check GraphDB or the configured local Turtle files.", 502)
        except ValueError:
            return error("The request could not be validated. Check the prompt and change record numbers.", 400)
        except RuntimeError:
            return error("Analysis is temporarily unavailable. Check provider access, quota, and graph connectivity.", 503)
        except Exception:
            return error("Analysis failed in a backend service. Check provider and graph connectivity.", 502)

    @app.errorhandler(413)
    def request_too_large(_exception):
        return error("Request body is too large.", 413)

    return app
