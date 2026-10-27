"""Resolve unnumbered natural-language requests against an explicit catalog."""

from __future__ import annotations

import json
import re
from typing import Any

from .selection import ChangeSelector


_SELECTION_ERROR = "Specify change numbers and, when needed, a change list URI so the requested changes can be selected unambiguously."
_LABEL_PREDICATES = {
    "https://w3id.org/hsu-aut/AutomationML#hasName",
    "http://www.w3.org/2000/01/rdf-schema#label",
}


class ChangeScopeResolver:
    """Keep record selection separate from impact reasoning.

    Numbered requests have already been resolved deterministically by the
    repository. An unnumbered request must explicitly select all records or
    obtain an exact URI subset from the orchestration role's catalog review.
    """

    @staticmethod
    def _explicit_all(user_request: str) -> bool:
        normalized = ChangeSelector.normalize(user_request)
        # Only a complete, unqualified expression can bypass semantic scope
        # resolution. Looking for a phrase plus a finite list of disallowed
        # qualifiers misses e.g. "all changes concerning X" or later clauses.
        # More elaborate valid requests still work through the catalog planner.
        english = (
            r"(?:please\s+)?"
            r"(?:(?:analy[sz]e|review|assess|evaluate|inspect|show|list|consider)\s+)?"
            r"(?:(?:the\s+)?(?:impacts?|effects?|consequences)\s+(?:of|for)\s+)?"
            r"all\s+(?:the\s+)?(?:engineering\s+)?(?:change\s+records|changes|records|modifications)"
            r"(?:\s+and\s+their\s+(?:dependencies|impacts|effects))?"
            r"(?:\s+please)?[.!?]*"
        )
        persian = (
            r"(?:لطفا\s+)?(?:(?:تاثیر|تأثیر|اثرات|پیامدهای)\s+)?"
            r"(?:همه|تمام|کلیه)\s+(?:تغییرات|اصلاحات|رکوردها|رکوردهای\s+تغییر)"
            r"(?:\s+(?:را|رو))?"
            r"(?:\s+(?:بررسی|تحلیل|آنالیز|ارزیابی)\s+(?:کن|کنید|بکن|بکنید))?[.!?؟]*"
        )
        return re.fullmatch(english, normalized) is not None or re.fullmatch(persian, normalized) is not None

    @staticmethod
    def _catalog(candidates: list[dict[str, Any]]) -> str:
        catalog = []
        for record in candidates:
            if not isinstance(record, dict) or not isinstance(record.get("uri"), str) or not record["uri"].strip():
                raise ValueError(_SELECTION_ERROR)
            targets = record.get("target_uris", [])
            targets = [target for target in targets if isinstance(target, str)] if isinstance(targets, list) else []
            labels: dict[str, list[str]] = {}
            for fact in record.get("facts", []):
                if not isinstance(fact, dict) or fact.get("subject") not in targets or fact.get("predicate") not in _LABEL_PREDICATES:
                    continue
                term = fact.get("object")
                if not isinstance(term, dict) or term.get("type") not in {"literal", "typed-literal"} or not isinstance(term.get("value"), str):
                    continue
                values = labels.setdefault(fact["subject"], [])
                if term["value"] not in values:
                    values.append(term["value"])
            catalog.append({
                "uri": record["uri"],
                "list_uri": record.get("list_uri"),
                "number": record.get("number"),
                "type": record.get("type"),
                "target_uris": targets,
                "target_labels": labels,
                "state_differences": record.get("state_differences", []),
            })
        try:
            return json.dumps(catalog, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise ValueError(_SELECTION_ERROR) from None

    def resolve(
        self,
        user_request: str,
        candidates: list[dict[str, Any]],
        numbers: tuple[int, ...] | None,
        planner: Any,
    ) -> list[dict[str, Any]]:
        if numbers is not None:
            return candidates
        if not candidates:
            return []
        if not isinstance(user_request, str) or not user_request.strip():
            raise ValueError(_SELECTION_ERROR)
        if self._explicit_all(user_request):
            return candidates

        resolved = planner.resolve_scope(user_request, catalog_context=self._catalog(candidates))
        if not isinstance(resolved, dict):
            raise ValueError(_SELECTION_ERROR)
        mode, uris = resolved.get("mode"), resolved.get("change_uris")
        if not isinstance(mode, str) or not isinstance(uris, list) or any(not isinstance(uri, str) or not uri for uri in uris):
            raise ValueError(_SELECTION_ERROR)
        if mode == "INFORMATIONAL":
            if uris:
                raise ValueError(_SELECTION_ERROR)
            return []
        if mode != "CIA" or not uris or len(set(uris)) != len(uris):
            raise ValueError(_SELECTION_ERROR)
        chosen = set(uris)
        selected = [record for record in candidates if record["uri"] in chosen]
        # Duplicate URI membership across distinct lists is ambiguous even
        # though the returned URI occurs in the catalog.
        if len(selected) != len(uris) or {record["uri"] for record in selected} != chosen:
            raise ValueError(_SELECTION_ERROR)
        return selected
