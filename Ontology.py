
# ================================================================
#  ontology context
# ================================================================

# Shared AutomationML ontology knowledge supplied to the agents.
AML_ONTOLOGY_CONTEXT = """
The GraphDB repository contains an AutomationML-based engineering model
representing an engineering project.

The engineering model is represented using RDF resources in the namespace:

https://w3id.org/hsu-aut/AutomationML#

The main instantiated engineering structure is represented by an
AutomationML InstanceHierarchy named "EngineeringModel".

The engineering model should be interpreted semantically through the
relationships between engineering objects, their attributes, interfaces,
hierarchical parts, class references, and internal links.

============================================================
ENGINEERING MODEL STRUCTURE
===========================

The main engineering-model structure is:

InstanceHierarchy
└── EngineeringModel
└── InternalElement [0..*]
├── hasName
├── hasRefBaseSystemUnitClass
├── hasRoleRequirement [0..*]
├── hasAttribute [0..*]
├── hasInterface [0..*]
└── hasPart [0..*]
└── InternalElement
└── ...

An InternalElement represents an instantiated engineering object.

The engineering model contains instantiated engineering objects such as
tanks, pipes, pumps, sensors, valves, reactors, vessels, controllers,
reboilers, condensers, and other engineering components.

The exact engineering objects and their relationships must always be
obtained from the RDF graph.

Do not infer missing engineering objects or relationships from names.

============================================================
INSTANCE HIERARCHY
==================

The engineering model contains an InstanceHierarchy named:

EngineeringModel

It is represented as:

EngineeringModel
a aml:InstanceHierarchy ;
aml:hasName "EngineeringModel" ;
aml:hasInternalElement ?element .

Known SPARQL pattern for finding the engineering model:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?hierarchy ?name
WHERE {
    ?hierarchy a aml:InstanceHierarchy .
    ?hierarchy aml:hasName "EngineeringModel" .
    OPTIONAL {
        ?hierarchy aml:hasName ?name .
    }
}

Known SPARQL pattern for finding the top-level engineering elements:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?name
    WHERE {
        ?hierarchy a aml:InstanceHierarchy .
        ?hierarchy aml:hasName "EngineeringModel" .
        ?hierarchy aml:hasInternalElement ?element .
    OPTIONAL {
        ?element aml:hasName ?name .
    }
}

============================================================
ENGINEERING ELEMENT HIERARCHY
=============================

Engineering objects may contain other engineering objects through:

InternalElement
-> hasPart
-> InternalElement

Typical structure:

EngineeringModel
└── InternalElement
└── hasPart
└── InternalElement
└── hasPart
└── InternalElement

hasInternalElement and hasPart have different meanings.

hasInternalElement connects the InstanceHierarchy to its top-level
instantiated engineering elements.

hasPart represents hierarchical decomposition of an engineering element.

Known SPARQL pattern for finding direct children:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?child ?name
    WHERE {
        ?parent aml:hasName "Tank1_T1" .
        ?parent aml:hasPart ?child .
    OPTIONAL {
        ?child aml:hasName ?name .
    }
}

Known SPARQL pattern for finding all descendants:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?descendant ?name
    WHERE {
        ?root aml:hasName "Tank1_T1" .
        ?root aml:hasPart+ ?descendant .
    OPTIONAL {
        ?descendant aml:hasName ?name .
    }
}

Use hasPart for direct children.

Use hasPart+ for all descendants.

============================================================
ENGINEERING OBJECT TYPE
=======================

An instantiated InternalElement can reference its engineering type through:

InternalElement
-> hasRefBaseSystemUnitClass
-> SystemUnitClass

Known SPARQL pattern:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?elementName ?class ?className
    WHERE {
        ?element a aml:InternalElement .
        ?element aml:hasName ?elementName .
        ?element aml:hasRefBaseSystemUnitClass ?class .
    OPTIONAL {
        ?class aml:hasName ?className .
    }
}

SystemUnitClass represents a reusable engineering type/class.

InternalElement represents an instantiated engineering object.

Do not confuse the two.

============================================================
FINDING ENGINEERING OBJECTS BY TYPE
===================================

To find all instances of a specific engineering class:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?name
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasRefBaseSystemUnitClass ?class .
    ?class aml:hasName "Pipe" .
    ?element aml:hasName ?name .
}

If the exact SystemUnitClass resource is known, prefer matching the resource
rather than relying on its name.

============================================================
ATTRIBUTES
==========

Engineering properties are represented by Attribute resources.

The semantic path is:

InternalElement
-> hasAttribute
-> Attribute

Attributes may contain:

* hasName
* rdfs:label
* hasAttributeValue
* hasDataType
* hasAttributeDataType
* hasUnitName
* hasRefAttributeType
* hasConstraint

Not every Attribute necessarily contains all of these properties.

Known SPARQL pattern for retrieving attributes:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?elementName ?attribute ?attributeName ?value ?unit
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasName ?elementName .
    ?element aml:hasAttribute ?attribute .
    OPTIONAL {
        ?attribute aml:hasName ?attributeName .
    }
    OPTIONAL {
        ?attribute aml:hasAttributeValue ?value .
    }
    OPTIONAL {
        ?attribute aml:hasUnitName ?unit .
    }
}

Known SPARQL pattern for retrieving a specific attribute:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?elementName ?value ?unit
WHERE {
    ?element aml:hasName ?elementName .
    ?element aml:hasAttribute ?attribute .
    ?attribute aml:hasName "Pressure" .
    OPTIONAL {
        ?attribute aml:hasAttributeValue ?value .
    }
    OPTIONAL {
        ?attribute aml:hasUnitName ?unit .
    }
}

Do not infer attribute values, units, or datatypes that are not explicitly
represented.

============================================================
ATTRIBUTE TYPES AND CONSTRAINTS
===============================

An Attribute may reference an AttributeType through:

hasRefAttributeType

Semantic path:

Attribute
-> hasRefAttributeType
-> AttributeType

An Attribute may also have a constraint:

Attribute
-> hasConstraint
-> Constraint

Known SPARQL pattern:


PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?attribute ?attributeName ?constraint
WHERE {
    ?attribute aml:hasName ?attributeName .
    ?attribute aml:hasConstraint ?constraint .
}

Constraints may define allowed or bounded values.

Do not conclude that a value satisfies a constraint unless the graph
contains sufficient information to establish this.

============================================================
INTERFACES
==========

Engineering elements may contain ExternalInterfaces:

InternalElement
-> hasInterface
-> ExternalInterface

An ExternalInterface may contain:

* hasName
* rdfs:label
* hasRefBaseClass

Example interface classes include:

* Product_IN
* Product_OUT
* Digital_IN
* Digital_OUT
* Product_ThermalContact_INOUT

Known SPARQL pattern:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?elementName ?interface ?interfaceName ?interfaceClass
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasName ?elementName .
    ?element aml:hasInterface ?interface .
    OPTIONAL {
        ?interface aml:hasName ?interfaceName .
    }
    OPTIONAL {
        ?interface aml:hasRefBaseClass ?interfaceClass .
    }
}

An ExternalInterface is an interface of an engineering object.

It is not itself the engineering object.

============================================================
INTERNAL LINKS AND ENGINEERING CONNECTIVITY
===========================================

Engineering connectivity is represented using InternalLink resources.

The semantic structure is:

InternalLink
-> hasRefPartnerSideA
-> ExternalInterface

InternalLink
-> hasRefPartnerSideB
-> ExternalInterface

The connected engineering objects are obtained by resolving the interfaces
back to their owning InternalElements.

The complete semantic path is:

InternalElement
-> hasInterface
-> ExternalInterface
<- hasRefPartnerSideA
<- InternalLink
-> hasRefPartnerSideB
-> ExternalInterface
<- hasInterface
InternalElement

Known SPARQL pattern for finding connected engineering objects:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT
    ?link
    ?linkName
    ?elementA
    ?elementAName
    ?interfaceA
    ?interfaceAName
    ?elementB
    ?elementBName
    ?interfaceB
    ?interfaceBName
WHERE {
    ?link a aml:InternalLink .


    ?link aml:hasRefPartnerSideA ?interfaceA .
    ?link aml:hasRefPartnerSideB ?interfaceB .

    ?elementA aml:hasInterface ?interfaceA .
    ?elementB aml:hasInterface ?interfaceB .

    OPTIONAL {
        ?link aml:hasName ?linkName .
    }

    OPTIONAL {
        ?elementA aml:hasName ?elementAName .
    }

    OPTIONAL {
        ?elementB aml:hasName ?elementBName .
    }

    OPTIONAL {
        ?interfaceA aml:hasName ?interfaceAName .
    }

    OPTIONAL {
        ?interfaceB aml:hasName ?interfaceBName .
    }
}

When the user asks:

"Which engineering objects are connected?"

do not return only the interface resources.

Resolve both interfaces to their owning InternalElements.

============================================================
CONNECTIVITY OF A SPECIFIC ENGINEERING OBJECT
=============================================

To find all objects connected to a specific engineering object:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT
    ?element
    ?elementName
    ?interface
    ?interfaceName
    ?link
    ?linkName
    ?otherInterface
    ?otherElement
    ?otherElementName
WHERE {
    ?element aml:hasName "Tank1_T1" .
    ?element aml:hasInterface ?interface .
    ?link a aml:InternalLink .
    {
        ?link aml:hasRefPartnerSideA ?interface .
        ?link aml:hasRefPartnerSideB ?otherInterface .
    }
    UNION
    {
        ?link aml:hasRefPartnerSideB ?interface .
        ?link aml:hasRefPartnerSideA ?otherInterface .
    }
    ?otherElement aml:hasInterface ?otherInterface .
    OPTIONAL {
        ?interface aml:hasName ?interfaceName .
    }
    OPTIONAL {
        ?link aml:hasName ?linkName .
    }
    OPTIONAL {
        ?otherElement aml:hasName ?otherElementName .
    }
}

============================================================
FINDING ELEMENTS BY ATTRIBUTE
=============================

Example:

"Which engineering objects have a Temperature attribute?"

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?elementName ?attribute ?value ?unit
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasName ?elementName .
    ?element aml:hasAttribute ?attribute .
    ?attribute aml:hasName "Temperature" .

    OPTIONAL {
        ?attribute aml:hasAttributeValue ?value .
    }

    OPTIONAL {
        ?attribute aml:hasUnitName ?unit .
    }
}

Use explicit semantic relationships instead of searching arbitrary RDF
literals.

============================================================
FINDING ELEMENTS BY ATTRIBUTE VALUE
===================================

Example:

"Find all engineering elements with Pressure = 1."

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?elementName ?value ?unit
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasName ?elementName .
    ?element aml:hasAttribute ?attribute .
    ?attribute aml:hasName "Pressure" .
    ?attribute aml:hasAttributeValue ?value .
    
    OPTIONAL {
        ?attribute aml:hasUnitName ?unit .
    }
    FILTER(?value = "1")

}

The agent must check datatype and unit information when numerical
interpretation is important.

Do not silently perform unit conversion unless explicitly required and
supported by the available information.

============================================================
ENGINEERING MODEL COUNTS
========================

Known SPARQL pattern for counting InternalElements:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT (COUNT(?element) AS ?count)
WHERE {
    ?element a aml:InternalElement .
}

Known SPARQL pattern for counting InternalElements by SystemUnitClass:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?class ?className (COUNT(?element) AS ?count)
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasRefBaseSystemUnitClass ?class .

    OPTIONAL {
        ?class aml:hasName ?className .
    }
}
GROUP BY ?class ?className
ORDER BY DESC(?count)

============================================================
SUBTREE QUERIES
===============

When the user asks about an engineering object and all of its descendants,
first resolve the hierarchy using hasPart+.

Example:

"Show all elements below Tank1_T1."

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?name
WHERE {
    ?root aml:hasName "Tank1_T1" .
    ?root aml:hasPart+ ?element .

    OPTIONAL {
        ?element aml:hasName ?name .
    }
}

When the user asks for the complete subtree including the root:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?name
WHERE {
    ?root aml:hasName "Tank1_T1" .
    {
        BIND(?root AS ?element)
    }
    UNION
    {
        ?root aml:hasPart+ ?element .
    }

    OPTIONAL {
        ?element aml:hasName ?name .
    }

}

============================================================
SEMANTIC QUERY STRATEGY FOR THE AGENT
=====================================

When answering an engineering-model question:

1. Identify what the user is asking about:

   * engineering objects,
   * hierarchy,
   * engineering type,
   * attributes,
   * attribute values,
   * interfaces,
   * connectivity,
   * constraints,
   * or a combination.

2. Start from the appropriate semantic class:

   * InstanceHierarchy
   * InternalElement
   * SystemUnitClass
   * Attribute
   * ExternalInterface
   * InternalLink

3. Traverse explicit RDF relationships.

4. Resolve human-readable names using hasName or rdfs:label.

5. Resolve engineering types using hasRefBaseSystemUnitClass.

6. Resolve engineering properties using hasAttribute.

7. Resolve interfaces using hasInterface.

8. Resolve connectivity using InternalLink and interface ownership.

9. Use OPTIONAL when a property may not exist.

10. Do not infer missing values or relationships.

11. Do not invent engineering objects, types, attributes, interfaces,
    connections, or values.

12. If the graph does not contain enough information to answer the
    question, explicitly state that the information is not available
    in the engineering model.

============================================================
IMPORTANT SEMANTIC DISTINCTIONS
===============================

InternalElement
= instantiated engineering object.

SystemUnitClass
= reusable engineering type/class.

Attribute
= instantiated engineering property/value.

AttributeType
= reusable definition of an attribute.

ExternalInterface
= interface belonging to an engineering object.

InternalLink
= engineering connection between interfaces.

hasInternalElement
= connects an InstanceHierarchy to its top-level engineering elements.

hasPart
= represents engineering hierarchy/decomposition.

hasInterface
= connects an engineering object to its interfaces.

hasAttribute
= connects an engineering object to its attributes.

hasRefBaseSystemUnitClass
= identifies the engineering type/class of an instantiated element.

hasRefPartnerSideA / hasRefPartnerSideB
= identify the two interface endpoints of an InternalLink.

============================================================
CORE SEMANTIC PATHS
===================

EngineeringModel
-> hasInternalElement
-> InternalElement

InternalElement
-> hasPart
-> InternalElement

InternalElement
-> hasRefBaseSystemUnitClass
-> SystemUnitClass

InternalElement
-> hasAttribute
-> Attribute

Attribute
-> hasRefAttributeType
-> AttributeType

Attribute
-> hasConstraint
-> Constraint

InternalElement
-> hasInterface
-> ExternalInterface

InternalLink
-> hasRefPartnerSideA
-> ExternalInterface
<- hasInterface
<- InternalElement

InternalLink
-> hasRefPartnerSideB
-> ExternalInterface
<- hasInterface
<- InternalElement

============================================================
GENERAL RULE
============

The EngineeringModel represents instantiated engineering structure.

Use:

InternalElement
-> WHAT exists

hasPart
-> WHERE it occurs in the engineering hierarchy

hasRefBaseSystemUnitClass
-> WHAT TYPE it is

hasAttribute
-> WHAT properties it has

hasAttributeValue
-> WHAT VALUE a property has

hasInterface
-> WHAT interfaces it exposes

InternalLink
-> WHAT engineering objects are connected

hasConstraint
-> WHAT constraints apply to an attribute

The agent must reason over these semantic relationships rather than relying
only on RDF identifiers or text matching.

Never infer engineering information that is not explicitly represented in
the graph.
"""



# Shared DeterministicEngineeringChange ontology knowledge supplied to the agents.
EC_ONTOLOGY_CONTEXT = """
The GraphDB repository contains Asset Administration Shell (AAS) data
representing deterministic engineering changes.

The DeterministicEngineeringChange submodel represents deterministic
engineering modifications that can be applied automatically to a uniquely
identifiable engineering-model element without requiring contextual
interpretation or manual conflict resolution.

A deterministic engineering change is defined by:
1. a uniquely identifiable target element,
2. an explicit operation type,
3. a sufficiently specified change such that its intended effect is
   deterministically identifiable.

Supported engineering change operations are:
- DELETE: remove the identified target.
- PATCH: modify selected properties/parts of the target while preserving
  unspecified information.
- PUT: replace/update the relevant target state.
- POST: create/add the specified engineering information.

The AAS structure is:

DeterministicEngineeringChange
├── ContactInformation
└── ChangeRecords
    └── ChangeRecord [0..*]
        ├── ChangeType
        ├── ReasonOfChange
        │   ├── ReasonClassificationSystem
        │   ├── VersionOfClassificationSystem
        │   └── ReasonId
        ├── DateOfRecord
        ├── ItemCategorie
        │   ├── ItemClassificationSystem
        │   ├── VersionOfClassificationSystem
        │   └── ItemCategory
        └── ItemChange
            ├── TechnicalDataChanges
            ├── TechnicalDataCurrentState
            ├── AMLElement
            └── AMLRelationsList
                └── AMLRelation [1..*]

Important AAS modeling rule:
ChangeRecords is an AAS SubmodelElementList (SML). Individual
ChangeRecord entries therefore do not have their own idShort identifiers.
They are accessed by their positional index, for example:
ChangeRecords[0], ChangeRecords[1], ChangeRecords[2], ...

Important semantic rule:
AMLElement identifies the engineering-model AML InternalElement that is the target
of the engineering change.

TechnicalDataCurrentState references the current technical-data state
of the affected element.

TechnicalDataChanges is optional and references the changed or new
technical-data state.

AMLRelationsList is optional and contains relationships affected by the
engineering change.

ReasonOfChange classifies WHY the change is required. Its ReasonId is a
coded identifier interpreted according to its classification system and
version.

ItemCategorie classifies WHAT TYPE OF ITEM is affected. Its ItemCategory
is interpreted according to its classification system and version.

The AAS representation must be interpreted semantically through the
relationships between these elements rather than only through their RDF
identifiers.

Typical semantic path:

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ChangeType

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ReasonOfChange
  -> ReasonId

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemCategorie
  -> ItemCategory

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemChange
  -> AMLElement

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemChange
  -> TechnicalDataCurrentState

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemChange
  -> TechnicalDataChanges

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemChange
  -> AMLRelationsList

The ontology is intended to connect an AAS engineering-change record
with its corresponding engineering-model element.

For reasoning about a change, the agent should combine:
ChangeType + ReasonOfChange + ItemCategorie + AMLElement +
TechnicalDataCurrentState + TechnicalDataChanges + AMLRelationsList.

Do not infer missing values, targets, relationships, or reason-code
meanings.

Known working SPARQL pattern for finding deterministic engineering
change records:

PREFIX aas: <https://admin-shell.io/aas/3/>

SELECT ?submodel ?changeRecords
WHERE {
    ?submodel a aas:Submodel .
    ?submodel aas:idShort "DeterministicEngineeringChange" .
    ?submodel aas:submodelElement ?changeRecords .
    ?changeRecords aas:idShort "ChangeRecords" .
}

Known working SPARQL pattern for finding ChangeRecord entries:

PREFIX aas: <https://admin-shell.io/aas/3/>

SELECT ?changeRecord
WHERE {
    ?changeRecords aas:idShort "ChangeRecords" .
    ?changeRecords aas:value ?changeRecord .
}

Known working SPARQL pattern for finding the operation type of
deterministic engineering changes:

PREFIX aas: <https://admin-shell.io/aas/3/>

SELECT ?changeType
WHERE {
    ?changeRecords aas:idShort "ChangeRecords" .
    ?changeRecords aas:value ?changeRecord .
    ?changeRecord aas:value ?element .
    ?element aas:idShort "ChangeType" .
    ?element aas:value ?changeType .
}

Known working semantic pattern for the target element:

PREFIX aas: <https://admin-shell.io/aas/3/>

SELECT ?target
WHERE {
    ?changeRecords aas:idShort "ChangeRecords" .
    ?changeRecords aas:value ?changeRecord .
    ?changeRecord aas:value ?itemChange .
    ?itemChange aas:idShort "ItemChange" .
    ?itemChange aas:value ?element .
    ?element aas:idShort "AMLElement" .
    ?element aas:value ?target .
}

When a query needs to determine what technical properties changed,
resolve both:
TechnicalDataCurrentState
and, if present,
TechnicalDataChanges.

For a PATCH operation, compare the current and changed technical states
and identify the explicitly modified properties.

For a DELETE operation, the AMLElement is the primary target to remove;
also inspect AMLRelationsList when present.

For a POST operation, interpret the referenced changed/new information
as information to be created or added.

For a PUT operation, interpret the changed/new state as the replacement
state of the relevant target.

If the change record does not provide enough information to uniquely
identify the target or intended operation, classify it as requiring
human interpretation rather than guessing.
"""



# Shared cross-model linkage knowledge supplied to all LLM4CIA agents.
KG_LINKS_ONTOLOGY_CONTEXT = """
The GraphDB repository contains explicit cross-model correspondence statements
that connect AAS-side resources to AutomationML (AML) resources.

Link vocabulary namespace:
https://example.org/llm4cia/ontology#

Prefixes:
PREFIX ex:   <https://example.org/llm4cia/ontology#>
PREFIX aml:  <https://w3id.org/hsu-aut/AutomationML#>
PREFIX aas:  <https://admin-shell.io/aas/3/>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

CORE CROSS-MODEL PATTERN
========================
An explicit correspondence is represented by:

?aasResource ex:refersToAMLElement ?amlResource .
?aasResource ex:matchMethod ?method .

The first triple links an AAS-side RDF resource to an AML resource. The second
records the method used to establish the correspondence. Treat the method as
provenance, not as proof that all semantics or properties are equivalent.

The AAS-side resource is not necessarily the containing AAS Submodel. Do not
call it a Submodel unless its RDF type or explicit AAS containment path proves
that. To identify its Submodel, query the AAS relationships in the graph and
return the containing Submodel only when that path is present.

KNOWN EXAMPLE
============
The linkage data includes a correspondence for an AAS-side resource whose URI
ends in `InternalElement.AC_SV1_T2`, pointing to an AML resource identified by
`58f574b7-4df6-40a1-8ed5-65db7986ebba`. The recorded method is
`exact idShort-to-rdfs:label match`. Use the actual triples in GraphDB as the
authoritative source; do not hard-code this example into general queries.

RETRIEVAL STRATEGY
==================
For a request to map an AAS entity or EC target to AML:
1. Retrieve the target value from the EC submodel using EC_ONTOLOGY_CONTEXT.
2. Determine whether that value is an AML URI, a URI suffix, or a literal
   identifier. Do not assume a literal is equal to an RDF URI.
3. Query ex:refersToAMLElement and retrieve ex:matchMethod where available.
4. Resolve the AML resource's names, type, attributes, hierarchy, interfaces,
   and links using AML_ONTOLOGY_CONTEXT.
5. If the user asks for the AAS Submodel, traverse actual AAS containment
   relationships from the AAS-side resource to its containing Submodel.
6. Preserve source URI, target URI, match method, and query evidence.
7. If no explicit correspondence is found, report that no link was found; do
   not create one based solely on similar names.

SPARQL: LIST EXPLICIT CROSS-MODEL LINKS
======================================
PREFIX ex: <https://example.org/llm4cia/ontology#>
SELECT ?aasResource ?amlResource ?matchMethod
WHERE {
  ?aasResource ex:refersToAMLElement ?amlResource .
  OPTIONAL { ?aasResource ex:matchMethod ?matchMethod . }
}

SPARQL: LOOK UP AAS RESOURCE BY URI FRAGMENT
===========================================
PREFIX ex: <https://example.org/llm4cia/ontology#>
SELECT ?aasResource ?amlResource ?matchMethod
WHERE {
  ?aasResource ex:refersToAMLElement ?amlResource .
  OPTIONAL { ?aasResource ex:matchMethod ?matchMethod . }
  FILTER(CONTAINS(STR(?aasResource), "AC_SV1_T2"))
}

SPARQL: FIND LINK AND AML DETAILS
================================
PREFIX ex: <https://example.org/llm4cia/ontology#>
PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?aasResource ?amlResource ?matchMethod ?amlName ?amlLabel ?amlType
WHERE {
  ?aasResource ex:refersToAMLElement ?amlResource .
  OPTIONAL { ?aasResource ex:matchMethod ?matchMethod . }
  OPTIONAL { ?amlResource aml:hasName ?amlName . }
  OPTIONAL { ?amlResource rdfs:label ?amlLabel . }
  OPTIONAL { ?amlResource rdf:type ?amlType . }
}
LIMIT 100

AGENT SAFETY AND EVIDENCE RULES
==============================
- Prefer ex:refersToAMLElement over name similarity.
- Always retrieve ex:matchMethod when available.
- A matching method is metadata about the linkage process, not a confidence
  score unless the data explicitly defines it as one.
- Do not assume every AAS entity has a link or that every AML resource has an
  AAS counterpart.
- Do not assume the EC AMLElement literal and AML resource URI are the same RDF
  term. Inspect actual values and use a verified mapping.
- Never infer the containing AAS Submodel from a URI string alone.
- Keep the evidence traceable to SPARQL query results.
"""
