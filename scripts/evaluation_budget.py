"""Persistent, conservative USD guard for benchmark HTTP inference requests.

The guard runs beneath the SDK, before each network inference request. It never
stores authorization headers or payloads. Token-based charges are upper bounds
at the published Standard rates, including a 10% regional-processing margin;
they are not an invoice. Unknown usage keeps the entire prior reservation.
"""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import json
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

# This repository's installed OpenAI SDK uses httpx2 client/transport types.
# A similarly named httpx.Client is not accepted by that SDK.
import httpx2 as httpx


MODEL = "gpt-6-sol"
CONTEXT_TOKENS = 1_050_000
MAX_OUTPUT_TOKENS = 128_000
LONG_INPUT_THRESHOLD = 272_000
NANODOLLARS_PER_DOLLAR = 1_000_000_000
LEGACY_LEDGER_CAP_USD = "10.000000000"
PRICING_SOURCE = "https://developers.openai.com/api/docs/models/gpt-6-sol"
PRICING_CHECKED = "2026-11-17"
COUNT_FIELDS = {
    "conversation", "input", "instructions", "model", "parallel_tool_calls",
    "personality", "previous_response_id", "reasoning", "text", "tool_choice",
    "tools", "truncation",
}
REQUEST_FIELDS = COUNT_FIELDS | {
    "max_output_tokens", "service_tier", "stream", "background", "store",
    "include", "metadata", "temperature", "top_p", "prompt_cache_key",
    "prompt_cache_retention", "safety_identifier", "user",
}


class EvaluationBudgetError(RuntimeError):
    """A request cannot be dispatched safely within the authorized evaluation cap."""


@contextmanager
def exclusive_file_lock(path: Path):
    """Lock a stable sidecar inode while atomically replacing JSON state."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a+b") as lock:
        lock.seek(0, 2)
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            import msvcrt
        except ImportError:
            import fcntl
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise EvaluationBudgetError("Evaluation state is in use.") from None
            unlock = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        else:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise EvaluationBudgetError("Evaluation state is in use.") from None
            unlock = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        try:
            yield
        finally:
            lock.seek(0)
            unlock()


def usd(nanodollars: int) -> str:
    return format(Decimal(nanodollars) / Decimal(NANODOLLARS_PER_DOLLAR), ".9f")


def cost_bound(input_tokens: int, output_tokens: int) -> int:
    """Assume every input token incurs the highest possible cache-write rate."""
    if any(type(n) is not int or n < 0 for n in (input_tokens, output_tokens)):
        raise EvaluationBudgetError("Invalid numeric token accounting.")
    long = input_tokens > LONG_INPUT_THRESHOLD
    # Nanodollars/token: $2.50/$5 per million input; $10/$15 output.
    raw = input_tokens * (5000 if long else 2500) + output_tokens * (15000 if long else 10000)
    return (raw * 11 + 9) // 10


class BudgetLedger:
    """One shared ledger for development, holdout, retries, and failed requests."""

    def __init__(self, path: Path, *, cap_usd: int = 10):
        if type(cap_usd) is not int or cap_usd <= 0:
            raise ValueError("The authorized evaluation cap must be positive whole USD.")
        self._cap_usd = cap_usd
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._mutex = RLock()

    @contextmanager
    def _locked(self):
        with self._mutex, exclusive_file_lock(self.path):
            yield

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "schema_version": 1, "cap_usd": LEGACY_LEDGER_CAP_USD, "model": MODEL,
                "pricing_source": PRICING_SOURCE, "pricing_checked": PRICING_CHECKED,
                "cost_measure": "conservative_token_cost_upper_bound_including_10_percent_regional_margin",
                "requests": [], "counting_requests": [], "denied_requests": 0,
            }
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            valid = (
                data["schema_version"] == 1 and data["cap_usd"] == LEGACY_LEDGER_CAP_USD
                and data["model"] == MODEL and isinstance(data["requests"], list)
                and all(type(r["charged_nanodollars"]) is int and r["charged_nanodollars"] >= 0 for r in data["requests"])
            )
        except (OSError, ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            raise EvaluationBudgetError("Evaluation budget ledger is invalid; refusing to reset prior spending.")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def reserve(self, case_id: str, identity: str, input_bound: int, output_bound: int, counting: str) -> str:
        amount = cost_bound(input_bound, output_bound)
        cap = self._cap_usd * NANODOLLARS_PER_DOLLAR
        with self._locked():
            data = self._read()
            if any(r["status"] in {"reserved", "unknown_usage_reservation_retained", "bound_violation"} for r in data["requests"]):
                raise EvaluationBudgetError("Unsettled or unknown prior usage blocks further inference.")
            if sum(r["charged_nanodollars"] for r in data["requests"]) + amount > cap:
                data["denied_requests"] += 1
                self._write(data)
                raise EvaluationBudgetError(f"The shared USD {self._cap_usd} evaluation budget cannot reserve another inference request.")
            token = uuid4().hex
            data["requests"].append({
                "id": token, "case_id": case_id, "run_identity": identity,
                "status": "reserved", "input_token_bound": input_bound,
                "output_token_bound": output_bound, "counting": counting,
                "authorization_cap_usd": usd(cap),
                "reserved_nanodollars": amount, "charged_nanodollars": amount,
                "usage": None,
            })
            self._write(data)
        return token

    def record_count(self, case_id: str, status: str, input_tokens: int | None = None, status_code: int | None = None) -> None:
        with self._locked():
            data = self._read()
            data.setdefault("counting_requests", []).append({
                "case_id": case_id, "status": status, "input_tokens": input_tokens,
                "http_status_code": status_code,
                "inference_charge_usd": "0.000000000",
            })
            self._write(data)

    def settle(self, token: str, usage: Any) -> None:
        with self._locked():
            data = self._read()
            record = next((r for r in data["requests"] if r["id"] == token), None)
            if record is None:
                raise EvaluationBudgetError("An inference request has no prior budget reservation.")
            inputs = usage.get("input_tokens") if isinstance(usage, dict) else None
            outputs = usage.get("output_tokens") if isinstance(usage, dict) else None
            if type(inputs) is int and type(outputs) is int and inputs >= 0 and outputs >= 0:
                charge = cost_bound(inputs, outputs)
                if inputs > record["input_token_bound"] or outputs > record["output_token_bound"] or charge > record["reserved_nanodollars"]:
                    # Retain the greater charge and block future calls. This is
                    # an explicit provider contract violation, never hidden.
                    record["status"] = "bound_violation"
                    record["charged_nanodollars"] = max(charge, record["reserved_nanodollars"])
                else:
                    record["status"] = "settled"
                    record["charged_nanodollars"] = charge
                record["usage"] = {
                    "input_tokens": inputs, "output_tokens": outputs,
                    "total_tokens": inputs + outputs,
                }
            else:
                record["status"] = "unknown_usage_reservation_retained"
            self._write(data)

    def report(self) -> dict[str, Any]:
        with self._locked():
            data = self._read()
            charged = sum(r["charged_nanodollars"] for r in data["requests"])
            cap = self._cap_usd * NANODOLLARS_PER_DOLLAR
            return {
                **data, "cap_usd": usd(cap), "committed_or_reserved_usd": usd(charged),
                "remaining_usd": usd(max(0, cap - charged)),
                "bound_violation": any(r["status"] == "bound_violation" for r in data["requests"]),
                "halted_for_unknown_or_pending_usage": any(r["status"] in {"reserved", "unknown_usage_reservation_retained"} for r in data["requests"]),
            }


class BudgetTransport(httpx.BaseTransport):
    """Intercept every synchronous Responses request beneath SDK/tool loops."""

    def __init__(self, ledger: BudgetLedger, case_id: str, identity: str, max_output_tokens: int,
                 *, transport: httpx.BaseTransport | None = None, count_tokens: bool = True):
        if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= MAX_OUTPUT_TOKENS:
            raise EvaluationBudgetError("Invalid output-token bound.")
        self.ledger, self.case_id, self.identity = ledger, case_id, identity
        self.max_output_tokens = max_output_tokens
        self.inner = transport or httpx.HTTPTransport(retries=0)
        self.count_tokens = count_tokens

    def _input_bound(self, request: httpx.Request, payload: dict[str, Any]) -> tuple[int, str]:
        if self.count_tokens:
            count_payload = {key: value for key, value in payload.items() if key in COUNT_FIELDS}
            count_request = httpx.Request(
                "POST", "https://api.openai.com/v1/responses/input_tokens",
                headers={key: value for key, value in request.headers.items() if key.lower() not in {"content-length", "host"}},
                json=count_payload, extensions=request.extensions,
            )
            response = None
            try:
                response = self.inner.handle_request(count_request)
                response.read()
                counted = response.json().get("input_tokens") if response.status_code == 200 else None
                if type(counted) is int and 0 <= counted <= CONTEXT_TOKENS:
                    self.ledger.record_count(self.case_id, "counted", counted, response.status_code)
                    return counted, "provider_input_tokens_endpoint"
            except Exception:
                pass
            finally:
                if response is not None:
                    response.close()
            self.ledger.record_count(self.case_id, "failed", status_code=response.status_code if response is not None else None)
            raise EvaluationBudgetError("Exact input-token counting failed; no paid inference was dispatched.")
        return CONTEXT_TOKENS, "full_model_context_upper_bound"

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.method != "POST" or str(request.url) != "https://api.openai.com/v1/responses":
            raise EvaluationBudgetError("Benchmark inference permits only the official Responses endpoint.")
        try:
            payload = json.loads(request.read())
        except (ValueError, TypeError):
            raise EvaluationBudgetError("Benchmark inference requires a JSON request.") from None
        if (
            not isinstance(payload, dict) or set(payload) - REQUEST_FIELDS or payload.get("model") != MODEL
            or payload.get("service_tier", "default") != "default"
            or payload.get("stream", False) or payload.get("background", False)
            or payload.get("truncation", "disabled") != "disabled"
            or payload.get("previous_response_id") or payload.get("conversation")
            or type(payload.get("max_output_tokens")) is not int
            or not 1 <= payload["max_output_tokens"] <= self.max_output_tokens
            or any(not isinstance(t, dict) or t.get("type") != "function" for t in payload.get("tools", []))
        ):
            raise EvaluationBudgetError("Request model, tier, tools, or output bound is outside the priced benchmark contract.")
        state = self.ledger.report()
        if state["bound_violation"] or state["halted_for_unknown_or_pending_usage"]:
            raise EvaluationBudgetError("Unknown usage or a prior provider token-bound violation blocks further inference.")
        input_bound, counting = self._input_bound(request, payload)
        reservation = self.ledger.reserve(self.case_id, self.identity, input_bound, payload["max_output_tokens"], counting)
        response = None
        try:
            response = self.inner.handle_request(request)
            response.read()
            body = response.json()
            self.ledger.settle(reservation, body.get("usage") if isinstance(body, dict) else None)
            return response
        except BaseException:
            self.ledger.settle(reservation, None)
            if response is not None:
                response.close()
            raise

    def close(self) -> None:
        self.inner.close()


class DenyAsyncTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        raise EvaluationBudgetError("The benchmark runner only permits budget-guarded sequential synchronous inference.")


def close_disabled_async_client(client: httpx.AsyncClient) -> None:
    """Close a deny-only client without opening Windows event-loop sockets.

    Its transport has no network resources and its async close completes
    synchronously. Refuse an unexpected suspension instead of starting hidden
    async/background work in this deliberately synchronous runner.
    """
    closing = client.aclose()
    try:
        closing.send(None)
    except StopIteration:
        return
    finally:
        closing.close()
    raise EvaluationBudgetError("Unexpected asynchronous work during deny-only client cleanup.")
