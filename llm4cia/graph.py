"""Interchangeable GraphDB and local Turtle readers for CIA evidence."""

from __future__ import annotations

import json
import hashlib
import math
import multiprocessing
import socket
from collections.abc import Iterable
from pathlib import Path
from numbers import Real
from typing import Any, Protocol, runtime_checkable
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit

from rdflib import Graph
from SPARQLWrapper import JSON, POST, SPARQLWrapper

from .query import QueryProcessor
from .graph_worker import run_query


class GraphQueryError(RuntimeError):
    """A configured graph could not return usable SPARQL JSON."""


class GraphTimeoutError(GraphQueryError):
    """The graph request exceeded the configured timeout."""


@runtime_checkable
class GraphClient(Protocol):
    def execute(self, query: str) -> dict[str, Any]: ...

    def status(self) -> dict[str, Any]: ...


def _safe_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    host = parsed.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _check_result(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise GraphQueryError("Graph returned an invalid SPARQL JSON result.")
    if isinstance(payload.get("boolean"), bool):
        return payload
    if (
        not isinstance(payload.get("head"), dict)
        or not isinstance(payload["head"].get("vars"), list)
        or not isinstance(payload.get("results"), dict)
        or not isinstance(payload["results"].get("bindings"), list)
    ):
        raise GraphQueryError("Graph returned an invalid SPARQL JSON result.")
    return payload


class GraphDBClient:
    """Read a single configured endpoint, with a timeout on every request."""

    def __init__(
        self,
        endpoint: str,
        timeout: float = 15,
        query_processor: QueryProcessor | None = None,
    ):
        try:
            parsed = urlsplit(endpoint)
            valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
            parsed.port
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValueError("GraphDB endpoint must be an absolute HTTP(S) URL.")
        if isinstance(timeout, bool) or not isinstance(timeout, Real) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("GraphDB timeout must be a finite positive number of seconds.")
        self.endpoint = endpoint
        self.timeout = max(1, math.ceil(timeout))
        self.query_processor = query_processor or QueryProcessor()

    def execute(self, query: str) -> dict[str, Any]:
        prepared = self.query_processor.prepare(query)
        try:
            wrapper = SPARQLWrapper(self.endpoint)
            wrapper.setTimeout(self.timeout)
            wrapper.setMethod(POST)
            wrapper.setReturnFormat(JSON)
            wrapper.setQuery(prepared)
            return _check_result(wrapper.query().convert())
        except GraphQueryError:
            raise
        except (TimeoutError, socket.timeout) as exc:
            raise GraphTimeoutError("GraphDB query timed out.") from exc
        except URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise GraphTimeoutError("GraphDB query timed out.") from exc
            raise GraphQueryError("GraphDB query failed; check the configured endpoint.") from exc
        except Exception as exc:
            # Provider/HTTP exception messages can include auth headers, user
            # info or query text. Keep public errors safe and predictable.
            raise GraphQueryError("GraphDB query failed; check the configured endpoint.") from exc

    def status(self) -> dict[str, Any]:
        info = {"backend": "graphdb", "endpoint": _safe_endpoint(self.endpoint)}
        try:
            self.execute("ASK { ?s ?p ?o }")
            return {**info, "online": True, "status": "online"}
        except (GraphQueryError, ValueError) as exc:
            return {**info, "online": False, "status": "offline", "error": str(exc)}


class RDFLibGraphClient:
    """Query the union of explicitly supplied local Turtle files offline."""

    def __init__(self, graph: Graph | None = None, query_processor: QueryProcessor | None = None):
        self.graph = graph if graph is not None else Graph()
        self.query_processor = query_processor or QueryProcessor()

    @classmethod
    def from_files(cls, paths: Iterable[str | Path]) -> RDFLibGraphClient:
        graph = Graph()
        count = 0
        for item in paths:
            path = Path(item).resolve()
            if not path.is_file():
                raise GraphQueryError(f"Turtle source does not exist: {path.name}")
            try:
                # Parse an open stream with an explicit format. No path or URL
                # is handed to RDFLib's remote-loading input source resolver.
                with path.open("rb") as source:
                    graph.parse(source=source, format="turtle", publicID=path.as_uri())
            except Exception as exc:
                raise GraphQueryError(f"Could not parse local Turtle source: {path.name}") from exc
            count += 1
        if count == 0:
            raise GraphQueryError("At least one local Turtle file is required.")
        return cls(graph)

    def execute(self, query: str) -> dict[str, Any]:
        prepared = self.query_processor.prepare(query)
        try:
            result = self.graph.query(prepared)
            return _check_result(json.loads(result.serialize(format="json")))
        except GraphQueryError:
            raise
        except Exception as exc:
            raise GraphQueryError("Local graph query failed.") from exc

    def cache_token(self) -> str:
        """Fingerprint current terms, including values/types; counts alone are unsafe."""
        digest = hashlib.sha256()
        for triple in sorted(tuple(term.n3() for term in triple) for triple in self.graph):
            digest.update(json.dumps(triple, ensure_ascii=False).encode())
            digest.update(b"\n")
        return digest.hexdigest()

    def execute_bounded(self, query: str, timeout: float = 15) -> dict[str, Any]:
        """Execute generated queries in Oxigraph with a wall-clock bound.

        The source snapshot is the same RDFLib graph used by deterministic
        repository queries. Native SPARQL joins avoid the local Python engine's
        large intermediate joins. A separate worker can actually be terminated,
        avoiding leaked CPU work or a hung web request.
        """
        prepared = self.query_processor.prepare(query)
        if isinstance(timeout, bool) or not isinstance(timeout, Real) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Local graph timeout must be a finite positive number.")
        snapshot = self.graph.serialize(format="nt")
        context = multiprocessing.get_context("spawn")
        receiving, sending = context.Pipe(duplex=False)
        process = context.Process(target=run_query, args=(sending, snapshot, prepared), daemon=True)
        started = False
        try:
            process.start()
            started = True
            sending.close()
            if not receiving.poll(timeout):
                raise GraphTimeoutError("Local graph query timed out; bind verified target URIs and split broad paths into narrower retrievals.")
            status, result = receiving.recv()
            if status != "ok":
                raise GraphQueryError("Local graph query failed in the isolated worker.")
            return _check_result(result)
        except GraphQueryError:
            raise
        except Exception:
            raise GraphQueryError("Local graph query worker could not complete the request.") from None
        finally:
            receiving.close()
            sending.close()
            if started:
                process.join(timeout=0.1)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=2)
                process.close()

    def status(self) -> dict[str, Any]:
        return {
            "backend": "rdflib",
            "online": True,
            "status": "online",
            "triple_count": len(self.graph),
        }
