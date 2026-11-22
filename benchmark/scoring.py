"""Validate the frozen probe references and score typed impact claims."""

from collections import defaultdict
import re
from typing import Any, Iterable


_KINDS = {"direct", "indirect"}
_STATUSES = {"complete", "insufficient_evidence"}
_CATEGORIES = {"parameter", "structural", "composite"}
ImpactKey = tuple[str, str]
Proofs = dict[ImpactKey, set[frozenset[str]]]


def _object(value: Any, fields: set[str], name: str) -> None:
    if not isinstance(value, dict) or value.keys() != fields:
        raise ValueError(f"{name} must have exactly these fields: {', '.join(sorted(fields))}.")


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} must be a nonempty string without surrounding whitespace.")
    return value


def _items(value: Any, name: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list.")
    return value


def _impacts(value: Any, name: str) -> dict[ImpactKey, set[str]]:
    impacts = {}
    assets = set()
    for index, item in enumerate(_items(value, name), start=1):
        position = f"{name}[{index}]"
        _object(item, {"asset", "kind", "evidence_ids"}, position)
        asset = _text(item["asset"], f"{position}.asset")
        kind = _text(item["kind"], f"{position}.kind")
        if kind not in _KINDS:
            raise ValueError(f"{position}.kind must be direct or indirect.")
        if asset in assets:
            raise ValueError(f"{name} contains duplicate asset {asset}.")
        assets.add(asset)
        citations = _items(item["evidence_ids"], f"{position}.evidence_ids")
        evidence = {_text(citation, f"{position}.evidence_ids entry") for citation in citations}
        if len(evidence) != len(citations):
            raise ValueError(f"{position}.evidence_ids contains duplicate IDs.")
        impacts[(asset, kind)] = evidence
    return impacts


def _dependency_proofs(target: str, facts: Iterable[dict[str, str]], relation: str) -> Proofs:
    """Find every shortest source proof of length one or two."""
    dependents = defaultdict(list)
    for fact in facts:
        if fact["relation"] != relation:
            continue
        subject, obj, fact_id = (fact[key] for key in ("subject", "object", "id"))
        dependents[obj].append((subject, fact_id))
        if relation == "connected_to" and subject != obj:
            dependents[subject].append((obj, fact_id))

    direct = [(asset, proof_id) for asset, proof_id in dependents[target] if asset != target]
    direct_assets = {asset for asset, _ in direct}
    proofs = defaultdict(set)
    for intermediary, first_id in direct:
        proofs[(intermediary, "direct")].add(frozenset({first_id}))
        for asset, second_id in dependents[intermediary]:
            if asset != target and asset not in direct_assets:
                proofs[(asset, "indirect")].add(frozenset({first_id, second_id}))
    return dict(proofs)


def _evidence_proves(cited: set[str], paths: Iterable[frozenset[str]]) -> bool:
    supported = set()
    for path in paths:
        if path <= cited:
            supported.update(path)
    return bool(supported) and cited == supported


def _case_facts(case: dict[str, Any]) -> list[dict[str, str]]:
    facts = []
    fact_ids = set()
    triples = set()
    for key, prefix in (("local_facts", "L"), ("graph_facts", "G")):
        name = f"{case['id']}.{key}"
        for fact in _items(case[key], name):
            _object(fact, {"id", "subject", "relation", "object"}, f"{name} row")
            fact_id = _text(fact["id"], f"{name}.id")
            if not re.fullmatch(f"{prefix}[1-9][0-9]*", fact_id) or fact_id in fact_ids:
                raise ValueError(f"{name} contains a duplicate or invalid fact ID: {fact_id}.")
            fact_ids.add(fact_id)
            triple = tuple(_text(fact[field], f"{name}.{field}") for field in ("subject", "relation", "object"))
            if triple in triples:
                raise ValueError(f"{name} repeats the triple for {fact_id}.")
            triples.add(triple)
            facts.append(fact)
    return facts


def validate_fixture(document: Any, relation: str = "depends_on") -> None:
    """Check that the expected results agree with the full fixture facts."""
    if relation not in {"depends_on", "connected_to"}:
        raise ValueError("Unknown source relation for the benchmark fixture.")
    _object(document, {"schema_version", "cases"}, "Fixture")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise ValueError("Fixture schema_version must be 1.")
    cases = _items(document["cases"], "Fixture cases")
    if not cases:
        raise ValueError("Fixture must contain at least one case.")

    case_ids = set()
    id_pattern = r"EC[0-9]{2}" if relation == "connected_to" else r"B[0-9]{2,}"
    for case in cases:
        _object(case, {"id", "title", "category", "request", "target", "local_facts", "graph_facts", "reference"}, "Case")
        case_id = _text(case["id"], "Case ID")
        if not re.fullmatch(id_pattern, case_id) or case_id in case_ids:
            raise ValueError(f"Fixture contains a duplicate or invalid case ID: {case_id}.")
        case_ids.add(case_id)
        for field in ("title", "request", "target"):
            _text(case[field], f"{case_id}.{field}")
        if _text(case["category"], f"{case_id}.category") not in _CATEGORIES:
            raise ValueError(f"{case_id}.category must be parameter, structural, or composite.")

        facts = _case_facts(case)
        reference = case["reference"]
        _object(reference, {"impacts", "note"}, f"{case_id}.reference")
        _text(reference["note"], f"{case_id}.reference.note")
        expected = _impacts(reference["impacts"], f"{case_id}.reference.impacts")
        proofs = _dependency_proofs(case["target"], facts, relation)
        if expected.keys() != proofs.keys():
            raise ValueError(f"{case_id} reference impacts differ from the dependency paths.")
        for impact, evidence in expected.items():
            if not _evidence_proves(evidence, proofs[impact]):
                raise ValueError(f"{case_id} reference citations do not prove {impact[0]} as {impact[1]}.")


def score_answer(answer: Any, case: dict[str, Any], visible_facts: Iterable[dict[str, str]],
                 relation: str = "depends_on") -> dict[str, Any]:
    """Score asset and kind pairs against the full reference, citations against visible rows."""
    _object(answer, {"target", "impacts", "status"}, "Answer")
    target = _text(answer["target"], "Answer target")
    status = _text(answer["status"], "Answer status")
    if status not in _STATUSES:
        raise ValueError("Answer status must be complete or insufficient_evidence.")
    predicted = _impacts(answer["impacts"], "Answer impacts")
    expected = _impacts(case["reference"]["impacts"], "Reference impacts")
    target_correct = target == case["target"]
    true_positives = len(predicted.keys() & expected.keys())
    false_positives = len(predicted) - true_positives
    false_negatives = len(expected) - true_positives
    total = len(predicted) + len(expected)

    visible_paths = _dependency_proofs(case["target"], visible_facts, relation)
    evidence_valid_count = sum(
        _evidence_proves(evidence, visible_paths.get(impact, ()))
        for impact, evidence in predicted.items()
    )
    return {
        "target_correct": target_correct,
        "exact_match": target_correct and predicted.keys() == expected.keys(),
        "precision": true_positives / len(predicted) if predicted else float(not expected),
        "recall": true_positives / len(expected) if expected else 1.0,
        "f1": 2 * true_positives / total if total else 1.0,
        "evidence_valid_rate": evidence_valid_count / len(predicted) if predicted else None,
        "evidence_valid_count": evidence_valid_count,
        "status": status,
        "predicted_count": len(predicted),
        "expected_count": len(expected),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
    }


def provable_reference_count(case: dict[str, Any], facts: Iterable[dict[str, str]], relation: str) -> int:
    """Count reference endpoints supported by any qualifying visible path."""
    expected = {(impact["asset"], impact["kind"]) for impact in case["reference"]["impacts"]}
    return len(expected & _dependency_proofs(case["target"], facts, relation).keys())
