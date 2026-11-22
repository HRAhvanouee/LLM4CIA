"""Rebuild the benchmark's reviewed development cases from frozen AAS and AML RDF."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from urllib.parse import unquote

from rdflib import Graph, Literal, RDF, URIRef

from llm4cia.changes import _state_values
from scripts.evaluate_scenarios import (
    AML,
    PROJECT_ROOT,
    EvaluationInputError,
    checked_source,
    digest,
    load_manifest,
    load_source_review,
    preflight,
)


CASE_TITLES = {
    "EC01": "Pump state adjustment",
    "EC03": "Reactor speed adjustment",
    "EC04": "Pipe pressure increase",
    "EC05": "Pump voltage addition",
    "EC08": "Tank sensor replacement",
    "EC27": "Valve state adjustment",
    "EC30": "Pipe removal",
    "EC43": "Tank capacity, material and level",
    "EC45": "Control valve replacement",
    "EC48": "Tank capacity and material addition",
}
CATEGORIES = {"C1": "parameter", "C2": "structural", "C3": "composite"}
MANIFEST = Path("evaluation/scenarios.json")
REVIEW = Path("evaluation/development-source-review.json")


def _only_uri(values, label: str) -> URIRef:
    terms = set(values)
    if len(terms) != 1:
        raise EvaluationInputError(f"Expected one {label}.")
    term = next(iter(terms))
    if not isinstance(term, URIRef):
        raise EvaluationInputError(f"Expected a URI for {label}.")
    return term


def _connectivity(graph: Graph) -> tuple[dict, dict]:
    """Project typed, uniquely owned interface links into undirected asset pairs."""
    link_sources = defaultdict(list)
    neighbors = defaultdict(set)
    for link in sorted(set(graph.subjects(RDF.type, AML.InternalLink))):
        if not isinstance(link, URIRef):
            raise EvaluationInputError("Expected a URI for a typed AML InternalLink.")
        endpoints = []
        for side, predicate in (("A", AML.hasRefPartnerSideA), ("B", AML.hasRefPartnerSideB)):
            interface = _only_uri(graph.objects(link, predicate), f"side {side} of {link}")
            if (interface, RDF.type, AML.ExternalInterface) not in graph:
                raise EvaluationInputError(f"AML link {link} has an untyped interface on side {side}.")
            owner = _only_uri(
                (asset for asset in graph.subjects(AML.hasInterface, interface)
                 if (asset, RDF.type, AML.InternalElement) in graph),
                f"typed owner of {interface}",
            )
            endpoints.append((str(interface), str(owner)))
        (interface_a, owner_a), (interface_b, owner_b) = endpoints
        if owner_a == owner_b:
            continue
        pair = tuple(sorted((owner_a, owner_b)))
        link_sources[pair].append({
            "internal_link_uri": str(link),
            "side_a": {"interface_uri": interface_a, "owner_uri": owner_a},
            "side_b": {"interface_uri": interface_b, "owner_uri": owner_b},
        })
        neighbors[owner_a].add(owner_b)
        neighbors[owner_b].add(owner_a)
    return dict(link_sources), dict(neighbors)


def _asset_labels(graph: Graph) -> tuple[dict[str, str], dict[str, list[str]]]:
    names = {}
    base_labels = {}
    for asset in graph.subjects(RDF.type, AML.InternalElement, unique=True):
        if not isinstance(asset, URIRef):
            continue
        values = sorted({str(name) for name in graph.objects(asset, AML.hasName) if isinstance(name, Literal)})
        uri = str(asset)
        names[uri] = values
        label = " ".join(values[0].split()) if len(values) == 1 else ""
        base_labels[uri] = label or unquote(uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1])
    counts = Counter(base_labels.values())
    labels = {
        uri: label if counts[label] == 1 else f"{label} [{digest(uri.encode('utf-8'))[:8]}]"
        for uri, label in base_labels.items()
    }
    if len(set(labels.values())) != len(labels):
        raise EvaluationInputError("Compact AML asset labels must resolve uniquely.")
    return labels, names


def _format_term(term: dict[str, str]) -> str:
    value = json.dumps(term["value"], ensure_ascii=False)
    if term.get("xml:lang"):
        return f"{value}@{term['xml:lang']}"
    datatype = term.get("datatype")
    if datatype:
        datatype = datatype.replace("http://www.w3.org/2001/XMLSchema#", "xsd:")
        return f"{value} ({datatype})"
    return value


def _record_facts(case_id: str, target: str, records: list[dict]) -> tuple[list[dict], list[dict]]:
    facts = []
    sources = []

    def append(record: dict, relation: str, value: str, **source) -> None:
        fact_id = f"L{len(facts) + 1}"
        subject = f"{case_id} change {record['number']}"
        facts.append({"id": fact_id, "subject": subject, "relation": relation, "object": value})
        sources.append({"id": fact_id, "record_uri": record["uri"], **source})

    for record in sorted(records, key=lambda record: record["number"]):
        append(record, "operation", record["type"], field="type")
        append(record, "target_asset", target, field="target_uris", target_uri=record["target_uris"][0])
        for field in ("current_state", "changed_state"):
            values, warnings = _state_values(record[field])
            if warnings and record["state_requirements"][field]:
                raise EvaluationInputError(f"{case_id} has ambiguous required {field} values.")
            for path, terms in sorted(values.items()):
                term = terms[0]
                append(record, f"{field} / {' / '.join(path)}", _format_term(term),
                       field=field, state_path=list(path), source_term=term)
    return facts, sources


def _case_graph(target: str, labels: dict[str, str], link_sources: dict, neighbors: dict) -> tuple:
    one_link = neighbors.get(target, set())
    two_links = {asset for middle in one_link for asset in neighbors[middle]} - one_link - {target}
    pairs = sorted({tuple(sorted((owner, other)))
                    for owner in one_link | {target} for other in neighbors.get(owner, ())})
    pair_ids = {pair: f"G{index}" for index, pair in enumerate(pairs, start=1)}
    facts = [{"id": pair_ids[pair], "subject": labels[pair[0]], "relation": "connected_to", "object": labels[pair[1]]}
             for pair in pairs]
    provenance = [{"id": pair_ids[pair], "asset_uris": list(pair), "aml_internal_links": link_sources[pair]}
                  for pair in pairs]

    def edge(a: str, b: str) -> str:
        return pair_ids[tuple(sorted((a, b)))]

    impacts = [{"asset": labels[asset], "kind": "direct", "evidence_ids": [edge(target, asset)]}
               for asset in sorted(one_link, key=labels.__getitem__)]
    for asset in sorted(two_links, key=labels.__getitem__):
        middle = min(neighbors[asset] & one_link, key=labels.__getitem__)
        impacts.append({"asset": labels[asset], "kind": "indirect", "evidence_ids": [edge(target, middle), edge(middle, asset)]})
    return facts, provenance, impacts, one_link, two_links


def extract(root: Path = PROJECT_ROOT) -> tuple[dict, dict]:
    manifest_path = root / MANIFEST
    manifest, selected = load_manifest(manifest_path, "development", ",".join(CASE_TITLES))
    review, review_hash = load_source_review(root / REVIEW, manifest_path, manifest)
    if not review_hash or any(case["id"] not in review for case in selected):
        raise EvaluationInputError("All selected development cases require a matching source review.")
    support = manifest["supporting_graphs"]
    aml = next((entry for entry in support if entry["path"] == "AML.ttl"), None)
    if aml is None:
        raise EvaluationInputError("The frozen support graphs must include AML.ttl.")
    graph = Graph().parse(checked_source(root, aml), format="turtle")
    link_sources, neighbors = _connectivity(graph)
    labels, source_names = _asset_labels(graph)
    dataset = {"schema_version": 1, "cases": []}
    sources = {
        "schema_version": 1,
        "manifest": {"path": MANIFEST.as_posix(), "sha256": digest(manifest_path.read_bytes())},
        "development_source_review": {"path": REVIEW.as_posix(), "sha256": review_hash},
        "supporting_graphs": support,
        "reference_rule": {
            "source": "AML.ttl",
            "edge": "Undirected, nonself asset pair derived from a typed InternalLink with one typed ExternalInterface per side and one typed InternalElement owner per interface.",
            "scope": "Every edge incident to the baseline selected asset or an immediate neighbor. Distances are shortest paths of one or two edges.",
            "interpretation": "Candidate engineering connectivity in the baseline AML snapshot. No causal or post-change claim.",
        },
        "cases": [],
    }
    for entry in selected:
        case_id = entry["id"]
        reviewed = review[case_id]
        case = {**entry, "source_conflicts": reviewed["source_conflicts"], "request_origin": "frozen_workbook_row"}
        _, records, metadata = preflight(root, case, support, None)
        if metadata["source_validation"] != "passed":
            raise EvaluationInputError(f"{case_id} did not pass source preflight.")
        if not metadata["change_indices"]:
            raise EvaluationInputError(f"{case_id} must have unique, explicit numbered records.")
        if any(len(record.get("target_uris", ())) != 1 for record in records):
            raise EvaluationInputError(f"Every selected {case_id} record must have one resolved AML target.")
        targets = {record["target_uris"][0] for record in records}
        if len(targets) != 1:
            raise EvaluationInputError(f"{case_id} must have exactly one resolved AML target.")
        target_uri = next(iter(targets))
        if target_uri not in labels:
            raise EvaluationInputError(f"{case_id} target must be a typed InternalElement in frozen AML.")
        target = labels[target_uri]
        local_facts, local_sources = _record_facts(case_id, target, records)
        graph_facts, graph_sources, impacts, direct, indirect = _case_graph(target_uri, labels, link_sources, neighbors)
        note = (f"Baseline AML connectivity for {target} has {len(direct)} immediate and "
                f"{len(indirect)} additional two-link neighbors through typed InternalLinks.")
        dataset["cases"].append({
            "id": case_id, "title": CASE_TITLES[case_id], "category": CATEGORIES[entry["category"]],
            "request": metadata["request"].strip(), "target": target,
            "local_facts": local_facts, "graph_facts": graph_facts,
            "reference": {"impacts": impacts, "note": note},
        })
        sources["cases"].append({
            "id": case_id, "category": entry["category"], "template_group": entry["group_id"],
            "snapshot": {"path": entry["path"], "sha256": entry["sha256"]},
            "workbook_row": entry["workbook_row"], "target_uri": target_uri,
            "change_list_uri": metadata["change_list_uri"],
            "change_records": sorted(metadata["records"], key=lambda record: record["number"]),
            "coverage": {"direct": len(direct), "indirect": len(indirect), "asset_pairs": len(graph_facts), "truncated": False},
            "assets": [{"label": labels[uri], "uri": uri, "aml_names": source_names[uri]}
                       for uri in sorted(direct | indirect | {target_uri}, key=labels.__getitem__)],
            "local_fact_sources": local_sources, "graph_fact_sources": graph_sources,
        })
    return dataset, sources


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify that both stored files match exact source extraction.")
    args = parser.parse_args(argv)
    try:
        dataset, sources = extract()
        for name, document in (("project_cases.json", dataset), ("project_sources.json", sources)):
            path = PROJECT_ROOT / "benchmark" / name
            serialized = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
            if args.check:
                if path.read_text(encoding="utf-8") != serialized:
                    raise EvaluationInputError(f"{name} differs from exact source extraction.")
            else:
                path.write_text(serialized, encoding="utf-8", newline="\n")
    except (EvaluationInputError, OSError) as error:
        parser.exit(1, f"{error}\n")
    case_ids = ", ".join(case["id"] for case in dataset["cases"])
    print(f"{'Verified' if args.check else 'Extracted'} {len(dataset['cases'])} reviewed development cases ({case_ids}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
