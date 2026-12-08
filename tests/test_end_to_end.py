"""Real TTL -> scoped agents -> validated evidence -> HTTP, without inference."""

import json
import pytest
from pathlib import Path
from types import SimpleNamespace

from llm4cia.agents import AgentTeam
from llm4cia.changes import AASChangeRepository
from llm4cia.config import Settings
from llm4cia.graph import RDFLibGraphClient
from llm4cia.providers import ModelProviderRegistry
from llm4cia.service import CIAService
from llm4cia.web import create_app


@pytest.mark.parametrize('numbers,show_details', [
    ((1,), True), ((1,), False), ((2,), False), ((3,), False), ((1, 3), False), ((3, 1), False),
])
def test_real_turtle_subset_flows_through_all_application_layers(tmp_path, numbers, show_details):
    rdf = Path(__file__).resolve().parents[1] / "rdf"
    graph = RDFLibGraphClient.from_files([rdf / name for name in ("AML.ttl", "EC.ttl", "KG_links.ttl")])
    repository = AASChangeRepository(graph)
    records = repository.select(list(numbers))
    settings = Settings.from_env(tmp_path, environ={
        "DEFAULT_PROVIDER": "openai", "OPENAI_API_KEY": "test-only-offline",
        "SHOW_EVIDENCE_DETAILS": str(show_details),
    })
    registry = ModelProviderRegistry(settings, model_factory=lambda **kwargs: object())

    def factory(**kwargs):
        store = kwargs["store"]
        class Agent:
            def __init__(self, role):
                self.role = role

            def invoke(self, payload, config=None):
                text = payload["messages"][0]["content"]
                if self.role == "orchestrator":
                    content = {"retrieval_tasks": ["Retrieve the selected targets' explicit identity"]} if "TASK=PLAN" in text else {"consistent": True, "issues": []}
                elif self.role == "query":
                    targets = " ".join(f"<{uri}>" for record in records for uri in record["target_uris"])
                    query = f"PREFIX aml: <https://w3id.org/hsu-aut/AutomationML#> SELECT ?asset WHERE {{ VALUES ?asset {{ {targets} }} ?asset a aml:InternalElement . }}"
                    return {"messages": [SimpleNamespace(content=query)]}
                else:
                    assets = []
                    assert "ACTUAL_EVIDENCE_PACKETS:" in text
                    assert all(("graphdb_results" in packet) == show_details for packet in store.packets)
                    for record in records:
                        for uri in record["target_uris"]:
                            reference = next(
                                f"{packet['packet_id']}:R{number}"
                                for packet in store.packets
                                for number, row in enumerate(packet["raw_results"]["results"]["bindings"], 1)
                                if any(term.get("type") == "uri" and term.get("value") == uri for term in row.values())
                            )
                            assets.append({"asset_uri": uri, "asset_name": "", "impact_kind": "DIRECT", "evidence_status": "CONFIRMED", "evidence_refs": [reference]})
                    content = {
                        "impact_level": "UNKNOWN", "needs_more_evidence": False, "missing_information": [],
                        "analyzed_change_uris": [record["uri"] for record in records],
                        "change_analyses": [{"change_uri": record["uri"], "impact_summary": "Selected target identity and operation are present in source evidence."} for record in records],
                        "affected_assets": assets,
                        "direct_impact": f"Only the selected mutation targets are included ({assets[0]['evidence_refs'][0]}).",
                        "indirect_impact": "No indirect effect is asserted in this software regression.",
                        "evidence_summary": "Typed source evidence from the actual checked-in graph.",
                        "recommendation": "Expert review is required for engineering conclusions.",
                    }
                return {"messages": [SimpleNamespace(content=json.dumps(content))]}

        def create_agent(**options):
            prompt = options["system_prompt"]
            role = "orchestrator" if "You are A_O" in prompt else "query" if "You are A_Q" in prompt else "impact"
            return Agent(role)
        return AgentTeam(**kwargs, agent_factory=create_agent)

    service = CIAService(settings, registry, graph, team_factory=factory)
    app = create_app(settings, service=service, registry=registry, graph_client=graph)
    payload = {"request": "اصلاح اول و سوم را تحلیل کن", "provider": "openai"} if numbers == (1,3) else {"request":"Analyze the selected engineering changes","provider":"openai","change_indices":list(numbers)}
    client = app.test_client()
    response = client.post("/analyze", json=payload)
    assert response.status_code == 200
    result = response.get_json()
    assert result["complete"]
    # Output follows the source list's explicit AAS order, independently of input order.
    assert [record["number"] for record in result["selected_changes"]] == sorted(numbers)
    assert {asset["asset_uri"] for asset in result["impact_json"]["affected_assets"]} == {record["target_uris"][0] for record in records}
    assert result["consistency_checked"]
    assert result["query"] and result["evidence_packets"]
    assert ('id="resultCount"' in client.get("/").get_data(as_text=True)) == show_details
    assert "Only the selected mutation targets are included" in result["impact"]
    assert "Expert review is required" in result["impact"]
    if show_details:
        assert "graphdb_results" in result["evidence_packets"][0]
        assert all(not packet["truncated"] for packet in result["evidence_packets"])
        assert set(result["change_sources"]) == {record["uri"] for record in records}
        assert result["impact_json"]["affected_assets"][0]["evidence_refs"][0] in result["results"]
        assert "Evidence refs" in result["impact"] and "IMPACT ANALYSIS (JSON)" in result["impact"]
    else:
        assert "results" not in result and "change_sources" not in result
        assert all(set(packet) == {"packet_id", "query", "source_task", "visible_row_count"} for packet in result["evidence_packets"])
        assert all("evidence_refs" not in asset for asset in result["impact_json"]["affected_assets"])
        assert result["impact_json"]["direct_impact"] == "Only the selected mutation targets are included."
        assert "Evidence refs" not in result["impact"] and "IMPACT ANALYSIS (JSON)" not in result["impact"]
