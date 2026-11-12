"""Explicit, reproducible live smoke run; this is not part of offline pytest.

Example:
    python scripts/run_analysis.py --provider openai --model gpt-6-sol \
        --changes 1,3 --request "Analyze the selected engineering changes" \
        --output tmp/live-analysis.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from llm4cia.agents import AgentTeam
from llm4cia.config import Settings
from llm4cia.graph import GraphDBClient, RDFLibGraphClient
from llm4cia.providers import ModelProviderRegistry
from llm4cia.service import CIAService


class ObservedAgentTeam(AgentTeam):
    def _invoke(self, agent, text):
        role = "query" if agent is self.query_agent else "impact" if agent is self.impact_agent else "orchestrator"
        started = time.monotonic()
        print(f"Calling {role} agent", flush=True)
        result = super()._invoke(agent, text)
        print(f"{role} finished in {time.monotonic() - started:.1f}s", flush=True)
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run an explicitly requested live CIA smoke test.")
    parser.add_argument("--provider")
    parser.add_argument("--model")
    parser.add_argument("--changes", help="One-based change numbers separated by commas")
    parser.add_argument("--change-list-uri")
    parser.add_argument("--request", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = Settings.from_env()
    registry = ModelProviderRegistry(settings)
    graph = RDFLibGraphClient.from_files(settings.graph_files) if settings.graph_files else GraphDBClient(settings.graphdb_endpoint, settings.graphdb_timeout)
    service = CIAService(settings, registry, graph, team_factory=ObservedAgentTeam)
    numbers = [int(value.strip()) for value in args.changes.split(",")] if args.changes else None
    started = time.monotonic()
    result = service.analyze(args.request, model=args.model, provider=args.provider, change_indices=numbers, change_list_uri=args.change_list_uri)
    result["elapsed_seconds"] = round(time.monotonic() - started, 2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("provider", "model", "analysis_status", "iterations", "evidence_packet_count", "elapsed_seconds")}), flush=True)
    print(f"Saved analysis to {args.output}", flush=True)


if __name__ == "__main__":
    main()
