"""Deterministic AAS change selection using explicit list indices and keys."""

from __future__ import annotations

import re
import json
from collections import defaultdict
from typing import Any
from urllib.parse import urlsplit

from rdflib import Literal, URIRef

from .graph import GraphClient
from .aas_vocab import CURRENT, PREDICATES, key_type, path, predicate_name


AAS = "https://admin-shell.io/aas/3/"
AAS_EXT = "https://admin-shell.io/aas/3/extended/"
AML = "https://w3id.org/hsu-aut/AutomationML#"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"


class ChangeSelectionError(ValueError):
    """A numbered selection cannot be resolved unambiguously from the graph."""


def _integer(term: dict[str, str] | None) -> int | None:
    value = (term or {}).get("value", "")
    return int(value) if re.fullmatch(r"\+?\d+", value) else None


def _iri(value: str) -> str:
    if (
        not isinstance(value, str)
        or not urlsplit(value).scheme
        or re.search(r'[\s<>"{}|^`\\]', value)
    ):
        raise ChangeSelectionError("Change data contains an invalid resource URI.")
    return URIRef(value).n3()


def _rows(result: dict[str, Any]) -> list[dict[str, dict[str, str]]]:
    return result.get("results", {}).get("bindings", [])


def _state_values(facts: list[dict[str, Any]]) -> tuple[dict[tuple[str, ...], list[dict[str, str]]], list[str]]:
    """Identify leaf values by explicit counterpart-relative AAS paths."""
    properties: dict[str, dict[str, list[dict[str, str]]]] = defaultdict(lambda: defaultdict(list))
    for fact in facts:
        name = predicate_name(fact["predicate"])
        if fact["object"] not in properties[fact["subject"]][name]:
            properties[fact["subject"]][name].append(fact["object"])
    containment = {"value", "submodelElement"}
    children, incoming = defaultdict(set), set()
    for subject, predicates in properties.items():
        for predicate in containment:
            for term in predicates[predicate]:
                if term.get("type") == "uri" and term["value"] in properties:
                    children[subject].add(term["value"])
                    incoming.add(term["value"])
    roots = [subject for subject, predicates in properties.items() if predicates["submodelElement"] and subject not in incoming]
    if len(roots) != 1:
        return {}, ["State values lack one unambiguous resolved technical submodel root."] if facts else []
    entries: dict[tuple[str, ...], list[tuple[str, list[dict[str, str]]]]] = defaultdict(list)
    warnings = []

    def walk(subject: str, path: tuple[str, ...], ancestors: set[str]):
        if subject in ancestors:
            warnings.append("A state containment cycle prevents complete path comparison.")
            return
        predicates = properties[subject]
        values = [term for term in predicates["value"] if term.get("type") in {"literal", "typed-literal"}]
        if values:
            entries[path].append((subject, values))
        for child in sorted(children[subject]):
            names = properties[child]["idShort"]
            indices = properties[child]["index"]
            if len(names) == 1 and names[0].get("value"):
                name = names[0]["value"]
            elif len(indices) == 1 and _integer(indices[0]) is not None:
                name = f"[{_integer(indices[0])}]"
            else:
                warnings.append("A state containment entry lacks an unambiguous idShort or list index.")
                continue
            walk(child, path + (name,), ancestors | {subject})

    walk(roots[0], (), set())
    values = {}
    for path, occurrences in entries.items():
        if len(occurrences) != 1 or len(occurrences[0][1]) != 1:
            warnings.append("A state property path has ambiguous subjects or values; comparison skipped.")
            continue
        values[path] = occurrences[0][1]
    return values, sorted(set(warnings))


def _state_differences(current: list[dict[str, Any]], changed: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    if not current or not changed:
        return [], []
    before, before_warnings = _state_values(current)
    after, after_warnings = _state_values(changed)
    if before_warnings or after_warnings:
        # An absent/ambiguous counterpart path must not masquerade as a
        # current_only/changed_only property difference.
        return [], sorted(set(before_warnings + after_warnings))
    differences = []
    for path in sorted(before.keys() | after.keys()):
        old, new = before.get(path, []), after.get(path, [])
        if json.dumps(old, sort_keys=True) != json.dumps(new, sort_keys=True):
            differences.append({
                "path": list(path), "current_values": old, "changed_values": new,
                "kind": "modified" if old and new else "current_only" if old else "changed_only",
            })
    return differences, sorted(set(before_warnings + after_warnings))


class AASChangeRepository:
    """Read change records without relying on serialization or query row order.

    User-facing number N means explicit AAS index N-1. Gaps in the metadata
    remain gaps; a missing record must never shift later record numbers.
    """

    def __init__(self, graph_client: GraphClient, max_depth: int = 8, max_facts: int = 1000):
        if not 1 <= max_depth <= 12 or max_facts < 1:
            raise ValueError("Change traversal requires depth 1..12 and a positive fact limit.")
        self.graph_client = graph_client
        self.max_depth = max_depth
        self.max_facts = max_facts

    def _execute(self, query: str, trace: list[str] | None = None) -> dict[str, Any]:
        if trace is not None:
            trace.append(query)
        return self.graph_client.execute(query)

    def _metadata(self, list_uri: str | None = None) -> list[dict[str, Any]]:
        restriction = f"VALUES ?list {{ {_iri(list_uri)} }}" if list_uri is not None else ""
        query = f"""
PREFIX aas: <{AAS}>
SELECT DISTINCT ?list ?record ?membership_predicate ?discovery_method ?index ?operation ?target ?current ?changed
WHERE {{
  {restriction}
  VALUES ?submodel_type {{ aas:Submodel <{CURRENT}Submodel> }}
  ?submodel a ?submodel_type ; {path('submodelElement')} ?list .
  ?list {path('idShort')} "ChangeRecords" ; ?membership_predicate ?record .
  VALUES ?membership_predicate {{ {' '.join(_iri(uri) for uri in PREDICATES['value'])} }}
  BIND(EXISTS {{
    VALUES ?submodel_name {{ "DeterministicEngineeringChange" "FormalizedEngineeringChange" }}
    ?submodel {path('idShort')} ?submodel_name .
  }} AS ?declared_change_submodel)
  FILTER(?declared_change_submodel || EXISTS {{
    ?submodel a <{CURRENT}Submodel> .
    ?list a <{CURRENT}SubmodelElementList> .
    ?record a <{CURRENT}SubmodelElementCollection> ; {path('value')} ?shape_operation, ?shape_item .
    ?shape_operation {path('idShort')} "ChangeType" ; {path('value')} ?shape_operation_value .
    VALUES ?shape_operation_value {{ "PATCH" "POST" "PUT" "DELETE" }}
    ?shape_item {path('idShort')} "ItemChange" .
  }})
  BIND(IF(?declared_change_submodel, "declared_change_submodel", "typed_record_structure") AS ?discovery_method)
  OPTIONAL {{ ?record {path('index')} ?index . }}
  OPTIONAL {{ ?record {path('value')} ?op . ?op {path('idShort')} "ChangeType" ; {path('value')} ?operation . }}
  OPTIONAL {{
    ?record {path('value')} ?item . ?item {path('idShort')} "ItemChange" .
    OPTIONAL {{ ?item {path('value')} ?targetElement . ?targetElement {path('idShort')} "AMLElement" ; {path('value')} ?target . }}
    OPTIONAL {{ ?item {path('value')} ?currentElement . ?currentElement {path('idShort')} "TechnicalDataCurrentState" ; {path('value')} ?current . }}
    OPTIONAL {{ ?item {path('value')} ?changedElement . ?changedElement {path('idShort')} "TechnicalDataChanges" ; {path('value')} ?changed . }}
  }}
}}
"""
        result = self._execute(query)
        records: dict[tuple[str, str], dict[str, Any]] = {}
        for row in _rows(result):
            if row.get("record", {}).get("type") != "uri" or row.get("list", {}).get("type") != "uri":
                raise ChangeSelectionError("Change lists and records need stable resource URIs for traceable selection.")
            key = (row["list"]["value"], row["record"]["value"])
            record = records.setdefault(key, {
                "uri": key[1], "list_uri": key[0], "_indices": [], "_types": [],
                "discovery_method": row.get("discovery_method", {}).get("value", ""),
                "target_terms": [], "_current": [], "_changed": [], "_membership_predicates": [],
                "_metadata_query": query,
            })
            for field, collection in (
                ("index", "_indices"), ("operation", "_types"), ("target", "target_terms"),
                ("current", "_current"), ("changed", "_changed"),
                ("membership_predicate", "_membership_predicates"),
            ):
                if field in row and row[field] not in record[collection]:
                    record[collection].append(dict(row[field]))
        for record in records.values():
            indices = record["_indices"]
            index = _integer(indices[0]) if len(indices) == 1 else None
            record["index"] = index
            record["number"] = index + 1 if index is not None else None
            types = record["_types"]
            record["type"] = types[0]["value"] if len(types) == 1 else None
        return sorted(records.values(), key=lambda record: (
            record["list_uri"], record["index"] is None,
            record["index"] if record["index"] is not None else 0, record["uri"],
        ))

    def _facts(self, root: str, trace: list[str] | None = None) -> tuple[list[dict[str, Any]], bool, list[str]]:
        # Traverse breadth first rather than a chain of optional paths. The
        # latter enumerates exponentially many duplicate paths in RDFLib.
        # Only explicit AAS containment, references and keys grow the frontier.
        traversable = {uri for name in ("value", "submodelElement", "key", "first", "second") for uri in PREDICATES[name]} | {AAS_EXT + "resolvesTo"}
        frontier, seen, facts, issues = {root}, set(), [], []
        for depth in range(self.max_depth + 1):
            frontier -= seen
            if not frontier:
                return facts, False, issues
            seen.update(frontier)
            values = " ".join(_iri(uri) for uri in sorted(frontier))
            result = self._execute(f"""
SELECT DISTINCT ?subject ?predicate ?object
WHERE {{ VALUES ?subject {{ {values} }} ?subject ?predicate ?object . }}
ORDER BY ?subject ?predicate ?object
LIMIT {self.max_facts - len(facts) + 1}
""", trace)
            next_frontier = set()
            for row in _rows(result):
                if len(facts) >= self.max_facts:
                    return facts, True, issues
                facts.append({"subject": row["subject"]["value"], "predicate": row["predicate"]["value"], "object": dict(row["object"])})
                if row["predicate"]["value"] in traversable:
                    if row["object"].get("type") == "uri":
                        next_frontier.add(row["object"]["value"])
                    elif row["object"].get("type") == "bnode":
                        # SPARQL _:labels are query variables, not persistent
                        # result identifiers. Never issue a follow-up query
                        # that could accidentally retrieve another node.
                        message = "A blank-node AAS containment/reference branch cannot be retrieved safely across SPARQL requests; skolemize blank nodes to stable IRIs before analysis."
                        if message not in issues:
                            issues.append(message)
            # AAS model references use an explicit Submodel key and the
            # target's Identifiable/id. Follow only a unique exact match;
            # the actual key/id facts remain the provenance, with no invented
            # resolvesTo edge added to source evidence.
            next_frontier.update(self._resolved_submodels(facts, trace))
            frontier = next_frontier - seen
        return facts, bool(frontier), issues

    def _resolved_submodels(self, facts: list[dict[str, Any]], trace: list[str] | None) -> set[str]:
        members = defaultdict(set)
        for fact in facts:
            if predicate_name(fact["predicate"]) == "key":
                members[fact["subject"]].add(fact["object"].get("value"))
        references = set(members)
        keys = self._keys([{"type": "uri", "value": uri} for uri in references], facts)
        grouped = defaultdict(list)
        for key in keys:
            grouped[key["reference_uri"]].append(key)
        identifiers = {entries[0]["value"]["value"] for reference, entries in grouped.items()
                       if len(members[reference]) == len(entries) == 1 and entries[0]["index"] == 0
                       and key_type(entries[0]["type"], "Submodel")
                       and entries[0]["value"].get("type") in {"literal", "typed-literal"}}
        if not identifiers:
            return set()
        values = " ".join(Literal(value).n3() for value in sorted(identifiers))
        result = self._execute(f"""
SELECT DISTINCT ?identifier ?target WHERE {{
  VALUES ?identifier {{ {values} }}
  VALUES ?submodel_type {{ <{AAS}Submodel> <{CURRENT}Submodel> }}
  ?target a ?submodel_type ; {path('id')} ?identifier .
}} ORDER BY ?identifier ?target
""", trace)
        matches = defaultdict(set)
        for row in _rows(result):
            if row.get("target", {}).get("type") == "uri":
                matches[row["identifier"]["value"]].add(row["target"]["value"])
        return {next(iter(targets)) for targets in matches.values() if len(targets) == 1}

    @staticmethod
    def _keys(terms: list[dict[str, str]], facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        objects: dict[str, dict[str, list[dict[str, str]]]] = defaultdict(lambda: defaultdict(list))
        for fact in facts:
            name = predicate_name(fact["predicate"])
            if fact["object"] not in objects[fact["subject"]][name]:
                objects[fact["subject"]][name].append(fact["object"])
        keys = []
        for term in terms:
            if term.get("type") != "uri":
                continue
            for key_term in objects[term["value"]]["key"]:
                properties = objects[key_term["value"]]
                indices = properties["index"]
                index = _integer(indices[0]) if len(indices) == 1 else None
                types = properties["keyType"]
                key_type = types[0]["value"] if len(types) == 1 else ""
                for value in properties["value"]:
                    keys.append({"uri": key_term["value"], "reference_uri": term["value"], "index": index, "type": key_type, "value": dict(value)})
        return sorted(keys, key=lambda key: (key["reference_uri"], key["index"] is None, key["index"] or 0, key["uri"]))

    def _targets(self, terms: list[dict[str, str]], keys: list[dict[str, Any]], trace: list[str] | None = None) -> tuple[list[str], list[dict[str, Any]], list[dict[str, Any]]]:
        candidates = [key["value"]["value"] for key in keys if key_type(key["type"], "FragmentReference")]
        candidates.extend(term["value"] for term in terms if term.get("type") in {"uri", "literal", "typed-literal"})
        if not candidates:
            return [], [], []
        values = " ".join(Literal(value).n3() for value in sorted(set(candidates)))
        # Match an explicit AML hasID or the exact known resource URI, never
        # concatenate a fragment to an assumed namespace or infer from labels.
        result = self._execute(f"""
PREFIX aml: <{AML}>
SELECT DISTINCT ?target
WHERE {{
  VALUES ?identifier {{ {values} }}
  ?target a aml:InternalElement ; aml:hasID ?id .
  FILTER(STR(?id) = STR(?identifier))
}}
""", trace)
        targets = {row["target"]["value"] for row in _rows(result)}
        methods = {target: {"explicit_hasID"} for target in targets}
        fragments = sorted({key["value"]["value"] for key in keys if key_type(key["type"], "FragmentReference") and key["value"].get("value")})
        if fragments:
            fragment_values = " ".join(Literal(value).n3() for value in fragments)
            fragment_result = self._execute(f"""
SELECT DISTINCT ?target WHERE {{
  VALUES ?fragment {{ {fragment_values} }}
  ?target a <{AML}InternalElement> .
  FILTER(STRAFTER(STR(?target), "#") = STR(?fragment))
}}
""", trace)
            for row in _rows(fragment_result):
                target = row["target"]["value"]
                targets.add(target)
                methods.setdefault(target, set()).add("exact_uri_fragment")
        direct_uris = []
        for value in candidates:
            try:
                direct_uris.append(_iri(value))
            except ChangeSelectionError:
                pass
        if direct_uris:
            direct = self._execute(f"SELECT DISTINCT ?target WHERE {{ VALUES ?target {{ {' '.join(direct_uris)} }} ?target a <{AML}InternalElement> . }}", trace)
            for row in _rows(direct):
                target = row["target"]["value"]
                targets.add(target)
                methods.setdefault(target, set()).add("exact_uri")
        if not targets:
            return [], [], []
        target_values = " ".join(_iri(target) for target in sorted(targets))
        identity = self._execute(f"""
SELECT DISTINCT ?target ?predicate ?object WHERE {{
  VALUES ?target {{ {target_values} }}
  VALUES ?predicate {{ <{AML}hasID> <{AML}hasName> <{RDF_TYPE}> }}
  ?target ?predicate ?object .
}} ORDER BY ?target ?predicate ?object
""", trace)
        rows = _rows(identity)
        facts = [{"subject": row["target"]["value"], "predicate": row["predicate"]["value"], "object": dict(row["object"])} for row in rows]
        resolutions = [{"uri": target, "match_methods": sorted(methods[target])} for target in sorted(targets)]
        return sorted(targets), facts, resolutions

    def _hydrate(self, metadata: dict[str, Any]) -> dict[str, Any]:
        record = {key: value for key, value in metadata.items() if not key.startswith("_")}
        trace = [metadata["_metadata_query"]]
        warnings = []
        blocking_warnings = []

        def warn(message: str, blocking: bool = False):
            warnings.append(message)
            if blocking:
                blocking_warnings.append(message)

        if record["index"] is None:
            warn("Record has missing, invalid or ambiguous aas:index metadata.")
        if record["type"] not in {"PATCH", "POST", "PUT", "DELETE"}:
            warn("Record has an unknown, missing or ambiguous change operation.", True)
        facts, truncated, traversal_issues = self._facts(record["uri"], trace)
        for membership in metadata.get("_membership_predicates") or [{"value": AAS + "value"}]:
            facts.append({"subject": record["list_uri"], "predicate": membership["value"], "object": {"type": "uri", "value": record["uri"]}})
        if truncated:
            warn("Record facts reached the traversal depth or fact limit.", True)
        for issue in traversal_issues:
            warn(issue, True)
        keys = self._keys(record["target_terms"], facts)
        record["target_keys"] = keys
        by_reference = defaultdict(list)
        for key in keys:
            by_reference[key["reference_uri"]].append(key)
        valid_keys = []
        for reference_keys in by_reference.values():
            indices = [key["index"] for key in reference_keys]
            fragments = [key for key in reference_keys if key_type(key["type"], "FragmentReference")]
            if (
                any(index is None for index in indices)
                or len(set(indices)) != len(indices)
                or len(fragments) != 1
                or fragments[0]["index"] != max(indices)
            ):
                warn("AMLElement reference has missing or ambiguous ordered fragment keys.", True)
                continue
            valid_keys.extend(reference_keys)
        target_uris, target_facts, target_resolutions = self._targets(record["target_terms"], valid_keys, trace)
        record["target_uris"] = target_uris
        record["target_resolutions"] = target_resolutions
        if len(target_uris) != 1:
            warn("AML target is missing or ambiguous; no unique correspondence is established.", True)
        for fact in target_facts:
            if fact not in facts:
                facts.append(fact)
        record["facts"] = facts
        relation_lists = {fact["subject"] for fact in facts if predicate_name(fact["predicate"]) == "idShort" and fact["object"].get("value") == "AMLRelationsList"}
        record["relation_lists"] = [{
            "uri": uri,
            "members": [fact["object"] for fact in facts if fact["subject"] == uri and predicate_name(fact["predicate"]) == "value"],
            "fully_retrieved": not truncated and not traversal_issues,
        } for uri in sorted(relation_lists)]
        for relation_list in record["relation_lists"]:
            relation_list["member_count"] = len(relation_list["members"])
        record["state_requirements"] = {
            "current_state": record["type"] in {"PATCH", "PUT"},
            "changed_state": record["type"] in {"PATCH", "PUT", "POST"},
        }
        for field, metadata_field in (("current_state", "_current"), ("changed_state", "_changed")):
            field_facts = []
            required = record["state_requirements"][field]
            for term in metadata[metadata_field]:
                if term.get("type") != "uri":
                    warn(f"{field} contains a literal instead of a reference resource.", required)
                    continue
                branch, limited, branch_issues = self._facts(term["value"], trace)
                if limited:
                    warn(f"{field} reached the traversal depth or fact limit.", True)
                for issue in branch_issues:
                    if issue not in warnings:
                        warn(issue, True)
                for fact in branch:
                    if fact not in field_facts:
                        field_facts.append(fact)
            record[field] = field_facts
            if required and field_facts:
                _, field_path_warnings = _state_values(field_facts)
                for issue in field_path_warnings:
                    if issue not in blocking_warnings:
                        warn(issue, True)
            if metadata[metadata_field]:
                named = {fact["subject"] for fact in field_facts if predicate_name(fact["predicate"]) == "idShort"}
                if not any(fact["subject"] in named and predicate_name(fact["predicate"]) == "value" and fact["object"].get("type") in {"literal", "typed-literal"} for fact in field_facts):
                    warn(f"{field} reference has no resolved technical property values in the available graph.", required)
            elif required:
                warn(f"{record['type']} requires explicit resolved {field} information.", True)
        record["warnings"] = warnings
        differences, difference_warnings = _state_differences(record["current_state"], record["changed_state"])
        record["state_differences"] = differences
        record["warnings"].extend(issue for issue in difference_warnings if issue not in record["warnings"])
        if all(record["state_requirements"].values()):
            blocking_warnings.extend(issue for issue in difference_warnings if issue not in blocking_warnings)
        record["blocking_warnings"] = blocking_warnings
        record["retrieval_queries"] = trace
        return record

    def list_records(self, list_uri: str | None = None) -> list[dict[str, Any]]:
        return [self._hydrate(record) for record in self._metadata(list_uri)]

    def select(self, numbers: list[int] | None = None, list_uri: str | None = None) -> list[dict[str, Any]]:
        records = self._metadata(list_uri)
        if not records:
            raise ChangeSelectionError("No deterministic engineering change records were found.")
        if numbers is None:
            return [self._hydrate(record) for record in records]
        if not numbers or any(isinstance(number, bool) or not isinstance(number, int) or number <= 0 for number in numbers):
            raise ChangeSelectionError("Change numbers must be positive one-based integers.")
        if len({record["list_uri"] for record in records}) != 1:
            raise ChangeSelectionError("Numbered selection is ambiguous across multiple ChangeRecords lists; specify list_uri.")
        if any(record["index"] is None for record in records):
            raise ChangeSelectionError("Numbered selection requires one valid aas:index for every record.")
        by_number = {record["number"]: record for record in records}
        if len(by_number) != len(records):
            raise ChangeSelectionError("Duplicate aas:index metadata makes numbered selection ambiguous.")
        missing = sorted(set(numbers) - by_number.keys())
        if missing:
            raise ChangeSelectionError(f"Requested change numbers are absent from explicit list indices: {missing}.")
        return [self._hydrate(by_number[number]) for number in sorted(set(numbers))]
