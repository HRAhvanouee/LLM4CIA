"""Interchangeable GraphDB and local Turtle readers for CIA evidence."""

from __future__ import annotations

import json
import hashlib
import math
import multiprocessing
import socket
from collections.abc import Iterable, Mapping
from pathlib import Path
from numbers import Real
from typing import Any, Protocol, runtime_checkable
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit

from rdflib import BNode, Graph, Literal, URIRef
from SPARQLWrapper import JSON, POST, SPARQLWrapper

from .query import QueryProcessor
from .graph_worker import run_query
from .aas_vocab import CURRENT, PREDICATES


LEGACY_SCENARIO_DIRECTORY = Path("RDF-based EC Senarios")
_BUNDLED_ROOT = Path(__file__).resolve().parents[1]
_BUNDLED_SCENARIO_URIS = {
    _BUNDLED_ROOT / "rdf" / name: (_BUNDLED_ROOT / LEGACY_SCENARIO_DIRECTORY / name).as_uri()
    for name in (f"EC{number:02d}.ttl" for number in range(1, 49))
}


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
    def from_files(
        cls, paths: Iterable[str | Path], *, skolemize_blank_nodes: bool | None = None,
        public_ids: Mapping[Path, str] | None = None,
    ) -> RDFLibGraphClient:
        """Load Turtle streams, optionally using logical base URIs keyed by resolved paths."""
        if skolemize_blank_nodes is not None and not isinstance(skolemize_blank_nodes, bool):
            raise ValueError("skolemize_blank_nodes must be true, false or None.")
        document_uris = {**_BUNDLED_SCENARIO_URIS, **(public_ids or {})}
        graph = Graph()
        count = 0
        sources = []
        for item in paths:
            path = Path(item).resolve()
            if not path.is_file():
                raise GraphQueryError(f"Turtle source does not exist: {path.name}")
            try:
                # Parse an open stream with an explicit format. No path or URL
                # is handed to RDFLib's remote-loading input source resolver.
                with path.open("rb") as source:
                    graph.parse(source=source, format="turtle", publicID=document_uris.get(path, path.as_uri()))
            except Exception as exc:
                raise GraphQueryError(f"Could not parse local Turtle source: {path.name}") from exc
            count += 1
            sources.append({"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        if count == 0:
            raise GraphQueryError("At least one local Turtle file is required.")
        if skolemize_blank_nodes is None:
            # Native AAS 3.0 exports use blank Reference/Key resources. Their
            # exact rooted paths can be named without changing legacy graphs.
            skolemize_blank_nodes = any(graph.subjects(URIRef(CURRENT + "Referable/idShort"), Literal("ChangeRecords")))
        client = cls(graph)
        if skolemize_blank_nodes:
            client.skolemization = _skolemize_local_aas(graph, sources)
        return client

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
        result = {
            "backend": "rdflib",
            "online": True,
            "status": "online",
            "triple_count": len(self.graph),
        }
        if hasattr(self, "skolemization"):
            result["skolemization"] = self.skolemization
        return result


def _skolemize_local_aas(graph: Graph, sources: list[dict[str, str]]) -> dict[str, Any]:
    """Name only blank nodes having an unambiguous rooted source path.

    A unique predicate edge or explicit, unique ``aas:index`` establishes a
    path. The shortest, lexicographically first rooted path is used when a
    blank node has multiple explicit owners. RDF iteration order and
    parser-generated blank labels never establish identity. An
    ambiguous branch remains blank so the repository can report incompleteness.
    The original predicates and literal values are retained exactly.
    """
    from collections import defaultdict
    import heapq

    grouped = defaultdict(set)
    for subject, predicate, obj in graph:
        if isinstance(obj, BNode):
            grouped[(subject, predicate)].add(obj)
    edges = defaultdict(list)
    for (subject, predicate), children in grouped.items():
        indices = {}
        for child in children:
            values = {obj for prop in PREDICATES["index"] for obj in graph.objects(child, URIRef(prop))}
            if len(values) == 1:
                value = next(iter(values))
                if isinstance(value, Literal) and str(value).isdigit():
                    indices[child] = int(str(value))
        counts = defaultdict(int)
        for index in indices.values():
            counts[index] += 1
        for child in children:
            if child in indices and counts[indices[child]] == 1:
                token = (str(predicate), "index", str(indices[child]))
            elif len(children) == 1:
                token = (str(predicate), "unique-edge")
            else:
                continue
            edges[subject].append((child, token))
    queue = []
    serial = 0
    for subject in edges:
        if isinstance(subject, URIRef):
            serial += 1
            heapq.heappush(queue, (0, json.dumps([str(subject)]), serial, subject))
    rooted = {}
    while queue:
        depth, route, _, subject = heapq.heappop(queue)
        if isinstance(subject, BNode):
            if subject in rooted:
                continue
            rooted[subject] = route
        for child, token in edges[subject]:
            if child in rooted:
                continue
            serial += 1
            next_route = route + "/" + json.dumps(token)
            heapq.heappush(queue, (depth + 1, next_route, serial, child))
    source_hash = hashlib.sha256(json.dumps(sorted(item["sha256"] for item in sources)).encode()).hexdigest()
    replacements = {node: URIRef("urn:llm4cia:skolem:" + source_hash + ":" + hashlib.sha256(route.encode()).hexdigest()) for node, route in rooted.items()}
    for subject, predicate, obj in list(graph):
        new_subject = replacements.get(subject, subject)
        new_obj = replacements.get(obj, obj)
        if new_subject != subject or new_obj != obj:
            graph.remove((subject, predicate, obj))
            graph.add((new_subject, predicate, new_obj))
    return {"method": "explicit-rooted-path-v1", "sources": sources,
            "skolemized_blank_node_count": len(replacements),
            "unresolved_blank_node_count": len({node for triple in graph for node in triple if isinstance(node, BNode)})}
