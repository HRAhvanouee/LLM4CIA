"""Request-local model accounting and a guard before actual provider calls."""

from __future__ import annotations

import copy
import json
from threading import RLock
from typing import Any
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler


class AgentBudgetExceededError(RuntimeError):
    """The next model request would exceed this analysis's configured budget."""


TOKEN_FIELDS = (
    "input_tokens", "output_tokens", "total_tokens", "cached_input_tokens",
    "cache_write_tokens", "reasoning_tokens",
)


def message_characters(messages: Any) -> int:
    """Count Unicode characters in content and tool calls, without storing text.

    Strings count as code points; structured content/tool arguments count as
    compact Unicode JSON. This excludes tool schemas, transport formatting and
    hidden provider context, and is deliberately not a billed-token estimate.
    """
    if isinstance(messages, (list, tuple)):
        return sum(message_characters(message) for message in messages)
    if isinstance(messages, str):
        return len(messages)
    if isinstance(messages, dict):
        content = messages.get("content", "")
        tool_calls = messages.get("tool_calls")
    else:
        content = getattr(messages, "content", "")
        tool_calls = getattr(messages, "tool_calls", None)
    count = len(content) if isinstance(content, str) else len(json.dumps(content, ensure_ascii=False, separators=(",", ":"), default=str))
    if tool_calls:
        count += len(json.dumps(tool_calls, ensure_ascii=False, separators=(",", ":"), default=str))
    return count


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _first(*values: Any) -> int | None:
    return next((count for value in values if (count := _count(value)) is not None), None)


def _mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def normalize_usage(raw: Any) -> dict[str, int | None]:
    """Accept provider or LangChain usage without inventing missing counts.

    Reasoning and cache counts are subsets, not additional total/output tokens.
    Unknown details remain null, including when a provider reports no usage.
    """
    raw = _mapping(raw)
    inputs = _mapping(raw.get("input_tokens_details", raw.get("prompt_tokens_details")))
    outputs = _mapping(raw.get("output_tokens_details", raw.get("completion_tokens_details")))
    lc_inputs = _mapping(raw.get("input_token_details"))
    lc_outputs = _mapping(raw.get("output_token_details"))
    result = {
        "input_tokens": _first(raw.get("input_tokens"), raw.get("prompt_tokens")),
        "output_tokens": _first(raw.get("output_tokens"), raw.get("completion_tokens")),
        "total_tokens": _count(raw.get("total_tokens")),
        "cached_input_tokens": _first(inputs.get("cached_tokens"), lc_inputs.get("cache_read"), lc_inputs.get("priority_cache_read"), lc_inputs.get("flex_cache_read")),
        "cache_write_tokens": _first(inputs.get("cache_write_tokens"), lc_inputs.get("cache_creation"), lc_inputs.get("priority_cache_creation"), lc_inputs.get("flex_cache_creation")),
        "reasoning_tokens": _first(outputs.get("reasoning_tokens"), lc_outputs.get("reasoning"), lc_outputs.get("priority_reasoning"), lc_outputs.get("flex_reasoning")),
    }
    if result["total_tokens"] is None and result["input_tokens"] is not None and result["output_tokens"] is not None:
        result["total_tokens"] = result["input_tokens"] + result["output_tokens"]
    return result


def _message_usage(message: Any) -> Any:
    value = message.get("usage_metadata") if isinstance(message, dict) else getattr(message, "usage_metadata", None)
    if isinstance(value, dict) and value:
        return value
    metadata = message.get("response_metadata", {}) if isinstance(message, dict) else getattr(message, "response_metadata", {})
    metadata = _mapping(metadata)
    return metadata.get("token_usage", metadata.get("usage"))


def _result_usage(response: Any) -> dict[str, int | None]:
    # Provider aggregate wins over per-choice copies of the same aggregate.
    output = _mapping(getattr(response, "llm_output", None))
    raw = output.get("token_usage", output.get("usage"))
    if isinstance(raw, dict) and raw:
        return normalize_usage(raw)
    for generations in getattr(response, "generations", []) or []:
        for generation in generations:
            raw = _message_usage(getattr(generation, "message", None))
            if isinstance(raw, dict) and raw:
                return normalize_usage(raw)
    return normalize_usage(None)


def output_limit_reached(response: Any) -> bool:
    metadata = [_mapping(getattr(response, "llm_output", None))]
    for generations in getattr(response, "generations", []) or []:
        for generation in generations:
            metadata.append(_mapping(getattr(generation, "generation_info", None)))
            message = getattr(generation, "message", None)
            metadata.append(_mapping(getattr(message, "response_metadata", None)))
    return any(
        item.get("finish_reason") in {"length", "max_tokens", "max_output_tokens"}
        or _mapping(item.get("incomplete_details")).get("reason") in {"max_output_tokens", "max_tokens"}
        for item in metadata
    )


class UsageTracker:
    """Own only safe numeric accounting, never prompts, keys or SDK errors."""

    def __init__(self, max_calls: int, provider: str, model: str, max_input_characters: int = 300_000) -> None:
        if isinstance(max_calls, bool) or not isinstance(max_calls, int) or max_calls < 1:
            raise ValueError("max_calls must be a positive integer.")
        self.max_calls = max_calls
        if isinstance(max_input_characters, bool) or not isinstance(max_input_characters, int) or max_input_characters < 1:
            raise ValueError("max_input_characters must be a positive integer.")
        self.max_input_characters = max_input_characters
        self.provider = provider
        self.model = model
        self._lock = RLock()
        self._calls: dict[str, dict[str, Any]] = {}
        self._budget_exhausted = False
        self._output_limit_reached = False
        self._input_character_limit_reached = False
        self._largest_rejected_input_characters: int | None = None

    def ensure_input_characters(self, count: int) -> None:
        with self._lock:
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError("Input character counts must be non-negative integers.")
            if count > self.max_input_characters:
                self._input_character_limit_reached = True
                self._largest_rejected_input_characters = max(count, self._largest_rejected_input_characters or 0)
                raise AgentBudgetExceededError("The configured input-character limit was exceeded; no inference was started and no evidence was silently truncated.")

    def ensure_available(self) -> None:
        with self._lock:
            if len(self._calls) >= self.max_calls:
                self._budget_exhausted = True
                raise AgentBudgetExceededError("The configured model-call budget is exhausted; no additional inference was started.")

    def start(self, run_id: Any, stage: str, *, source: str = "model_callback", input_characters: int | None = None) -> None:
        key = str(run_id)
        with self._lock:
            if key in self._calls:
                return
            if input_characters is not None:
                self.ensure_input_characters(input_characters)
            self.ensure_available()
            self._calls[key] = {"call": len(self._calls) + 1, "stage": stage, "status": "started", "source": source, "input_characters": input_characters, **normalize_usage(None)}

    def finish(self, run_id: Any, usage: dict[str, int | None], *, failed: bool = False) -> None:
        with self._lock:
            call = self._calls.get(str(run_id))
            if call is not None:
                call.update({key: usage[key] for key in TOKEN_FIELDS if usage.get(key) is not None})
                if call["status"] != "incomplete":
                    call["status"] = "failed" if failed else "completed"

    def mark_output_limit(self, run_id: Any) -> None:
        with self._lock:
            self._output_limit_reached = True
            if str(run_id) in self._calls:
                self._calls[str(run_id)]["status"] = "incomplete"

    def fallback(self, stage: str, messages: Any = None, *, failed: bool = False, input_characters: int | None = None) -> None:
        """Account for injected agents that do not emit model callbacks.

        This source is explicitly labelled; it is not claimed as a measured
        provider request. Real LangChain model events always take precedence.
        """
        run_id = uuid4()
        self.start(run_id, stage, source="agent_fallback", input_characters=input_characters)
        raw = next((_message_usage(message) for message in reversed(messages or []) if _message_usage(message)), None)
        self.finish(run_id, normalize_usage(raw), failed=failed)

    @property
    def report(self) -> dict[str, Any]:
        with self._lock:
            calls = copy.deepcopy(list(self._calls.values()))
            # A partial subtotal is useful, but never present it as a complete bill.
            reported = {field: sum(values) if (values := [call[field] for call in calls if call[field] is not None]) else None for field in TOKEN_FIELDS}
            totals = {field: reported[field] if calls and all(call[field] is not None for call in calls) else None for field in TOKEN_FIELDS}
            return {
                "provider": self.provider, "model": self.model,
                "model_calls": len(calls), "max_model_calls": self.max_calls,
                "remaining_model_calls": max(0, self.max_calls - len(calls)),
                "budget_exhausted": self._budget_exhausted,
                "output_limit_reached": self._output_limit_reached,
                "input_character_limit": self.max_input_characters,
                "input_character_limit_reached": self._input_character_limit_reached,
                "largest_rejected_input_characters": self._largest_rejected_input_characters,
                "input_character_measure": "Unicode content plus compact JSON structured content/tool calls; excludes tool schemas and is not billed tokens.",
                "usage_available": any(call["input_tokens"] is not None or call["output_tokens"] is not None for call in calls),
                "usage_complete": bool(calls) and all(call["input_tokens"] is not None and call["output_tokens"] is not None for call in calls),
                "totals": totals, "reported_totals": reported, "calls": calls,
            }


class ModelUsageCallback(BaseCallbackHandler):
    """Inherited by every model step, including tool follow-ups and retries."""

    raise_error = True
    run_inline = True

    def __init__(self, tracker: UsageTracker, stage: str) -> None:
        self.tracker = tracker
        self.stage = stage
        self._seen = False

    @property
    def seen_model_start(self) -> bool:
        return self._seen

    def on_chat_model_start(self, serialized: Any, messages: Any, *, run_id: Any, **kwargs: Any) -> None:
        self._seen = True
        self.tracker.start(run_id, self.stage, input_characters=message_characters(messages))

    def on_llm_start(self, serialized: Any, prompts: Any, *, run_id: Any, **kwargs: Any) -> None:
        self._seen = True
        self.tracker.start(run_id, self.stage, input_characters=message_characters(prompts))

    def on_llm_end(self, response: Any, *, run_id: Any, **kwargs: Any) -> None:
        self.tracker.finish(run_id, _result_usage(response))
        if output_limit_reached(response):
            self.tracker.mark_output_limit(run_id)
            raise AgentBudgetExceededError("The model reached its configured output-token limit; an incomplete response cannot certify the analysis.")

    def on_llm_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        partial = kwargs.get("response")
        self.tracker.finish(run_id, _result_usage(partial), failed=True)
