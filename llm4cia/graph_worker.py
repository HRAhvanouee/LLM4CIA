"""Isolated local query worker, so an expensive SPARQL query can be stopped."""

import json

from pyoxigraph import Store, RdfFormat, QueryResultsFormat


def run_query(connection, turtle_snapshot: str, query: str) -> None:
    try:
        graph = Store()
        graph.load(input=turtle_snapshot, format=RdfFormat.N_TRIPLES)
        result = json.loads(graph.query(query).serialize(format=QueryResultsFormat.JSON))
        connection.send(("ok", result))
    except Exception:
        connection.send(("error", None))
    finally:
        connection.close()
