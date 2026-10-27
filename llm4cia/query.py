"""Prepare and validate read-only SPARQL without changing its namespaces."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from pyparsing import ParseBaseException, ParseResults
from rdflib import Literal, URIRef, Variable
from rdflib.plugins.sparql.algebra import translateQuery
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.parserutils import CompValue


COMMON_PREFIXES = {
    "aml": "https://w3id.org/hsu-aut/AutomationML#",
    "aas": "https://admin-shell.io/aas/3/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "ex": "https://example.org/llm4cia/ontology#",
}


class QueryValidationError(ValueError):
    """The supplied query cannot safely be executed by this application."""


_NON_CODE = re.compile(
    r'''"""(?:[^"\\]|\\.|"(?!""))*"""|'''
    r"'''(?:[^'\\]|\\.|'(?!''))*'''|"
    r'"(?:[^"\\\n\r]|\\.)*"|'
    r"'(?:[^'\\\n\r]|\\.)*'|"
    r'<[^<>\s"{}|^`]*>|'
    r"\#[^\r\n]*",
    re.DOTALL,
)


def _mask_non_code(text: str) -> str:
    """Hide literals, IRIs and comments while keeping character offsets."""
    return _NON_CODE.sub(
        lambda match: "".join("\n" if char == "\n" else " " for char in match[0]),
        text,
    )


def _node_names(value: Any):
    if isinstance(value, CompValue):
        yield value.name
        for item in value.values():
            yield from _node_names(item)
    elif isinstance(value, (list, tuple, ParseResults)):
        for item in value:
            yield from _node_names(item)


_CORRELATED_EXPRESSIONS = {"Builtin_EXISTS", "Builtin_NOTEXISTS"}


def _variables(value: Any) -> set[Variable]:
    if isinstance(value, Variable):
        return {value}
    if isinstance(value, CompValue):
        if value.name in _CORRELATED_EXPRESSIONS:
            return set()
        return set().union(*(_variables(item) for item in value.values()))
    if isinstance(value, (list, tuple, ParseResults)):
        return set().union(*(_variables(item) for item in value))
    return set()


def _definitions(value: Any) -> set[Variable]:
    """Variables produced by patterns, not merely read by expressions."""
    if isinstance(value, CompValue):
        if value.name in _CORRELATED_EXPRESSIONS or value.name == "Filter":
            return set()
        if value.name == "TriplesBlock":
            return _variables(value.get("triples", []))
        if value.name == "InlineData":
            return _variables(value.get("var", []))
        if value.name == "Bind":
            return _variables(value.get("var"))
        if value.name == "SubSelect" and "projection" in value:
            return set().union(*(
                _variables(projection.get("var")) | _variables(projection.get("evar"))
                for projection in value["projection"]
            ))
        definitions = set().union(*(_definitions(item) for item in value.values()))
        if value.name == "GraphGraphPattern":
            definitions |= _variables(value.get("term"))
        return definitions
    if isinstance(value, (list, tuple, ParseResults)):
        return set().union(*(_definitions(item) for item in value))
    return set()


def _expression_reads(value: Any):
    if isinstance(value, CompValue):
        if value.name in _CORRELATED_EXPRESSIONS:
            return
        if value.name in {"Filter", "Bind"}:
            yield _variables(value.get("expr"))
            return
        for item in value.values():
            yield from _expression_reads(item)
    elif isinstance(value, (list, tuple, ParseResults)):
        for item in value:
            yield from _expression_reads(item)


def _constant_expression(value: Any) -> bool:
    if isinstance(value, (URIRef, Literal)):
        return True
    if isinstance(value, CompValue):
        if value.name == "pname":
            return True
        if set(value.keys()) == {"expr"}:
            return _constant_expression(value["expr"])
    return False


def _local_anchors(value: Any) -> set[Variable]:
    """Finite literal/IRI bindings produced directly by this group."""
    if not isinstance(value, CompValue):
        return set()
    if value.name == "Bind":
        return _variables(value.get("var")) if _constant_expression(value.get("expr")) else set()
    if value.name == "InlineData":
        variables = list(value.get("var", []))
        rows = value.get("value", [])
        rows = [
            list(row) if isinstance(row, (list, tuple, ParseResults)) else [row]
            for row in rows
        ]
        return {
            variable for index, variable in enumerate(variables)
            if all(index < len(row) and isinstance(row[index], (URIRef, Literal)) for row in rows)
        }
    if value.name == "GroupGraphPatternSub":
        return set().union(*(_local_anchors(part) for part in value.get("part", [])))
    if value.name == "GroupOrUnionGraphPattern":
        branches = list(value.get("graph", []))
        return set.intersection(*(_local_anchors(branch) for branch in branches)) if branches else set()
    return set()


def _union_scopes(value: Any, inherited: set[Variable] | None = None):
    inherited = set() if inherited is None else inherited
    if isinstance(value, CompValue):
        if value.name in _CORRELATED_EXPRESSIONS:
            return
        anchors = inherited
        if value.name == "SubSelect":
            anchors = set()
        if value.name == "GroupGraphPatternSub":
            anchors = anchors | _local_anchors(value)
        if value.name == "GroupOrUnionGraphPattern":
            branches = list(value.get("graph", []))
            if len(branches) > 1:
                for branch in branches:
                    yield branch, anchors
        for item in value.values():
            yield from _union_scopes(item, anchors)
    elif isinstance(value, (list, tuple, ParseResults)):
        for item in value:
            yield from _union_scopes(item, inherited)


class QueryProcessor:
    """Keep prologues intact, restore known prefixes, and enforce query policy.

    Only SELECT and ASK are accepted. SERVICE and FROM are rejected because
    they can cause RDFLib to contact another server instead of querying the
    explicitly configured local graph. Graph updates never reach either client.
    """

    def __init__(self, prefixes: Mapping[str, str] | None = None):
        self.prefixes = dict(COMMON_PREFIXES if prefixes is None else prefixes)

    def clean(self, text: str) -> str:
        if not isinstance(text, str):
            raise QueryValidationError("SPARQL query must be text.")
        query = text.strip()
        if not query:
            return ""

        # Prefer a labelled code block when an agent surrounds its query with
        # prose. A prologue in the block remains part of the executable query.
        blocks = list(re.finditer(r"```(?:sparql)?\s*\r?\n(.*?)```", query, re.I | re.S))
        if blocks:
            query = blocks[0][1].strip()
        else:
            query = re.sub(r"^```(?:sparql)?\s*", "", query, flags=re.I)
            query = re.sub(r"\s*```$", "", query).strip()

        masked = _mask_non_code(query)
        section = re.search(r"(?im)^\s*QUERY\s*:\s*", masked)
        if section:
            query = query[section.end():].lstrip()
            masked = _mask_non_code(query)

        end = re.search(r"(?im)^\s*(?:PURPOSE|RESULTS)\s*:\s*", masked)
        if end:
            query = query[:end.start()].rstrip()
            masked = _mask_non_code(query)

        # Start at the first declaration or query form, not at SELECT after
        # discarding PREFIX/BASE as the original implementation did.
        start = re.search(
            r"(?im)^\s*(?:PREFIX\b|BASE\b|SELECT\b|ASK\b|CONSTRUCT\b|DESCRIBE\b|"
            r"INSERT\b|DELETE\b|LOAD\b|CLEAR\b|CREATE\b|DROP\b|COPY\b|MOVE\b|ADD\b)",
            masked,
        )
        if start:
            query = query[start.start():].lstrip()
        return query.strip()

    def normalize(self, query: str) -> str:
        """Add missing known aliases; never rewrite an explicit declaration."""
        if not isinstance(query, str):
            raise QueryValidationError("SPARQL query must be text.")
        query = query.strip()
        masked = _mask_non_code(query)
        declared = set(re.findall(r"\bPREFIX\s+([A-Za-z_][\w-]*)\s*:", masked, re.I))
        used = set(re.findall(r"(?<![\w?])([A-Za-z_][\w-]*):", masked))
        missing = sorted((used - declared) & self.prefixes.keys())
        if not missing:
            return query
        declarations = "\n".join(f"PREFIX {prefix}: <{self.prefixes[prefix]}>" for prefix in missing)
        return f"{declarations}\n{query}"

    def validate(self, query: str) -> None:
        if not isinstance(query, str) or not query.strip():
            raise QueryValidationError("SPARQL query is empty.")
        try:
            parsed = parseQuery(query)
        except (ParseBaseException, ValueError, TypeError) as exc:
            raise QueryValidationError("Invalid SPARQL syntax; only SELECT and ASK queries are supported.") from exc

        form = parsed[1].name
        if form not in {"SelectQuery", "AskQuery"}:
            raise QueryValidationError("Only SELECT and ASK queries are supported.")
        names = set(_node_names(parsed))
        if "ServiceGraphPattern" in names:
            raise QueryValidationError("SERVICE is disabled; query the configured graph only.")
        if "DatasetClause" in names:
            raise QueryValidationError("FROM is disabled; query the configured graph only.")
        try:
            # Parsing alone does not reject an undeclared prefix. Translation
            # resolves names without querying data or contacting any endpoint.
            translateQuery(parsed)
        except Exception as exc:
            raise QueryValidationError("Invalid SPARQL query or undefined namespace prefix.") from exc

    def prepare(self, text: str) -> str:
        query = self.normalize(self.clean(text))
        self.validate(query)
        return query

    def validate_scope(self, query: str, require_local_anchors: bool = False) -> None:
        """Guard generated UNION queries against lost outer expression bindings.

        This is deliberately separate from syntax/read-only validation. Manual
        SPARQL can intentionally use unbound expressions. A stricter optional
        local-backend policy also prevents an outer finite target binding from
        being joined only after a branch has scanned all matching graph nodes.
        Correlated EXISTS/NOT EXISTS expressions retain their legal semantics.
        """
        if not isinstance(query, str) or not query.strip():
            raise QueryValidationError("SPARQL query is empty.")
        try:
            parsed = parseQuery(query)
        except (ParseBaseException, ValueError, TypeError) as exc:
            raise QueryValidationError("Cannot check UNION scope of invalid SPARQL syntax.") from exc
        definitions = _definitions(parsed)
        for branch, outer_anchors in _union_scopes(parsed):
            local = _definitions(branch)
            reads = set().union(*_expression_reads(branch))
            outside_only = (reads - local) & definitions
            if outside_only:
                names = ", ".join(f"?{variable}" for variable in sorted(outside_only))
                raise QueryValidationError(
                    f"UNION branch FILTER/BIND reads {names}, bound only outside that branch. "
                    "Move or repeat VALUES/BIND inside each branch, use literal URI anchors, "
                    "or restructure the query without UNION; outer BIND is not branch correlation."
                )
            missing_anchors = (_variables(branch) & outer_anchors) - _local_anchors(branch)
            if require_local_anchors and missing_anchors:
                names = ", ".join(f"?{variable}" for variable in sorted(missing_anchors))
                raise QueryValidationError(
                    f"UNION branch uses outer fixed target {names} without a local constant anchor. "
                    "Move or repeat VALUES inside each branch, use verified literal URI anchors, "
                    "or split the large query to avoid an unbounded branch scan before the outer join."
                )
