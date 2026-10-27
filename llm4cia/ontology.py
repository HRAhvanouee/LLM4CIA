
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
        ?element a aml:InternalElement .
        FILTER NOT EXISTS {
            ?parent a aml:InternalElement ; aml:hasPart ?element .
        }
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

hasInternalElement connects the InstanceHierarchy to instantiated engineering
elements, but an export can enumerate every instance here, including nested
children. Membership alone does not prove that an element is top-level. Find
roots by excluding an explicit incoming hasPart edge from an InternalElement.

hasPart represents engineering decomposition when both endpoints are typed
InternalElement. The same predicate can also connect Attribute to Attribute
for nested property structure. Preserve those endpoint types; do not interpret
attribute nesting as an engineering component dependency.

Known SPARQL pattern for finding direct children:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?child ?name
    WHERE {
        ?parent aml:hasName "Tank1_T1" .
        ?parent a aml:InternalElement .
        ?parent aml:hasPart ?child .
        ?child a aml:InternalElement .
    OPTIONAL {
        ?child aml:hasName ?name .
    }
}

Known SPARQL pattern for finding all descendants:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?descendant ?name
    WHERE {
        ?root aml:hasName "Tank1_T1" .
        ?root a aml:InternalElement .
        ?root aml:hasPart+ ?descendant .
        ?descendant a aml:InternalElement .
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

Attributes can contain nested Attribute resources through aml:hasPart.
aml:hasAttribute retrieves direct attributes only. For nested properties, start
from the verified engineering-element URI, follow hasAttribute, and traverse
the discovered Attribute-to-Attribute hasPart hierarchy with a bounded query
or bounded follow-up retrieval. Preserve the containment path to distinguish
identically named properties in different groups.

hasAttributeValue can be an untyped literal even when hasDataType or
hasAttributeDataType explicitly declares an XML Schema datatype such as
"xs:double". Preserve both the raw RDF term and declared datatype. An untyped
numeric-looking literal alone does not establish numeric or physical meaning.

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

Anchored pattern for direct attributes and one discovered nesting level:

Replace <urn:verified-target> with the actual engineering-element URI already
verified in graph evidence. It is a placeholder, never a proposed resource.
This bounded example does not claim to exhaust deeper attribute collections.

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT DISTINCT ?attribute ?name ?value ?unit ?declaredType
WHERE {
    <urn:verified-target> a aml:InternalElement ; aml:hasAttribute ?direct .
    ?direct a aml:Attribute .
    ?direct aml:hasPart? ?attribute .
    ?attribute a aml:Attribute .
    OPTIONAL { ?attribute aml:hasName ?name . }
    OPTIONAL { ?attribute aml:hasAttributeValue ?value . }
    OPTIONAL { ?attribute aml:hasUnitName ?unit . }
    OPTIONAL { ?attribute (aml:hasDataType|aml:hasAttributeDataType) ?declaredType . }
}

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
ANCHORED CONNECTIVITY RETRIEVAL
==============================

Use an existing verified target URI to anchor connectivity queries. Replace
<urn:verified-target> below with that URI; do not query the whole graph first.
An InternalLink endpoint is an ExternalInterface resource URI, not a literal
component name. Resolve ownership with hasInterface in both directions.

Do not rely on an outer BIND or VALUES to correlate FILTER/BIND expressions
inside independent UNION branches. Repeat the finite VALUES/BIND anchor inside
each branch, use the verified literal URI directly, or use the finite anchored
connectivity paths below. For local RDFLib retrieval, an outer VALUES can also
be joined only after an unanchored branch scans all targets, even if a branch
triple binds the same variable. Repeat finite anchors locally or split the
retrieval. Correlated EXISTS/NOT EXISTS are distinct SPARQL constructs.

Efficient anchored one-hop asset connectivity query:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT DISTINCT ?neighbor ?name
WHERE {
    <urn:verified-target> a aml:InternalElement .
    <urn:verified-target>
        (aml:hasInterface/(^aml:hasRefPartnerSideA/aml:hasRefPartnerSideB|^aml:hasRefPartnerSideB/aml:hasRefPartnerSideA)/^aml:hasInterface)
        ?neighbor .
    ?neighbor a aml:InternalElement .
    OPTIONAL { ?neighbor aml:hasName ?name . }
    FILTER(?neighbor != <urn:verified-target>)
}

Efficient anchored two-hop candidate connectivity query:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT DISTINCT ?middle ?neighbor ?name
WHERE {
    <urn:verified-target> a aml:InternalElement .
    <urn:verified-target>
        (aml:hasInterface/(^aml:hasRefPartnerSideA/aml:hasRefPartnerSideB|^aml:hasRefPartnerSideB/aml:hasRefPartnerSideA)/^aml:hasInterface)
        ?middle .
    ?middle a aml:InternalElement .
    ?middle
        (aml:hasInterface/(^aml:hasRefPartnerSideA/aml:hasRefPartnerSideB|^aml:hasRefPartnerSideB/aml:hasRefPartnerSideA)/^aml:hasInterface)
        ?neighbor .
    ?neighbor a aml:InternalElement .
    OPTIONAL { ?neighbor aml:hasName ?name . }
    FILTER(?neighbor != <urn:verified-target>)
}

These queries retrieve asset connectivity and candidate two-hop paths from
explicit endpoint/ownership predicates. Retrieve their individual link and
interface resources and RDF types with narrow URI-anchored follow-up queries
before claiming a verified dependency path. Connectivity alone does not establish a physical
effect, flow direction, causal impact, or changed engineering value.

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
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT DISTINCT ?element ?elementName ?value ?declaredType ?numericValue ?unit
WHERE {
    ?element a aml:InternalElement .
    ?element aml:hasName ?elementName .
    ?element aml:hasAttribute ?attribute .
    ?attribute aml:hasName "Pressure" .
    ?attribute aml:hasAttributeValue ?value .
    OPTIONAL {
        ?attribute (aml:hasDataType|aml:hasAttributeDataType) ?declaredType .
    }
    FILTER NOT EXISTS {
        ?attribute (aml:hasDataType|aml:hasAttributeDataType) ?otherDeclaredType .
        FILTER(STR(?otherDeclaredType) != STR(?declaredType))
    }

    OPTIONAL {
        ?attribute aml:hasUnitName ?unit .
    }
    FILTER(isNumeric(?value) || STR(?declaredType) IN (
        "xs:double", "xsd:double", "xs:float", "xsd:float",
        "xs:decimal", "xsd:decimal", "xs:integer", "xsd:integer",
        "xs:int", "xsd:int", "xs:long", "xsd:long",
        "xs:short", "xsd:short", "xs:byte", "xsd:byte",
        "xs:unsignedInt", "xsd:unsignedInt", "xs:unsignedLong", "xsd:unsignedLong",
        "xs:unsignedShort", "xsd:unsignedShort", "xs:unsignedByte", "xsd:unsignedByte"
    ))
    BIND(xsd:double(STR(?value)) AS ?numericValue)
    FILTER(?numericValue = 1)

}

The agent must check datatype and unit information when numerical
interpretation is important.

This query accepts typed RDF numerics or raw lexical values with an explicit
recognized numeric declaration. The cast is a query comparison aid; retain
the original value, declared datatype, and unit in the evidence. Invalid
lexical casts do not match. Missing, conflicting, or unsupported datatype
declarations require clarification rather than guessed numeric meaning.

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
    ?root a aml:InternalElement .
    ?root aml:hasPart+ ?element .
    ?element a aml:InternalElement .

    OPTIONAL {
        ?element aml:hasName ?name .
    }
}

When the user asks for the complete subtree including the root:

PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#>

SELECT ?element ?name
WHERE {
    ?root aml:hasName "Tank1_T1" .
    ?root a aml:InternalElement .
    ?root aml:hasPart* ?element .
    ?element a aml:InternalElement .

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
= connects an InstanceHierarchy to exported engineering-element membership;
  this membership may be flattened and does not prove a top-level position.

hasPart
= represents containment; type both endpoints to distinguish engineering
  hierarchy/decomposition from Attribute-to-Attribute nesting.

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

Retrieve the explicit aas:index on each record. The user-facing change number
is aas:index + 1. Preserve gaps in the indices; never renumber by query row
order, serialization order, URI text, or similar component names. Missing or
duplicate indices make a numbered selection ambiguous. Apply the deterministic
selected-record scope supplied by the application to every subsequent query.

Important semantic rule:
AMLElement identifies the intended engineering-model element through an AAS
reference. It is an aas:ReferenceElement whose aas:value is an aas:Reference,
not a direct AML target URI or target identifier literal.

Resolve the reference through aas:key to its aas:Key resources. Each key has
aas:index, aas:keyType, and an aas:value literal. Read the keys in explicit
aas:index order. Relevant key types include aas:KeyType_Submodel,
aas:KeyType_File, and aas:KeyType_FragmentReference. The final fragment key
contains the AML element identifier. Do not confuse the key's literal value
with an RDF URI. Match it to an existing typed AML resource using explicit
aml:hasID or an exact URI fragment, preserving the match evidence and any
ambiguity. Never invent a target URI or infer identity from a similar name.

The aas-ex:resolvesTo predicate uses the namespace
https://admin-shell.io/aas/3/extended/ . On an AMLElement reference it may point
to an AAS File or Submodel. Such a destination is not itself the AML target;
the ordered fragment key must still be resolved to the engineering element.

TechnicalDataCurrentState references the current technical-data state
of the affected element.

TechnicalDataChanges is optional and references the changed or new
technical-data state.

Both technical-state fields are reference elements: their aas:value is an
aas:Reference, not a technical property value. When present, follow that
reference's aas-ex:resolvesTo to the technical Submodel, then its explicit
aas:submodelElement and aas:value containment to named aas:Property leaves.
Preserve reference keys when the destination is unresolved, and report the
missing technical state rather than treating a key literal as a measured
property. Keep RDF datatypes and available units; do not infer physical units,
engineering meaning, or unit conversions from property names or values.

AMLRelationsList is optional and contains relationships affected by the
engineering change.
When its entries are aas:RelationshipElement resources, aas:first and aas:second
point to endpoint References; resolve their ordered aas:key values. An explicitly
empty, fully retrieved AMLRelationsList says no relation entries are listed in
that change record. It does not prove absence of AML connectivity or physical
propagation. Use the application's relation_lists metadata to avoid retrieving
the same empty list repeatedly.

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
  -> aas:value Reference
  -> aas:key Key (ordered by aas:index)
  -> aas:keyType and aas:value identifier literal

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemChange
  -> TechnicalDataCurrentState
  -> aas:value Reference
  -> aas-ex:resolvesTo technical Submodel (when resolved)
  -> aas:submodelElement / aas:value containment
  -> Property value

DeterministicEngineeringChange
  -> ChangeRecords
  -> ChangeRecord[index]
  -> ItemChange
  -> TechnicalDataChanges
  -> aas:value Reference
  -> aas-ex:resolvesTo technical Submodel (when resolved)
  -> aas:submodelElement / aas:value containment
  -> Property value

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

SELECT ?changeRecords ?changeRecord ?recordIndex (?recordIndex + 1 AS ?changeNumber)
WHERE {
    ?submodel a aas:Submodel ;
        aas:idShort "DeterministicEngineeringChange" ;
        aas:submodelElement ?changeRecords .
    ?changeRecords aas:idShort "ChangeRecords" .
    ?changeRecords aas:value ?changeRecord .
    ?changeRecord aas:index ?recordIndex .
}
ORDER BY ?changeRecords ?recordIndex

Known working SPARQL pattern for finding the operation type of
deterministic engineering changes:

PREFIX aas: <https://admin-shell.io/aas/3/>

SELECT ?changeRecord ?recordIndex ?changeType
WHERE {
    ?submodel a aas:Submodel ;
        aas:idShort "DeterministicEngineeringChange" ;
        aas:submodelElement ?changeRecords .
    ?changeRecords aas:idShort "ChangeRecords" .
    ?changeRecords aas:value ?changeRecord .
    ?changeRecord aas:index ?recordIndex .
    ?changeRecord aas:value ?element .
    ?element aas:idShort "ChangeType" .
    ?element aas:value ?changeType .
}
ORDER BY ?changeRecords ?recordIndex

Known working semantic pattern for reading the ordered AML target reference:

PREFIX aas: <https://admin-shell.io/aas/3/>

SELECT ?changeRecord ?recordIndex ?amlElement ?reference ?key ?keyIndex ?keyType ?keyValue
WHERE {
    ?submodel a aas:Submodel ;
        aas:idShort "DeterministicEngineeringChange" ;
        aas:submodelElement ?changeRecords .
    ?changeRecords aas:idShort "ChangeRecords" .
    ?changeRecords aas:value ?changeRecord .
    ?changeRecord aas:index ?recordIndex .
    ?changeRecord aas:value ?itemChange .
    ?itemChange aas:idShort "ItemChange" .
    ?itemChange aas:value ?amlElement .
    ?amlElement a aas:ReferenceElement ;
        aas:idShort "AMLElement" ;
        aas:value ?reference .
    ?reference a aas:Reference ; aas:key ?key .
    ?key aas:index ?keyIndex ;
        aas:keyType ?keyType ;
        aas:value ?keyValue .
}
ORDER BY ?changeRecords ?recordIndex ?keyIndex

This query returns the reference path and key literals, not a verified AML
target. Resolve the fragment identifier to an existing AML resource separately.

Known working pattern for reading resolved current/new technical properties:

This bounded pattern reads directly grouped properties. Discover additional
collection structure and perform bounded follow-up retrieval for deeper
property groups; this example does not prove that all nested leaves were read.
First verify the selected change-record URI and resolve one of its technical
Submodel references. Replace <urn:verified-change-record> and
<urn:verified-technical-submodel> with those existing URIs. Read one resolved
technical Submodel at a time rather than joining every record and property.

PREFIX aas: <https://admin-shell.io/aas/3/>
PREFIX aas-ex: <https://admin-shell.io/aas/3/extended/>

SELECT ?changeRecord ?recordIndex ?stateName ?stateReference ?technicalSubmodel ?property ?propertyName ?value
WHERE {
    VALUES ?changeRecord { <urn:verified-change-record> }
    ?submodel a aas:Submodel ;
        aas:idShort "DeterministicEngineeringChange" ;
        aas:submodelElement ?changeRecords .
    ?changeRecords aas:idShort "ChangeRecords" ; aas:value ?changeRecord .
    ?changeRecord aas:index ?recordIndex ; aas:value ?itemChange .
    ?itemChange aas:idShort "ItemChange" ; aas:value ?stateElement .
    VALUES ?stateName { "TechnicalDataCurrentState" "TechnicalDataChanges" }
    ?stateElement a aas:ReferenceElement ;
        aas:idShort ?stateName ; aas:value ?stateReference .
    ?stateReference a aas:Reference ; aas-ex:resolvesTo <urn:verified-technical-submodel> .
    BIND(<urn:verified-technical-submodel> AS ?technicalSubmodel)
    <urn:verified-technical-submodel> aas:submodelElement ?group .
    ?group aas:value ?property .
    ?property a aas:Property ; aas:idShort ?propertyName ; aas:value ?value .
    FILTER(isLiteral(?value))
}
ORDER BY ?recordIndex ?stateName ?property

No rows for a referenced state can mean its destination or leaf data is
unresolved. Inspect the reference keys and report that gap; do not substitute
the reference node or its key values for technical property facts.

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
