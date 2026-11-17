"""Explicit AAS RDF vocabulary correspondences used for source interpretation.

These mappings classify predicates; they never add normalized triples to the
source graph or replace predicates in returned evidence.
"""

LEGACY = "https://admin-shell.io/aas/3/"
CURRENT = "https://admin-shell.io/aas/3/0/"

_PATHS = {
    "idShort": ("Referable/idShort",),
    "id": ("Identifiable/id",),
    "submodelElement": ("Submodel/submodelElements",),
    "value": ("SubmodelElementCollection/value", "SubmodelElementList/value", "Property/value", "ReferenceElement/value", "Key/value"),
    "key": ("Reference/keys",),
    "keyType": ("Key/type",),
    "index": ("index",),
    "first": ("RelationshipElement/first",),
    "second": ("RelationshipElement/second",),
}
PREDICATES = {
    name: (LEGACY + name, *(CURRENT + path for path in paths))
    for name, paths in _PATHS.items()
}
SEMANTIC_NAME = {uri: name for name, uris in PREDICATES.items() for uri in uris}


def predicate_name(uri: str) -> str:
    return SEMANTIC_NAME.get(uri, uri)


def path(name: str) -> str:
    return "(" + "|".join("<" + uri + ">" for uri in PREDICATES[name]) + ")"


def key_type(value: str, name: str) -> bool:
    return value in {LEGACY + "KeyType_" + name, CURRENT + "KeyTypes/" + name}
