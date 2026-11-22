"""Budget-guarded synchronous inference for the architecture benchmark."""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

from llm4cia.config import ConfigurationError, Settings
from llm4cia.providers import ProviderError
from scripts.evaluation_budget import BudgetLedger, BudgetTransport, EvaluationBudgetError, MODEL, httpx, usd


BASE_URL = "https://api.openai.com/v1"
MAX_OUTPUT_TOKENS = 1400
REASONING_EFFORT = "low"
SUMMARY_FIELDS = (
    "cap_usd", "remaining_usd", "committed_or_reserved_usd", "bound_violation",
    "halted_for_unknown_or_pending_usage", "pricing_source", "pricing_checked",
)


class _ExistingBudgetLedger(BudgetLedger):
    def _read(self) -> dict[str, Any]:
        if not self.path.is_file():
            raise EvaluationBudgetError("The existing shared evaluation budget ledger is required for live runs.")
        return super()._read()


class LiveProvider:
    """Use the repository's OpenAI settings and the prior evaluation ledger."""

    def __init__(self, root: Path, *, cap_usd: int = 10) -> None:
        self._ledger = _ExistingBudgetLedger(Path(root) / "tmp" / "scenario-evaluation" / "budget.json", cap_usd=cap_usd)
        try:
            self._settings = Settings.from_env(root)
        except ConfigurationError:
            raise ProviderError("Could not load the repository's AI provider settings.") from None
        provider = self._settings.providers["openai"]
        if provider.base_url != BASE_URL:
            raise ProviderError("The priced benchmark requires the official OpenAI API endpoint.")
        if not provider.api_key:
            raise ProviderError("OPENAI_API_KEY is required for live benchmark inference.")

    def state(self) -> dict[str, Any]:
        state = self._ledger.report()
        return {field: state[field] for field in SUMMARY_FIELDS} | {"request_count": len(state["requests"])}

    @contextmanager
    def session(self, case_id: str, identity: str):
        if any(row.get("run_identity") == identity for row in self._ledger.report()["requests"]):
            raise EvaluationBudgetError("This benchmark run identity already has recorded inference requests.")
        transport = BudgetTransport(self._ledger, case_id, identity, MAX_OUTPUT_TOKENS)
        with httpx.Client(
            transport=transport,
            follow_redirects=False,
            timeout=self._settings.llm_timeout,
            headers={"Authorization": f"Bearer {self._settings.providers['openai'].api_key}"},
        ) as client:
            yield _LiveSession(client, self._ledger, case_id, identity)


class _LiveSession:
    def __init__(self, client: httpx.Client, ledger: BudgetLedger, case_id: str, identity: str) -> None:
        self._client = client
        self._ledger = ledger
        self._case_id = case_id
        self._identity = identity
        self._reasoning_tokens: list[int] = []
        self._cached_input_tokens: list[int] = []

    def ask(
        self, instructions: str, input_data: dict[str, Any], schema: dict[str, Any], schema_name: str,
    ) -> dict[str, Any]:
        try:
            response = self._client.post(f"{BASE_URL}/responses", json={
                "model": MODEL,
                "instructions": instructions,
                "input": json.dumps(input_data, ensure_ascii=False, sort_keys=True, allow_nan=False),
                "text": {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": True}},
                "reasoning": {"effort": REASONING_EFFORT},
                "max_output_tokens": MAX_OUTPUT_TOKENS,
                "service_tier": "default",
                "truncation": "disabled",
                "store": False,
            })
        except (httpx.HTTPError, ValueError):
            # HTTP errors and provider response bodies can carry sensitive information.
            raise ProviderError("The benchmark Responses request failed to return readable JSON.") from None
        if not response.is_success:
            raise ProviderError(f"OpenAI Responses returned HTTP {response.status_code}.")
        body = response.json()
        if not isinstance(body, dict):
            raise ProviderError("OpenAI Responses returned an invalid response envelope.")
        self._read_token_detail(body, "output_tokens_details", "reasoning_tokens", self._reasoning_tokens)
        self._read_token_detail(body, "input_tokens_details", "cached_tokens", self._cached_input_tokens)
        if body.get("status") == "incomplete":
            details = body.get("incomplete_details")
            if isinstance(details, dict) and details.get("reason") == "max_output_tokens":
                raise ProviderError("OpenAI Responses reached the configured output-token limit.")
            raise ProviderError("OpenAI Responses marked the benchmark request incomplete.")
        if body.get("status") != "completed":
            raise ProviderError("OpenAI Responses did not complete the benchmark request.")
        return self._parse_answer(body)

    @staticmethod
    def _read_token_detail(body: dict[str, Any], group: str, detail: str, totals: list[int]) -> None:
        usage = body.get("usage")
        breakdown = usage.get(group) if isinstance(usage, dict) else None
        count = breakdown.get(detail) if isinstance(breakdown, dict) else None
        if type(count) is int and count >= 0:
            totals.append(count)

    @staticmethod
    def _parse_answer(body: dict[str, Any]) -> dict[str, Any]:
        output = body.get("output")
        if not isinstance(output, list):
            raise ProviderError("OpenAI Responses did not return an output list.")
        texts = []
        for message in output:
            if not isinstance(message, dict) or message.get("type") != "message" or message.get("role") != "assistant":
                continue
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for item in content:
                if isinstance(item, dict) and item.get("type") == "output_text" and isinstance(item.get("text"), str):
                    texts.append(item["text"])
        if len(texts) != 1:
            raise ProviderError("OpenAI Responses did not return a single structured answer.")
        try:
            answer = json.loads(texts[0])
        except ValueError:
            raise ProviderError("OpenAI Responses returned a malformed structured answer.") from None
        if not isinstance(answer, dict):
            raise ProviderError("OpenAI Responses did not return a structured answer object.")
        return answer

    def usage(self) -> dict[str, int | float | None]:
        rows = [
            row for row in self._ledger.report()["requests"]
            if row.get("case_id") == self._case_id and row.get("run_identity") == self._identity
        ]
        requests = len(rows)
        complete = all(row["usage"] is not None for row in rows)
        return {
            "requests": requests,
            "input_tokens": sum(row["usage"]["input_tokens"] for row in rows) if complete else None,
            "output_tokens": sum(row["usage"]["output_tokens"] for row in rows) if complete else None,
            "reasoning_tokens": sum(self._reasoning_tokens) if len(self._reasoning_tokens) == requests else None,
            "cached_input_tokens": sum(self._cached_input_tokens) if len(self._cached_input_tokens) == requests else None,
            "cost_upper_bound_usd": float(usd(sum(row["charged_nanodollars"] for row in rows))),
        }
