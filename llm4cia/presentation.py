"""Presentation of validated analysis, independent of Flask and model calls."""

from __future__ import annotations

import json
from typing import Any


class ImpactPresenter:
    def render(self, impact: dict[str, Any], iterations: int, stop_reasons: list[str]) -> str:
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
        lines.extend(["\nASSET IMPACT LIST", "Asset | Direct/Indirect | Status | Evidence refs"])
        for asset in assets:
            lines.append(" | ".join([
                asset.get("asset_name") or asset.get("asset_uri") or "unknown-asset",
                asset.get("impact_kind", "INDIRECT"),
                asset.get("evidence_status", "NOT_ESTABLISHED"),
                ", ".join(asset.get("evidence_refs", [])) or "-",
            ]))
        lines.append("\nDATA INSUFFICIENCY")
        if impact.get("needs_more_evidence"):
            lines.append("- Additional evidence or validation is required.")
        for missing in impact.get("missing_information", []):
            lines.append(f"- Needed: {missing.get('information_needed', '')} | Why: {missing.get('why_needed', '')}")
        lines.extend(f"- Orchestration early-stop: {reason}" for reason in stop_reasons)
        if not impact.get("needs_more_evidence") and not stop_reasons:
            lines.append("- None reported.")
        lines.extend(["\nIMPACT ANALYSIS (JSON)", json.dumps(impact, ensure_ascii=False, indent=2)])
        return "\n".join(lines)
