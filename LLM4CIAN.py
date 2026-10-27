"""Compatible entry point for the modular LLM4CIA application."""

from __future__ import annotations

from llm4cia.web import create_app


app = create_app()


def run_llm4cia(
    user_request: str,
    selected_model: str | None = None,
    provider: str | None = None,
    change_indices: list[int] | None = None,
    change_list_uri: str | None = None,
) -> dict:
    """Keep the original function entry point for scripts and notebooks."""
    service = app.extensions["llm4cia"]["service"]
    arguments = {"user_request": user_request, "model": selected_model, "provider": provider, "change_indices": change_indices}
    if change_list_uri is not None:
        arguments["change_list_uri"] = change_list_uri
    return service.analyze(**arguments)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=1992, debug=False)
