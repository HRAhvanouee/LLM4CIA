"""Read-only catalog and bounded neighbor access to the frozen AutomationML graph."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re
import unicodedata

from rdflib import Graph

from benchmark.project_cases import _asset_labels, _connectivity
from scripts.evaluate_scenarios import EvaluationInputError, checked_source, digest


PAGE_SIZE = 8
OFFSETS = (0, 8, 16, 24)
MAX_CANDIDATES = 6
MAX_SEARCH_TERMS = 3
MAX_TERM_LENGTH = 80
_WORDS = re.compile(r"[^\W_]+")
_URI_TEXT = re.compile(r"\b(?:[a-z][a-z0-9+.-]*://|https?:|file:|urn:)", re.IGNORECASE)


def _normalize(text: str) -> str:
    return " ".join(_WORDS.findall(unicodedata.normalize("NFKC", text).casefold()))


def _match(term: str, form: str) -> tuple[int, int] | None:
    overlap = len(set(term.split()) & set(form.split()))
    if term == form or term.replace(" ", "") == form.replace(" ", ""):
        return 0, -overlap
    if form.startswith(term):
        return 1, -overlap
    if overlap:
        return 2, -overlap
    if term in form:
        return 3, 0
    return None


class FullGraph:
    """Expose asset names and typed owner pairs without exposing source URIs."""

    def __init__(self, graph: Graph, source_sha256: str) -> None:
        try:
            labels, source_names = _asset_labels(graph)
            links, neighbors = _connectivity(graph)
        except EvaluationInputError:
            raise ValueError("Frozen AutomationML has an invalid asset or link projection.") from None
        self._source_sha256 = source_sha256
        self._names: dict[str, str] = {}
        self._forms: dict[str, tuple[str, ...]] = {}
        for uri, label in labels.items():
            names = [" ".join(name.split()) for name in source_names[uri] if name.strip()]
            if any(_URI_TEXT.search(name) for name in (label, *names)):
                raise ValueError("A frozen AutomationML asset name contains a source URI.")
            self._names[label] = names[0] if names else label
            self._forms[label] = tuple(dict.fromkeys(_normalize(name) for name in (label, *names)))

        self._rows: dict[int, dict[str, str]] = {}
        self._incident: dict[str, set[int]] = defaultdict(set)
        self._neighbors = {labels[uri]: {labels[other] for other in adjacent} for uri, adjacent in neighbors.items()}
        for number, (left, right) in enumerate(sorted(links), start=1):
            subject, obj = labels[left], labels[right]
            self._rows[number] = {"id": f"K{number}", "subject": subject, "relation": "connected_to", "object": obj}
            self._incident[subject].add(number)
            self._incident[obj].add(number)

    @classmethod
    def from_root(cls, root: Path) -> FullGraph:
        root = Path(root)
        try:
            source_manifest = json.loads((root / "benchmark" / "project_sources.json").read_text(encoding="utf-8"))
            entries = [entry for entry in source_manifest["supporting_graphs"] if entry["path"] == "AML.ttl"]
            if len(entries) != 1:
                raise ValueError("Exactly one AML source is required.")
            entry = entries[0]
            path = checked_source(root, entry)
            contents = path.read_bytes()
            source_sha256 = digest(contents)
            if source_sha256 != entry["sha256"].lower():
                raise ValueError("The AML snapshot digest changed while opening it.")
        except (OSError, TypeError, KeyError, ValueError):
            raise ValueError("The frozen AML source is missing, invalid or has changed.") from None
        try:
            graph = Graph().parse(data=contents, format="turtle", publicID=path.as_uri())
        except Exception:
            raise ValueError("The frozen AML source could not be parsed as local Turtle.") from None
        return cls(graph, source_sha256)

    @property
    def asset_count(self) -> int:
        return len(self._names)

    @property
    def edge_count(self) -> int:
        return len(self._rows)

    @property
    def source_sha256(self) -> str:
        return self._source_sha256

    def search(self, terms: list[str]) -> list[dict[str, str]]:
        if not isinstance(terms, list) or not 1 <= len(terms) <= MAX_SEARCH_TERMS:
            raise ValueError("Asset search requires one to three search terms.")
        if any(not isinstance(term, str) or not 1 <= len(term) <= MAX_TERM_LENGTH or not _normalize(term) for term in terms):
            raise ValueError("Each asset search term must contain letters or digits and at most 80 characters.")
        normalized = tuple(dict.fromkeys(_normalize(term) for term in terms))
        ranked = []
        for asset_id, forms in self._forms.items():
            matches = []
            for term in normalized:
                scores = [_match(term, form) for form in forms]
                matching_forms = [score for score in scores if score is not None]
                if matching_forms:
                    matches.append(min(matching_forms))
            if matches:
                best_rank, overlap = min(matches)
                ranked.append((best_rank, -len(matches), overlap, asset_id.casefold(), asset_id))
        return [{"asset_id": row[-1], "name": self._names[row[-1]]} for row in sorted(ranked)[:MAX_CANDIDATES]]

    def neighbors(self, anchor: str, hops: int, offset: int) -> dict:
        if not isinstance(anchor, str) or anchor not in self._names:
            raise ValueError("The neighbor lookup requires a known asset identifier.")
        if type(hops) is not int or hops not in (1, 2) or type(offset) is not int or offset not in OFFSETS:
            raise ValueError("The neighbor lookup hop count or page offset is outside its bounds.")
        seeds = {anchor}
        if hops == 2:
            seeds.update(self._neighbors.get(anchor, ()))
        incident = sorted({number for seed in seeds for number in self._incident.get(seed, ())})
        end = offset + PAGE_SIZE
        return {
            "rows": [dict(self._rows[number]) for number in incident[offset:end]],
            "next_offset": end if end < len(incident) else None,
        }
