"""Bounded, process-local result reuse tied to graph and analysis versions."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import Future
import copy
import hashlib
import json
from pathlib import Path
from threading import RLock
import time
from typing import Any, Callable


def analysis_version(settings: Any, selected_provider: Any) -> str:
    """Include executable/prompt/config identity, with no plaintext key in cache IDs."""
    digest = hashlib.sha256()
    package = Path(__file__).parent
    for source in sorted(package.rglob("*.py")):
        digest.update(source.relative_to(package).as_posix().encode())
        digest.update(source.read_bytes())
    config = {key: value for key, value in vars(settings).items() if key != "providers"}
    config["provider_endpoint"] = selected_provider.base_url
    config["credential_scope"] = hashlib.sha256(selected_provider.api_key.encode()).hexdigest()
    digest.update(json.dumps(config, sort_keys=True, default=str).encode())
    return digest.hexdigest()


class AnalysisCache:
    """Single-flight concurrent identical work; persist only complete, reviewed results."""

    def __init__(self, max_entries: int = 8, ttl: float = 900, clock: Callable[[], float] = time.monotonic):
        self.max_entries, self.ttl, self.clock = max_entries, ttl, clock
        self._lock = RLock()
        self._entries: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._pending: dict[str, Future] = {}

    def run(self, key: str | None, compute: Callable[[], dict[str, Any]],
            is_current: Callable[[], bool] | None = None) -> tuple[dict[str, Any], str]:
        if key is None or self.max_entries == 0:
            return compute(), "disabled"
        with self._lock:
            now = self.clock()
            for stale in [item for item, (expires, _) in self._entries.items() if expires <= now]:
                self._entries.pop(stale)
            if key in self._entries:
                _, value = self._entries[key]
                self._entries.move_to_end(key)
                return copy.deepcopy(value), "hit"
            owner = key not in self._pending
            if owner:
                self._pending[key] = Future()
            future = self._pending[key]
        if not owner:
            return copy.deepcopy(future.result()), "coalesced"
        try:
            result = compute()
            snapshot = copy.deepcopy(result)
            with self._lock:
                if result.get("complete") is True and result.get("consistency_checked") is True and (is_current is None or is_current()):
                    self._entries[key] = (self.clock() + self.ttl, snapshot)
                    self._entries.move_to_end(key)
                    while len(self._entries) > self.max_entries:
                        self._entries.popitem(last=False)
                future.set_result(snapshot)
                self._pending.pop(key, None)
            return result, "miss"
        except BaseException as exc:
            with self._lock:
                future.set_exception(exc)
                self._pending.pop(key, None)
            raise


def request_key(graph: Any, settings: Any, selected_provider: Any, request: str, model: str,
                numbers: tuple[int, ...] | None, list_uri: str | None, *,
                include_evidence_details: bool = True) -> str | None:
    revision = getattr(graph, "cache_token", None)
    if not settings.analysis_cache_size or not callable(revision):
        return None
    token = revision()
    if not isinstance(token, str) or not token:
        return None
    value = {"graph": token, "version": analysis_version(settings, selected_provider),
             "provider": selected_provider.name, "model": model, "request": request,
             "numbers": numbers, "list_uri": list_uri, "include_evidence_details": include_evidence_details}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
