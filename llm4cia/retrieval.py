"""Deterministic schema-based retrieval for already resolved change targets.

These tasks establish graph context, not physical propagation. Informational
requests or unresolved targets retain the agent planner and query fallback.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .evidence import is_resource_uri


AML = "https://w3id.org/hsu-aut/AutomationML#"


@dataclass(frozen=True)
class RetrievalTask:
    purpose: str
    query: str


def standard_plan(records: list[dict[str, Any]]) -> list[RetrievalTask] | None:
    if not records or any(len(record.get("target_uris", [])) != 1 for record in records):
        return None
    targets = sorted({record["target_uris"][0] for record in records})
    if not all(is_resource_uri(uri) for uri in targets):
        return None
    anchors = "VALUES ?target { " + " ".join(f"<{uri}>" for uri in targets) + " }"
    prefix = f"PREFIX aml: <{AML}>\n"
    return [
        RetrievalTask("Explicit outgoing/incoming facts of every selected target, including identity and direct hierarchy; no inferred effects.", prefix + f"""
SELECT DISTINCT ?target ?targetName ?direction ?predicate ?related ?relatedName ?relatedType WHERE {{
  {{ {anchors} ?target ?predicate ?related . BIND("OUTGOING" AS ?direction) }}
  UNION
  {{ {anchors} ?related ?predicate ?target . BIND("INCOMING" AS ?direction) }}
  OPTIONAL {{ ?target aml:hasName ?targetName }}
  OPTIONAL {{ ?related aml:hasName ?relatedName }}
  OPTIONAL {{ ?related a ?relatedType }}
}} ORDER BY ?target ?direction ?predicate ?related
"""),
        RetrievalTask("Technical attribute containment for selected targets, retaining lexical values, RDF datatype, declared datatype and units separately.", prefix + f"""
SELECT DISTINCT ?target ?direct ?directName ?parent ?parentName ?attribute ?attributeName ?value ?rdfDatatype ?declaredType ?unit WHERE {{
  {anchors}
  ?target aml:hasAttribute ?direct .
  ?direct a aml:Attribute ; aml:hasPart* ?attribute .
  ?attribute a aml:Attribute .
  OPTIONAL {{ ?direct aml:hasName ?directName }}
  OPTIONAL {{ ?attribute aml:hasName ?attributeName }}
  OPTIONAL {{
    ?direct aml:hasPart* ?parent .
    ?parent a aml:Attribute ; aml:hasPart ?attribute .
    OPTIONAL {{ ?parent aml:hasName ?parentName }}
  }}
  OPTIONAL {{ ?attribute aml:hasAttributeValue ?value . BIND(DATATYPE(?value) AS ?rdfDatatype) }}
  OPTIONAL {{ ?attribute (aml:hasDataType|aml:hasAttributeDataType) ?declaredType }}
  OPTIONAL {{ ?attribute aml:hasUnitName ?unit }}
}} ORDER BY ?target ?direct ?parent ?attribute
"""),
        RetrievalTask("Explicit typed InternalElement hierarchy. Each row is subject(parent) --predicate(hasPart)--> object(child); target is only the scope anchor. Shared-parent siblings are not parent/child or a propagation path. Attribute containment is separate.", prefix + f"""
SELECT DISTINCT ?target ?parent ?parentName ?child ?childName ?subject ?predicate ?object WHERE {{
  {{
    {anchors} ?target a aml:InternalElement .
    ?child a aml:InternalElement ; aml:hasPart* ?target .
    ?parent a aml:InternalElement ; aml:hasPart ?child .
  }} UNION {{
    {anchors} ?target a aml:InternalElement ; aml:hasPart* ?parent .
    ?parent a aml:InternalElement ; aml:hasPart ?child .
    ?child a aml:InternalElement .
  }}
  OPTIONAL {{ ?parent aml:hasName ?parentName }}
  OPTIONAL {{ ?child aml:hasName ?childName }}
  BIND(?parent AS ?subject)
  BIND(aml:hasPart AS ?predicate)
  BIND(?child AS ?object)
}} ORDER BY ?target ?parent ?child
"""),
        RetrievalTask("Explicit InternalLink paths through typed interfaces and their element owners, up to two links from selected targets. These are candidate graph paths, not physical impact claims; longer requested paths require further retrieval.", prefix + f"""
SELECT DISTINCT ?target ?link ?interfaceA ?ownerA ?interfaceB ?ownerB ?neighbor ?neighborName
 ?secondLink ?secondInterfaceA ?secondOwnerA ?secondInterfaceB ?secondOwnerB ?secondNeighbor ?secondNeighborName WHERE {{
  {anchors}
  ?target a aml:InternalElement ; aml:hasInterface ?targetInterface .
  ?targetInterface a aml:ExternalInterface ; (^aml:hasRefPartnerSideA|^aml:hasRefPartnerSideB) ?link .
  ?link a aml:InternalLink ; aml:hasRefPartnerSideA ?interfaceA ; aml:hasRefPartnerSideB ?interfaceB .
  ?interfaceA a aml:ExternalInterface . ?interfaceB a aml:ExternalInterface .
  ?ownerA a aml:InternalElement ; aml:hasInterface ?interfaceA .
  ?ownerB a aml:InternalElement ; aml:hasInterface ?interfaceB .
  FILTER(?targetInterface = ?interfaceA || ?targetInterface = ?interfaceB)
  BIND(IF(?targetInterface = ?interfaceA, ?ownerB, ?ownerA) AS ?neighbor)
  FILTER(?neighbor != ?target)
  OPTIONAL {{ ?neighbor aml:hasName ?neighborName }}
  OPTIONAL {{
    ?neighbor aml:hasInterface ?middleInterface .
    ?middleInterface a aml:ExternalInterface ; (^aml:hasRefPartnerSideA|^aml:hasRefPartnerSideB) ?secondLink .
    ?secondLink a aml:InternalLink ; aml:hasRefPartnerSideA ?secondInterfaceA ; aml:hasRefPartnerSideB ?secondInterfaceB .
    ?secondInterfaceA a aml:ExternalInterface . ?secondInterfaceB a aml:ExternalInterface .
    ?secondOwnerA a aml:InternalElement ; aml:hasInterface ?secondInterfaceA .
    ?secondOwnerB a aml:InternalElement ; aml:hasInterface ?secondInterfaceB .
    FILTER(?middleInterface = ?secondInterfaceA || ?middleInterface = ?secondInterfaceB)
    BIND(IF(?middleInterface = ?secondInterfaceA, ?secondOwnerB, ?secondOwnerA) AS ?secondNeighbor)
    FILTER(?secondLink != ?link && ?secondNeighbor != ?neighbor && ?secondNeighbor != ?target)
    OPTIONAL {{ ?secondNeighbor aml:hasName ?secondNeighborName }}
  }}
}} ORDER BY ?target ?link ?neighbor ?secondLink ?secondNeighbor
"""),
        RetrievalTask("Per-target retrieval coverage for typed ExternalInterfaces and participating InternalLinks. Zero counts are explicit scoped negative evidence, not missing retrieval and not proof of no physical effect.", prefix + f"""
SELECT ?target (COUNT(DISTINCT ?interface) AS ?interfaceCount) (COUNT(DISTINCT ?link) AS ?internalLinkCount) WHERE {{
  {anchors}
  OPTIONAL {{
    ?target aml:hasInterface ?interface . ?interface a aml:ExternalInterface .
    OPTIONAL {{
      ?interface (^aml:hasRefPartnerSideA|^aml:hasRefPartnerSideB) ?link .
      ?link a aml:InternalLink .
    }}
  }}
}} GROUP BY ?target ORDER BY ?target
"""),
    ]
