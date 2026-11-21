"""Presentation of validated analysis, independent of Flask and model calls."""

from __future__ import annotations

import json
import re
from typing import Any


_ROW_ID = r"Q[1-9]\d*:R[1-9]\d*"
_ROW_LIST = rf"{_ROW_ID}(?:[ \t]*(?:[,;–—-]|[ \t]and[ \t])[ \t]*{_ROW_ID})*"
_INLINE_REFERENCES = re.compile(
    r"""(?P<literal>"(?:[^"\\\n]|\\.)*"|(?<!\w)'(?:[^'\\\n]|\\.)*'|`[^`\n]*`)"""
    rf"|[ \t]*(?:\([ \t]*{_ROW_LIST}[ \t]*\)|\[[ \t]*{_ROW_LIST}[ \t]*\])"
    rf"|[ \t]*(?<![\w:/-]){_ROW_LIST}(?![\w:/-])"
)


def without_row_references(value: Any) -> Any:
    """Project validated output into a view without structured or inline citations."""
    if isinstance(value, dict):
        return {
            key: item if key in {"asset_uri", "asset_name", "change_uri", "analyzed_change_uris"} else without_row_references(item)
            for key, item in value.items() if key != "evidence_refs"
        }
    if isinstance(value, list):
        return [without_row_references(item) for item in value]
    if isinstance(value, str):
        return _INLINE_REFERENCES.sub(lambda match: match["literal"] or "", value).strip()
    return value


class ImpactPresenter:
    def render(
        self, impact: dict[str, Any], iterations: int, stop_reasons: list[str], *,
        include_evidence_details: bool = True,
    ) -> str:
        assets = impact.get("affected_assets", [])
        lines = [
            "IMPACT SUMMARY CARD",
            f"- Impact level: {impact.get('impact_level', 'UNKNOWN')}",
            f"- Direct assets: {sum(asset.get('impact_kind') == 'DIRECT' for asset in assets)}",
            f"- Indirect assets: {sum(asset.get('impact_kind') == 'INDIRECT' for asset in assets)}",
            f"- NOT_ESTABLISHED assets: {sum(asset.get('evidence_status') == 'NOT_ESTABLISHED' for asset in assets)}",
            f"- Iterations used: {iterations}",
            "\nCHANGE COVERAGE",
        ]
        for change in impact.get("change_analyses", []):
            if isinstance(change, dict):
                lines.append(f"- {change.get('change_uri', '')}: {change.get('impact_summary', '')}")
        columns = "Asset | Direct/Indirect | Status"
        if include_evidence_details:
            columns += " | Evidence refs"
        lines.extend(["\nASSET IMPACT LIST", columns])
        for asset in assets:
            cells = [
                asset.get("asset_name") or asset.get("asset_uri") or "unknown-asset",
                asset.get("impact_kind", "INDIRECT"),
                asset.get("evidence_status", "NOT_ESTABLISHED"),
            ]
            if include_evidence_details:
                cells.append(", ".join(asset.get("evidence_refs", [])) or "-")
            lines.append(" | ".join(cells))
        if not include_evidence_details:
            for key, title in (
                ("direct_impact", "DIRECT IMPACT"),
                ("indirect_impact", "INDIRECT IMPACT"),
                ("evidence_summary", "EVIDENCE SUMMARY"),
                ("recommendation", "RECOMMENDATION"),
            ):
                if impact.get(key):
                    lines.extend([f"\n{title}", impact[key]])
        lines.append("\nDATA INSUFFICIENCY")
        if impact.get("needs_more_evidence"):
            lines.append("- Additional evidence or validation is required.")
        for missing in impact.get("missing_information", []):
            lines.append(f"- Needed: {missing.get('information_needed', '')} | Why: {missing.get('why_needed', '')}")
        lines.extend(f"- Orchestration early-stop: {reason}" for reason in stop_reasons)
        if not impact.get("needs_more_evidence") and not stop_reasons:
            lines.append("- None reported.")
        if include_evidence_details:
            lines.extend(["\nIMPACT ANALYSIS (JSON)", json.dumps(impact, ensure_ascii=False, indent=2)])
        return "\n".join(lines)
