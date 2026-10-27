"""Model selection and provider access with no credentials in public errors."""

from __future__ import annotations

from typing import Any, Callable

from .config import ProviderSettings, Settings


class ProviderError(RuntimeError):
    """An inference provider cannot be used with the supplied configuration."""


def _chat_model(**kwargs: Any) -> Any:
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(**kwargs)


def _http_get(*args: Any, **kwargs: Any) -> Any:
    import requests

    return requests.get(*args, **kwargs)


class ModelProviderRegistry:
    def __init__(
        self,
        settings: Settings,
        model_factory: Callable[..., Any] | None = None,
        http_get: Callable[..., Any] | None = None,
    ) -> None:
        self.settings = settings
        self._model_factory = model_factory or _chat_model
        self._http_get = http_get or _http_get

    def get(self, provider: str | None = None) -> ProviderSettings:
        if provider is not None and not isinstance(provider, str):
            raise ValueError("Unknown AI provider.")
        name = self.settings.default_provider if provider is None else provider.strip().lower()
        if name not in self.settings.providers:
            raise ValueError("Unknown AI provider.")
        return self.settings.providers[name]

    def resolve(
        self,
        provider: str | None = None,
        model: str | None = None,
    ) -> tuple[ProviderSettings, str]:
        selected = self.get(provider)
        if model is not None and not isinstance(model, str):
            raise ValueError("Unknown AI model for the selected provider.")
        model_name = selected.default_model if model is None else model.strip()
        if model_name not in selected.models:
            raise ValueError("Unknown AI model for the selected provider.")
        return selected, model_name

    def create_model(self, provider: str | None = None, model: str | None = None) -> Any:
        selected, model_name = self.resolve(provider, model)
        if not selected.api_key:
            raise ProviderError(f"{selected.name.upper()}_API_KEY is not configured.")
        transport = {"use_responses_api": True, "output_version": "responses/v1"} if selected.name == "openai" else {}
        try:
            return self._model_factory(
                model=model_name,
                api_key=selected.api_key,
                base_url=selected.base_url,
                timeout=self.settings.llm_timeout,
                max_tokens=self.settings.max_output_tokens,
                max_retries=0,
                **transport,
            )
        except Exception:
            # SDK validation errors can include constructor inputs and headers.
            raise ProviderError("Could not initialize the selected AI model.") from None

    def status(self, provider: str | None = None, model: str | None = None) -> dict[str, Any]:
        """Check the selected model's listing, without making a completion call.

        ``online`` means the configured model appears in a successful /models
        response. It does not certify quota or tool-calling support. ``http_status``
        is intended for the web adapter and can be removed before serialization.
        """
        try:
            selected, model_name = self.resolve(provider, model)
        except (ValueError, AttributeError):
            return {
                "online": False,
                "status": "offline",
                "available": False,
                "error": "Unknown AI provider or model.",
                "http_status": 400,
            }
        result: dict[str, Any] = {
            "online": False,
            "status": "offline",
            "provider": selected.name,
            "model": model_name,
            "endpoint": selected.base_url,
            "available": False,
            "configured": bool(selected.api_key),
            "http_status": 503,
        }
        if not selected.api_key:
            return {**result, "error": f"{selected.name.upper()}_API_KEY is not configured."}

        response = None
        try:
            response = self._http_get(
                f"{selected.base_url}/models",
                headers={"Authorization": f"Bearer {selected.api_key}"},
                timeout=4,
                allow_redirects=False,
            )
            status_code = response.status_code
            if not isinstance(status_code, int) or status_code != 200:
                return {**result, "error": "Inference service did not return a successful model listing."}
            payload = response.json()
            items = payload.get("data") if isinstance(payload, dict) else payload
            if not isinstance(items, list):
                return {**result, "error": "Inference service returned an invalid model listing."}
            model_ids = {item.get("id") for item in items if isinstance(item, dict) and isinstance(item.get("id"), str)}
            if model_name not in model_ids:
                return {**result, "error": "Selected model is not reported by the inference service."}
            return {**result, "online": True, "status": "online", "available": True, "http_status": 200}
        except Exception:
            return {**result, "error": "Could not retrieve the inference service model listing."}
        finally:
            if response is not None:
                try:
                    response.close()
                except Exception:
                    pass
