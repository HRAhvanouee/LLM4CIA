"""The live adapter's network boundary and accounting, exercised offline."""

import json

import pytest

from benchmark.provider import BASE_URL, LiveProvider, ProviderError
from scripts.evaluation_budget import BudgetLedger, EvaluationBudgetError, MODEL, cost_bound, httpx, usd


@pytest.fixture
def configured_root(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    monkeypatch.setenv("OPENAI_BASE_URL", BASE_URL)
    return tmp_path


def seed_ledger(root):
    ledger = BudgetLedger(root / "tmp/scenario-evaluation/budget.json")
    ticket = ledger.reserve("prior-case", "earlier-study", 100, 20, "test")
    ledger.settle(ticket, {"input_tokens": 100, "output_tokens": 20})
    return ledger


def test_live_adapter_retains_prior_ledger_and_meters_every_paid_call(configured_root, monkeypatch):
    ledger = seed_ledger(configured_root)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        payload = json.loads(request.content)
        assert request.url.host == "api.openai.com"
        assert payload["model"] == MODEL
        assert payload["reasoning"] == {"effort": "low"}
        assert payload["text"]["format"]["strict"] is True
        if request.url.path.endswith("input_tokens"):
            return httpx.Response(200, json={"input_tokens": 35})
        assert payload["store"] is False
        assert payload["max_output_tokens"] == 1400
        return httpx.Response(200, json={
            "status": "completed",
            "output": [{"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": '{"status":"ok"}'},
            ]}],
            "usage": {
                "input_tokens": 35, "output_tokens": 12,
                "input_tokens_details": {"cached_tokens": 3},
                "output_tokens_details": {"reasoning_tokens": 4},
            },
        })

    monkeypatch.setattr(httpx, "HTTPTransport", lambda **kwargs: httpx.MockTransport(handler))
    provider = LiveProvider(configured_root)
    with provider.session("B01", "new-run") as run:
        assert run.ask("Evaluate", {"case": "B01"}, {"type": "object"}, "answer") == {"status": "ok"}
        run.ask("Review", {"case": "B01"}, {"type": "object"}, "answer")
    assert run.usage() == {
        "requests": 2, "input_tokens": 70, "output_tokens": 24,
        "reasoning_tokens": 8, "cached_input_tokens": 6,
        "cost_upper_bound_usd": float(usd(2 * cost_bound(35, 12))),
    }
    assert paths == ["/v1/responses/input_tokens", "/v1/responses"] * 2
    assert provider.state()["request_count"] == 3
    assert ledger.report()["requests"][0]["run_identity"] == "earlier-study"
    with pytest.raises(EvaluationBudgetError, match="already has recorded"):
        with provider.session("B01", "new-run"):
            pytest.fail("A settled benchmark identity was reused")


def test_adapter_refuses_to_create_a_fresh_shared_ledger(configured_root):
    provider = LiveProvider(configured_root)
    with pytest.raises(EvaluationBudgetError, match="existing shared evaluation budget ledger"):
        provider.state()
    assert not (configured_root / "tmp/scenario-evaluation/budget.json").exists()


def test_adapter_reports_explicit_authorized_cap_using_same_ledger(configured_root):
    seed_ledger(configured_root)
    baseline = LiveProvider(configured_root).state()
    raised = LiveProvider(configured_root, cap_usd=30).state()
    assert baseline["cap_usd"] == "10.000000000"
    assert raised["cap_usd"] == "30.000000000"
    assert baseline["committed_or_reserved_usd"] == raised["committed_or_reserved_usd"]
    assert raised["request_count"] == 1


def test_provider_failure_preserves_unknown_usage_and_blocks_another_call(configured_root, monkeypatch):
    seed_ledger(configured_root)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.url.path.endswith("input_tokens"):
            return httpx.Response(200, json={"input_tokens": 35})
        return httpx.Response(503, json={"error": "synthetic response body"})

    monkeypatch.setattr(httpx, "HTTPTransport", lambda **kwargs: httpx.MockTransport(handler))
    provider = LiveProvider(configured_root)
    with provider.session("B01", "failed-run") as run:
        with pytest.raises(ProviderError, match=r"^OpenAI Responses returned HTTP 503\.$"):
            run.ask("Evaluate", {}, {"type": "object"}, "answer")
        with pytest.raises(EvaluationBudgetError, match="Unknown usage"):
            run.ask("Evaluate", {}, {"type": "object"}, "answer")
    assert paths == ["/v1/responses/input_tokens", "/v1/responses"]
    assert provider.state()["halted_for_unknown_or_pending_usage"]
    assert run.usage() == {
        "requests": 1, "input_tokens": None, "output_tokens": None,
        "reasoning_tokens": None, "cached_input_tokens": None,
        "cost_upper_bound_usd": float(usd(cost_bound(35, 1400))),
    }
