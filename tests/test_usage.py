"""Actual callback accounting, including offline tool-loop model calls."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from llm4cia.usage import AgentBudgetExceededError, ModelUsageCallback, UsageTracker, message_characters, normalize_usage


def test_provider_and_langchain_usage_keep_subsets_without_double_counting():
    raw = {
        "input_tokens": 100, "output_tokens": 30, "total_tokens": 130,
        "input_tokens_details": {"cached_tokens": 70, "cache_write_tokens": 20},
        "output_tokens_details": {"reasoning_tokens": 10},
    }
    normalized = normalize_usage(raw)
    assert normalized == {"input_tokens": 100, "output_tokens": 30, "total_tokens": 130, "cached_input_tokens": 70, "cache_write_tokens": 20, "reasoning_tokens": 10}
    assert normalize_usage({
        "prompt_tokens": 100, "completion_tokens": 30,
        "prompt_tokens_details": {"cached_tokens": 70, "cache_write_tokens": 20},
        "completion_tokens_details": {"reasoning_tokens": 10},
    }) == normalized
    assert normalize_usage({
        "input_tokens": 100, "output_tokens": 30,
        "input_token_details": {"priority_cache_read": 70, "priority_cache_creation": 20},
        "output_token_details": {"priority_reasoning": 10},
    }) == normalized


@pytest.mark.parametrize("raw", [None, {}, {"input_tokens": True, "output_tokens": -2, "total_tokens": "23"}])
def test_missing_or_invalid_usage_is_unknown_not_zero(raw):
    assert all(value is None for value in normalize_usage(raw).values())


def test_real_callback_counts_each_model_request_before_it_executes():
    model = FakeMessagesListChatModel(responses=[AIMessage(content="first"), AIMessage(content="second")])
    tracker = UsageTracker(1, "openai", "gpt-6-sol")
    callback = ModelUsageCallback(tracker, "analysis")
    assert model.invoke("request", config={"callbacks": [callback]}).content == "first"
    with pytest.raises(AgentBudgetExceededError, match="budget is exhausted"):
        model.invoke("tool follow-up", config={"callbacks": [callback]})
    assert model.i == 1  # The second fake provider body was never entered.
    report = tracker.report
    assert report["model_calls"] == 1 and report["budget_exhausted"]
    assert report["totals"]["input_tokens"] is None


def test_callback_prefers_provider_aggregate_and_does_not_repeat_choice_usage():
    tracker = UsageTracker(3, "openai", "gpt-6-sol")
    callback = ModelUsageCallback(tracker, "planning")
    run_id = uuid4()
    callback.on_chat_model_start({}, [], run_id=run_id)
    callback.on_chat_model_start({}, [], run_id=run_id)
    message = AIMessage(content="private response", usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
    callback.on_llm_end(LLMResult(
        generations=[[ChatGeneration(message=message), ChatGeneration(message=message)]],
        llm_output={"token_usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}},
    ), run_id=run_id)
    report = tracker.report
    assert report["model_calls"] == 1
    assert report["totals"]["total_tokens"] == 15
    assert "private response" not in str(report)


def test_message_usage_is_used_when_provider_aggregate_is_missing():
    tracker = UsageTracker(2, "openai", "gpt-6-sol")
    callback = ModelUsageCallback(tracker, "query")
    run_id = uuid4()
    callback.on_llm_start({}, [], run_id=run_id)
    callback.on_llm_end(LLMResult(generations=[[ChatGeneration(message=AIMessage(
        content="query", usage_metadata={"input_tokens": 10, "output_tokens": 4, "total_tokens": 14,
                                         "input_token_details": {"cache_read": 8}, "output_token_details": {"reasoning": 2}},
    ))]]), run_id=run_id)
    assert tracker.report["totals"]["cached_input_tokens"] == 8
    assert tracker.report["totals"]["reasoning_tokens"] == 2
    assert tracker.report["totals"]["total_tokens"] == 14


def test_partial_known_subtotal_does_not_claim_a_complete_bill_or_leak_errors():
    tracker = UsageTracker(2, "openai", "gpt-6-sol")
    tracker.start("first", "analysis")
    tracker.finish("first", normalize_usage({"input_tokens": 20, "output_tokens": 5}))
    callback = ModelUsageCallback(tracker, "review")
    callback.on_chat_model_start({}, [], run_id="second")
    callback.on_llm_error(RuntimeError("secret credential in SDK error"), run_id="second")
    report = tracker.report
    assert report["usage_available"] and not report["usage_complete"]
    assert report["reported_totals"]["total_tokens"] == 25
    assert report["totals"]["total_tokens"] is None
    assert "secret credential" not in str(report)
    report["calls"][0]["stage"] = "mutated"
    assert tracker.report["calls"][0]["stage"] == "analysis"


@pytest.mark.parametrize("metadata", [{"finish_reason": "length"}, {"incomplete_details": {"reason": "max_output_tokens"}}])
def test_output_limit_is_explicit_without_losing_reported_usage(metadata):
    tracker = UsageTracker(2, "openai", "gpt-6-sol")
    callback = ModelUsageCallback(tracker, "impact")
    callback.on_chat_model_start({}, [], run_id="one")
    response = LLMResult(generations=[[ChatGeneration(message=AIMessage(
        content='{"partial":', response_metadata=metadata,
        usage_metadata={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
    ))]])
    with pytest.raises(AgentBudgetExceededError, match="output-token limit"):
        callback.on_llm_end(response, run_id="one")
    callback.on_llm_error(RuntimeError("truncated"), run_id="one")
    report = tracker.report
    assert report["output_limit_reached"]
    assert report["calls"][0]["status"] == "incomplete"
    assert report["totals"]["total_tokens"] == 150


def test_parallel_starts_cannot_overspend_the_call_budget():
    tracker = UsageTracker(4, "openai", "gpt-6-sol")
    def start(number):
        try:
            tracker.start(str(number), "tool_followup")
            return True
        except AgentBudgetExceededError:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(start, range(30)))
    assert sum(results) == 4
    assert tracker.report["model_calls"] == 4


def test_fallback_is_labelled_and_never_fabricates_usage():
    tracker = UsageTracker(1, "openai", "gpt-6-sol")
    tracker.fallback("test_agent", [SimpleNamespace(content="mock")])
    report = tracker.report
    assert report["calls"][0]["source"] == "agent_fallback"
    assert not report["usage_available"]
    assert report["totals"]["total_tokens"] is None


@pytest.mark.parametrize("value", [True, 0, -1, "3"])
def test_bad_call_budgets_fail_before_a_callback_can_run(value):
    with pytest.raises(ValueError):
        UsageTracker(value, "openai", "gpt-6-sol")


def test_character_accounting_uses_unicode_content_and_structured_tool_history():
    import json
    call = {"name": "inspect", "args": {"uri": "urn:دارایی"}, "id": "one", "type": "tool_call"}
    structured = [{"type": "text", "text": "اطلاعات 😀"}]
    messages = [SystemMessage(content="قاعده"), HumanMessage(content=structured),
                AIMessage(content="", tool_calls=[call]), ToolMessage(content="داده", tool_call_id="one")]
    expected = len("قاعده") + len(json.dumps(structured, ensure_ascii=False, separators=(",", ":")))
    expected += len(json.dumps([call], ensure_ascii=False, separators=(",", ":"))) + len("داده")
    assert message_characters([messages]) == expected
    assert message_characters([[HumanMessage(content="😀")]]) == 1


def test_actual_callback_refuses_oversized_full_history_before_provider_execution():
    model = FakeMessagesListChatModel(responses=[AIMessage(content="unused")])
    tracker = UsageTracker(4, "openai", "gpt-6-sol", max_input_characters=20)
    callback = ModelUsageCallback(tracker, "impact")
    messages = [SystemMessage(content="system"), HumanMessage(content="question"),
                ToolMessage(content="private secret graph history", tool_call_id="one")]
    with pytest.raises(AgentBudgetExceededError, match="input-character limit"):
        model.invoke(messages, config={"callbacks": [callback]})
    assert model.i == 0
    report = tracker.report
    assert report["model_calls"] == 0
    assert report["input_character_limit"] == 20
    assert report["input_character_limit_reached"]
    assert report["largest_rejected_input_characters"] == message_characters([messages])
    assert "private secret" not in str(report)


def test_each_tool_followup_has_its_own_input_character_check():
    tracker = UsageTracker(4, "openai", "gpt-6-sol", max_input_characters=12)
    callback = ModelUsageCallback(tracker, "impact")
    callback.on_chat_model_start({}, [[HumanMessage(content="small")]], run_id="first")
    callback.on_llm_end(LLMResult(generations=[[ChatGeneration(message=AIMessage(content="tool"))]]), run_id="first")
    with pytest.raises(AgentBudgetExceededError):
        callback.on_chat_model_start({}, [[HumanMessage(content="small"), ToolMessage(content="large result", tool_call_id="one")]], run_id="followup")
    report = tracker.report
    assert report["calls"][0]["input_characters"] == 5
    assert report["model_calls"] == 1
    assert report["input_character_limit_reached"]


@pytest.mark.parametrize("value", [True, 0, -1, "3"])
def test_bad_input_limits_are_rejected_without_counting_requests(value):
    with pytest.raises(ValueError):
        UsageTracker(3, "openai", "gpt-6-sol", max_input_characters=value)
