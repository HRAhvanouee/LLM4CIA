"""The full AML graph lookup stays bounded and preserves approved source identity."""

from hashlib import sha256
import json
from pathlib import Path

import pytest
from rdflib import Graph, Literal, Namespace, RDF

from benchmark.full_graph import MAX_CANDIDATES, OFFSETS, PAGE_SIZE, FullGraph
from scripts.evaluate_scenarios import AML


ROOT = Path(__file__).resolve().parents[1]
ASSETS = Namespace("https://offline-graph.example.invalid/assets/")


@pytest.fixture
def synthetic_graph(tmp_path):
    graph = Graph()

    def asset(identity, name):
        uri = ASSETS[identity]
        graph.add((uri, RDF.type, AML.InternalElement))
        graph.add((uri, AML.hasName, Literal(name)))
        return uri

    def connect(number, left, right):
        link = ASSETS[f"link-{number}"]
        graph.add((link, RDF.type, AML.InternalLink))
        for side, owner in (("A", left), ("B", right)):
            interface = ASSETS[f"if-{number}-{side}"]
            graph.add((interface, RDF.type, AML.ExternalInterface))
            graph.add((owner, AML.hasInterface, interface))
            graph.add((link, AML[f"hasRefPartnerSide{side}"], interface))

    target = asset("target", "Control Station")
    hub = asset("hub", "Link Hub")
    connect(0, target, hub)
    for index in range(1, 10):
        connect(index, hub, asset(f"valve-{index}", f"Valve Branch {index}"))
    asset("isolate-a", "Pump Unit")
    asset("isolate-b", "Pump Unit")
    asset("isolate-c", "Pump Unit High Pressure")

    source = tmp_path / "AML.ttl"
    graph.serialize(destination=source, format="turtle")
    digest = sha256(source.read_bytes()).hexdigest()
    (tmp_path / "benchmark").mkdir()
    (tmp_path / "benchmark" / "project_sources.json").write_text(json.dumps({
        "supporting_graphs": [{"path": "AML.ttl", "sha256": digest}],
    }), encoding="utf-8")
    return tmp_path, digest


def test_catalog_search_keeps_duplicates_and_isolated_typed_assets(synthetic_graph):
    root, digest = synthetic_graph
    graph = FullGraph.from_root(root)
    assert graph.asset_count == 14
    assert graph.edge_count == 10
    assert graph.source_sha256 == digest
    with pytest.raises(AttributeError):
        graph.asset_count = 0

    matches = graph.search(["ＰＵＭＰ-unit"])
    assert len(matches) == 3
    assert [item["name"] for item in matches] == ["Pump Unit", "Pump Unit", "Pump Unit High Pressure"]
    assert len({item["asset_id"] for item in matches}) == 3
    assert all(item.keys() == {"asset_id", "name"} for item in matches)
    assert "https://" not in json.dumps(matches)
    assert len(graph.search(["valve"])) == MAX_CANDIDATES
    assert graph.search(["contro"]) == [{"asset_id": "Control Station", "name": "Control Station"}]
    assert graph.neighbors(matches[0]["asset_id"], 2, 0) == {"rows": [], "next_offset": None}
    assert graph.search(["unknown-asset"]) == []


def test_neighbor_pages_return_stable_global_rows_without_source_provenance(synthetic_graph):
    root, _ = synthetic_graph
    graph = FullGraph.from_root(root)
    one = graph.neighbors("Control Station", 1, 0)
    first = graph.neighbors("Control Station", 2, 0)
    last = graph.neighbors("Control Station", 2, PAGE_SIZE)
    assert one["next_offset"] is None
    assert len(one["rows"]) == 1
    assert len(first["rows"]) == PAGE_SIZE and first["next_offset"] == PAGE_SIZE
    assert len(last["rows"]) == 2 and last["next_offset"] is None
    rows = first["rows"] + last["rows"]
    assert rows == graph.neighbors("Link Hub", 1, 0)["rows"] + graph.neighbors("Link Hub", 1, PAGE_SIZE)["rows"]
    assert one["rows"][0] in rows
    assert [row["id"] for row in rows] == [f"K{i}" for i in range(1, 11)]
    assert all(row["relation"] == "connected_to" and row.keys() == {"id", "subject", "relation", "object"} for row in rows)
    assert "https://" not in json.dumps(rows)
    assert graph.neighbors("Control Station", 2, OFFSETS[-1]) == {"rows": [], "next_offset": None}
    first["rows"][0]["subject"] = "client mutation"
    assert graph.neighbors("Control Station", 2, 0)["rows"][0]["subject"] != "client mutation"


@pytest.mark.parametrize("terms", [[], ["a"] * 4, ["  "], [12], ["q" * 81], "pump"])
def test_invalid_search_terms_fail_explicitly(synthetic_graph, terms):
    graph = FullGraph.from_root(synthetic_graph[0])
    with pytest.raises(ValueError, match="search"):
        graph.search(terms)


@pytest.mark.parametrize("arguments", [("unknown", 1, 0), ("Control Station", 3, 0), ("Control Station", True, 0),
                                       ("Control Station", 2, 1), ("Control Station", 2, 32)])
def test_invalid_neighbor_calls_fail_explicitly(synthetic_graph, arguments):
    graph = FullGraph.from_root(synthetic_graph[0])
    with pytest.raises(ValueError, match="lookup"):
        graph.neighbors(*arguments)


def test_rejects_changed_source_digest(synthetic_graph):
    root, _ = synthetic_graph
    with (root / "AML.ttl").open("a", encoding="utf-8") as source:
        source.write("\n# modified snapshot\n")
    with pytest.raises(ValueError, match="frozen AML source"):
        FullGraph.from_root(root)


def test_all_development_references_resolve_in_the_complete_frozen_graph():
    fixture = ROOT / "benchmark" / "project_cases.json"
    provenance = ROOT / "benchmark" / "project_sources.json"
    if not fixture.is_file() or not provenance.is_file():
        pytest.skip("Generate the optional project fixtures with python -m benchmark.project_cases.")
    graph = FullGraph.from_root(ROOT)
    cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]
    aliases = {case["target"] for case in cases} | {impact["asset"] for case in cases for impact in case["reference"]["impacts"]}
    matches = [graph.search([alias]) for alias in sorted(aliases)]
    assert sum(bool(rows) and rows[0]["asset_id"] == alias for alias, rows in zip(sorted(aliases), matches)) == len(aliases)
    assert graph.asset_count == 260
    assert graph.edge_count == 226

    matching_scopes = 0
    for case in cases:
        rows = []
        offset = 0
        while offset is not None:
            page = graph.neighbors(case["target"], 2, offset)
            rows.extend(page["rows"])
            offset = page["next_offset"]
        actual = {frozenset((row["subject"], row["object"])) for row in rows}
        frozen_scope = {frozenset((row["subject"], row["object"])) for row in case["graph_facts"]}
        matching_scopes += actual == frozen_scope
    assert matching_scopes == len(cases)
