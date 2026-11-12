"""Bounded local access to the untouched reference ontology.

This tool supplies query-writing documentation, never observed graph evidence.
All returned domain text is copied from ontology.py at logical section boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from types import MappingProxyType

from .ontology import AML_ONTOLOGY_CONTEXT, EC_ONTOLOGY_CONTEXT, KG_LINKS_ONTOLOGY_CONTEXT


MAX_SCHEMA_CHARS = 12_000
_HEADER = (
    "LOCAL REFERENCE SCHEMA, not retrieved graph evidence. "
    "The compact prompt's mandatory semantic corrections take precedence. "
    "Examples are illustrative: replace placeholders with verified resources; "
    "do not treat example identifiers or labels as current graph facts. "
    "This text creates no Qn:Rn evidence references.\n"
)


@dataclass(frozen=True)
class SchemaTopic:
    description: str
    source: str
    sections: tuple[str, ...]


def _headings(source: str) -> dict[str, str]:
    """Copy complete headed sections, including their complete query examples."""
    headings = list(re.finditer(r"(?m)^([A-Z][A-Z0-9 /-]+)\n={3,}\n", source))
    sections = {"PREAMBLE": source[:headings[0].start()].strip()}
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(source)
        sections[heading.group(1)] = source[heading.start():end].strip()
    return sections


def _between(source: str, start: str | None, end: str | None) -> str:
    left = source.index(start) if start is not None else 0
    right = source.index(end, left) if end is not None else len(source)
    return source[left:right].strip()


def _topics() -> dict[str, SchemaTopic]:
    aml = _headings(AML_ONTOLOGY_CONTEXT)
    topics: dict[str, SchemaTopic] = {}
    aml_groups = {
        "aml_overview": ("AML model structure and general semantic interpretation", ("PREAMBLE", "ENGINEERING MODEL STRUCTURE", "GENERAL RULE")),
        "aml_hierarchy": ("Flat membership, typed hierarchy and complete subtree examples", ("INSTANCE HIERARCHY", "ENGINEERING ELEMENT HIERARCHY", "SUBTREE QUERIES")),
        "aml_types": ("Engineering object types and SystemUnitClass references", ("ENGINEERING OBJECT TYPE", "FINDING ENGINEERING OBJECTS BY TYPE")),
        "aml_attributes": ("Direct/nested attributes, declarations, units and attribute-name queries", ("ATTRIBUTES", "FINDING ELEMENTS BY ATTRIBUTE")),
        "aml_numeric": ("Numeric comparison example with declared datatypes, conflicts and units", ("FINDING ELEMENTS BY ATTRIBUTE VALUE",)),
        "aml_constraints": ("Attribute types and constraints; sufficient evidence for conformance", ("ATTRIBUTE TYPES AND CONSTRAINTS",)),
        "aml_interfaces": ("ExternalInterface ownership and interface classes", ("INTERFACES",)),
        "aml_connectivity": ("InternalLink ownership and anchored one/two-hop examples", ("INTERNAL LINKS AND ENGINEERING CONNECTIVITY", "CONNECTIVITY OF A SPECIFIC ENGINEERING OBJECT", "ANCHORED CONNECTIVITY RETRIEVAL")),
        "aml_counts": ("Engineering model count queries", ("ENGINEERING MODEL COUNTS",)),
        "aml_strategy": ("Semantic query strategy, type distinctions and core paths", ("SEMANTIC QUERY STRATEGY FOR THE AGENT", "IMPORTANT SEMANTIC DISTINCTIONS", "CORE SEMANTIC PATHS")),
    }
    for key, (description, headings) in aml_groups.items():
        topics[key] = SchemaTopic(description, "AML_ONTOLOGY_CONTEXT", tuple(aml[name] for name in headings))

    ec = EC_ONTOLOGY_CONTEXT
    markers = (
        "Important AAS modeling rule:",
        "Important semantic rule:",
        "TechnicalDataCurrentState references the current technical-data state",
        "ReasonOfChange classifies WHY the change is required.",
        "Typical semantic path:",
        "Known working SPARQL pattern for finding deterministic engineering\nchange records:",
        "Known working semantic pattern for reading the ordered AML target reference:",
        "Known working pattern for reading resolved current/new technical properties:",
    )
    pieces = tuple(_between(ec, markers[i - 1] if i else None, markers[i] if i < len(markers) else None) for i in range(len(markers) + 1))
    ec_groups = {
        "aas_change_structure": ("Deterministic change operations and complete AAS field hierarchy", (0, 1)),
        "aas_classification": ("Reason/item classification systems, versions, reason codes and record fields", (0, 4, 5)),
        "aas_references": ("Ordered AAS keys, File/Submodel destinations and AML target resolution", (1, 2)),
        "aas_states": ("Technical states, relation-list endpoints and state comparison semantics", (3, 8)),
        "aas_record_queries": ("Exact AAS list, index and operation retrieval query examples", (6,)),
        "aas_reference_query": ("Exact ordered AML target Reference/Key query example", (7,)),
    }
    for key, (description, indices) in ec_groups.items():
        topics[key] = SchemaTopic(description, "EC_ONTOLOGY_CONTEXT", tuple(pieces[index] for index in indices))
    topics["cross_model_links"] = SchemaTopic(
        "Explicit correspondence, match provenance and containing AAS submodel retrieval",
        "KG_LINKS_ONTOLOGY_CONTEXT", (KG_LINKS_ONTOLOGY_CONTEXT.strip(),),
    )
    return topics


SCHEMA_TOPICS = MappingProxyType(_topics())


def _catalog(reason: str = "Choose a named topic; no reference text was omitted mid-section.") -> str:
    return _HEADER + json.dumps({"message": reason, "topics": {key: value.description for key, value in SCHEMA_TOPICS.items()}}, ensure_ascii=False, separators=(",", ":"))


def lookup_schema(topic: str) -> str:
    """Read local reference documentation for one topic without querying the graph.

    Topics: aml_overview, aml_hierarchy, aml_types, aml_attributes, aml_numeric,
    aml_constraints, aml_interfaces, aml_connectivity, aml_counts, aml_strategy,
    aas_change_structure, aas_classification, aas_references, aas_states,
    aas_record_queries, aas_reference_query, cross_model_links. Use catalog for
    the topic list. Domain text is copied from the reference ontology, not graph
    evidence. Replies are bounded to 12000 characters at logical boundaries.
    """
    key = topic.strip().casefold().replace("-", "_").replace(" ", "_") if isinstance(topic, str) else ""
    selected = SCHEMA_TOPICS.get(key)
    if selected is None:
        return _catalog()
    response = _HEADER + f"TOPIC: {key}\nSOURCE: llm4cia.ontology.{selected.source}\n\n" + "\n\n".join(selected.sections)
    if len(response) > MAX_SCHEMA_CHARS:
        return _catalog("The requested topic exceeds the reply budget. Select a narrower topic from the catalog; no partial example or section was returned.")
    return response
