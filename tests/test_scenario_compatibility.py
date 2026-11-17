"""Native AAS 3.0 exports retain source facts and explicit ordered identity."""

import re
import json
from types import SimpleNamespace

import pytest
from rdflib import BNode, Namespace, URIRef

from llm4cia.changes import AASChangeRepository, ChangeSelectionError
from llm4cia.graph import RDFLibGraphClient

A = Namespace("https://admin-shell.io/aas/3/0/")
AML = Namespace("https://w3id.org/hsu-aut/AutomationML#")


def export(tmp_path, *, duplicate_state_id=False, broken_key_order=False):
    source = '''
@prefix a: <https://admin-shell.io/aas/3/0/> .
@prefix aml: <https://w3id.org/hsu-aut/AutomationML#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
<urn:change-sm> a a:Submodel;
 a:Referable/idShort "FormalizedEngineeringChange";
 a:Submodel/submodelElements <urn:changes> .
<urn:changes> a a:SubmodelElementList; a:Referable/idShort "ChangeRecords";
 a:SubmodelElementList/value _:record2, _:record0 .
_:record0 a a:SubmodelElementCollection; a:index 0; a:SubmodelElementCollection/value
 [ a:index 0; a:Referable/idShort "ChangeType"; a:Property/value "PATCH" ],
 [ a:index 4; a:Referable/idShort "ItemChange"; a:SubmodelElementCollection/value
  [ a:index 2; a:Referable/idShort "AMLElement"; a:ReferenceElement/value _:aml-ref ],
  [ a:index 0; a:Referable/idShort "TechnicalDataCurrentState"; a:ReferenceElement/value _:old-ref ],
  [ a:index 1; a:Referable/idShort "TechnicalDataChanges"; a:ReferenceElement/value _:new-ref ] ] .
_:record2 a a:SubmodelElementCollection; a:index 2; a:SubmodelElementCollection/value
 [ a:index 0; a:Referable/idShort "ChangeType"; a:Property/value "DELETE" ],
 [ a:index 4; a:Referable/idShort "ItemChange"; a:SubmodelElementCollection/value
  [ a:index 2; a:Referable/idShort "AMLElement"; a:ReferenceElement/value _:aml-ref ] ] .
_:aml-ref a:Reference/keys
 [ a:index 0; a:Key/type a:KeyTypes/Submodel; a:Key/value "urn:aml-root" ],
 [ a:index 1; a:Key/type a:KeyTypes/File; a:Key/value "AMLFile" ],
 [ a:index FRAGMENT_INDEX; a:Key/type a:KeyTypes/FragmentReference; a:Key/value "unit-9" ] .
_:old-ref a:Reference/keys [ a:index 0; a:Key/type a:KeyTypes/Submodel; a:Key/value "urn:old-state" ] .
_:new-ref a:Reference/keys [ a:index 0; a:Key/type a:KeyTypes/Submodel; a:Key/value "urn:new-state" ] .
<urn:old-state> a a:Submodel; a:Identifiable/id "urn:old-state";
 a:Submodel/submodelElements [ a:Referable/idShort "pressure"; a:Property/value "0"^^xsd:decimal ] .
<urn:new-state> a a:Submodel; a:Identifiable/id "urn:new-state";
 a:Submodel/submodelElements [ a:Referable/idShort "pressure"; a:Property/value "2.5"^^xsd:decimal ] .
aml:unit-9 a aml:InternalElement; aml:hasName "A plant unit" .
'''.replace("FRAGMENT_INDEX", "0" if broken_key_order else "2")
    if duplicate_state_id:
        source += '<urn:other> a a:Submodel; a:Identifiable/id "urn:old-state" .'
    source = re.sub(r"a:([A-Za-z]+/[A-Za-z]+)", lambda match: "<" + str(A) + match.group(1) + ">", source)
    path = tmp_path / "native-export.ttl"
    path.write_text(source, encoding="utf-8")
    return path


def test_native_export_auto_loading_preserves_explicit_indices_and_actual_predicates(tmp_path):
    client = RDFLibGraphClient.from_files([export(tmp_path)])
    records = AASChangeRepository(client).select([3, 1])
    assert [record["number"] for record in records] == [1, 3]
    assert all(record["target_uris"] == [str(AML["unit-9"])] for record in records)
    assert not any(record["blocking_warnings"] for record in records)
    delta = records[0]["state_differences"]
    assert delta == [{"path": ["pressure"], "current_values": [{"type": "literal", "value": "0", "datatype": "http://www.w3.org/2001/XMLSchema#decimal"}],
                      "changed_values": [{"type": "literal", "value": "2.5", "datatype": "http://www.w3.org/2001/XMLSchema#decimal"}], "kind": "modified"}]
    assert str(A["Property/value"]) in {fact["predicate"] for fact in records[0]["facts"]}
    assert str(A["SubmodelElementList/value"]) in {fact["predicate"] for fact in records[0]["facts"]}
    assert "https://admin-shell.io/aas/3/value" not in {fact["predicate"] for record in records for fact in record["facts"]}
    with pytest.raises(ChangeSelectionError, match="absent"):
        AASChangeRepository(client).select([2])


def test_skolem_names_are_repeatable_and_use_no_parser_blank_labels(tmp_path):
    source = export(tmp_path)
    first = RDFLibGraphClient.from_files([source])
    second = RDFLibGraphClient.from_files([source])
    assert set(first.graph) == set(second.graph)
    assert AASChangeRepository(first).select([1])[0]["uri"] == AASChangeRepository(second).select([1])[0]["uri"]
    info = first.status()["skolemization"]
    assert info["method"] == "explicit-rooted-path-v1"
    assert info["sources"][0]["name"] == source.name
    assert len(info["sources"][0]["sha256"]) == 64
    assert info["unresolved_blank_node_count"] == 0


def test_ambiguous_unindexed_blank_siblings_remain_unresolved(tmp_path):
    source = tmp_path / "ambiguous.ttl"
    source.write_text('<urn:owner> <urn:children> [ <urn:x> "a" ], [ <urn:x> "b" ] .', encoding="utf-8")
    client = RDFLibGraphClient.from_files([source], skolemize_blank_nodes=True)
    assert len({obj for obj in client.graph.objects(URIRef("urn:owner"), URIRef("urn:children")) if isinstance(obj, BNode)}) == 2
    assert client.status()["skolemization"]["unresolved_blank_node_count"] == 2


def test_duplicate_technical_submodel_identifiers_do_not_resolve_by_label(tmp_path):
    records = AASChangeRepository(RDFLibGraphClient.from_files([export(tmp_path, duplicate_state_id=True)])).select([1])
    assert records[0]["blocking_warnings"]
    assert records[0]["state_differences"] == []
    assert not any(fact["subject"] == "urn:other" for fact in records[0]["current_state"])


def test_duplicate_fragment_key_index_cannot_create_an_aml_match(tmp_path):
    record = AASChangeRepository(RDFLibGraphClient.from_files([export(tmp_path, broken_key_order=True)])).select([1])[0]
    assert record["target_uris"] == []
    assert record["blocking_warnings"]


def test_explicit_skolemization_opt_out_leaves_missing_source_branches_visible(tmp_path):
    client = RDFLibGraphClient.from_files([export(tmp_path)], skolemize_blank_nodes=False)
    with pytest.raises(ChangeSelectionError, match="stable resource URIs"):
        AASChangeRepository(client).select()


def test_incomplete_multi_key_reference_cannot_masquerade_as_single_submodel_key(tmp_path):
    source = export(tmp_path)
    with source.open("a", encoding="utf-8") as out:
        out.write(f'\n_:old-ref <{A["Reference/keys"]}> [ <{A["index"]}> 1; <{A["Key/type"]}> <{A["KeyTypes/Property"]}> ] .')
    record = AASChangeRepository(RDFLibGraphClient.from_files([source])).select([1])[0]
    assert record["blocking_warnings"]
    assert record["state_differences"] == []
    assert not any(fact["subject"] == "urn:old-state" for fact in record["current_state"])


def test_post_optional_unresolved_old_state_does_not_block_valid_creation_state(tmp_path):
    source = export(tmp_path, duplicate_state_id=True)
    source.write_text(source.read_text(encoding="utf-8").replace('"PATCH"', '"POST"'), encoding="utf-8")
    record = AASChangeRepository(RDFLibGraphClient.from_files([source])).select([1])[0]
    assert record["type"] == "POST"
    assert record["warnings"]
    assert record["state_differences"] == []
    assert record["blocking_warnings"] == []


def test_post_still_requires_unambiguous_resolved_creation_state(tmp_path):
    source = export(tmp_path)
    text = source.read_text(encoding="utf-8").replace('"PATCH"', '"POST"')
    text += f'<urn:other> a <{A["Submodel"]}>; <{A["Identifiable/id"]}> "urn:new-state" .'
    source.write_text(text, encoding="utf-8")
    record = AASChangeRepository(RDFLibGraphClient.from_files([source])).select([1])[0]
    assert record["type"] == "POST"
    assert record["blocking_warnings"]


def test_typed_native_change_record_shape_does_not_depend_on_submodel_display_name(tmp_path):
    source = export(tmp_path)
    source.write_text(source.read_text(encoding="utf-8").replace('"FormalizedEngineeringChange"', '"A custom change package"'), encoding="utf-8")
    records = AASChangeRepository(RDFLibGraphClient.from_files([source])).select([1, 3])
    assert len(records) == 2
    assert all(record["discovery_method"] == "typed_record_structure" for record in records)
    assert not any(record["blocking_warnings"] for record in records)


def test_untyped_lookalike_with_unknown_name_is_not_a_formalized_change_package(tmp_path):
    source = export(tmp_path)
    text = source.read_text(encoding="utf-8").replace('"FormalizedEngineeringChange"', '"A custom change package"')
    text = text.replace('a a:SubmodelElementCollection;', '')
    source.write_text(text, encoding="utf-8")
    with pytest.raises(ChangeSelectionError, match="No deterministic"):
        AASChangeRepository(RDFLibGraphClient.from_files([source])).select()


@pytest.mark.parametrize("selection_mode", ["numbered", "unnumbered"])
def test_native_relative_source_record_iris_keep_exact_scope_through_full_service(tmp_path, selection_mode):
    from llm4cia.agents import AgentTeam
    from llm4cia.config import ProviderSettings, Settings
    from llm4cia.providers import ModelProviderRegistry
    from llm4cia.service import CIAService

    source = export(tmp_path)
    text = source.read_text(encoding="utf-8")
    for number in (0, 2):
        text = text.replace(f"_:record{number}", f"<https%3A%2F%2Fexample.test%2FChangeRecords%5B{number}%5D.None>")
    source.write_text(text, encoding="utf-8")
    graph = RDFLibGraphClient.from_files([source])
    records = AASChangeRepository(graph).select([1, 3])
    expected = {record["uri"] for record in records}
    assert len(expected) == 2 and all(uri.startswith("file:///") for uri in expected)
    settings = Settings(providers={"offline": ProviderSettings("offline", "test-only-offline", "http://localhost", ("offline",), "offline")}, default_provider="offline", analysis_cache_size=0)
    registry = ModelProviderRegistry(settings, model_factory=lambda **kwargs: object())
    calls = {"impact": 0, "orchestrator": 0, "query": 0}

    def factory(**kwargs):
        store = kwargs["store"]

        class Agent:
            def __init__(self, role):
                self.role = role

            def invoke(self, payload, config=None):
                calls[self.role] += 1
                if self.role == "orchestrator":
                    message = payload["messages"][0]["content"]
                    content = {"mode": "CIA", "change_uris": sorted(expected)} if message.startswith("TASK=RESOLVE_SCOPE") else {"consistent": True, "issues": []}
                elif self.role == "query":
                    raise AssertionError("Prepared offline retrieval must not need query inference.")
                else:
                    reference = next(
                        f"{packet['packet_id']}:R{number}"
                        for packet in store.packets
                        for number, row in enumerate(packet["raw_results"]["results"]["bindings"], 1)
                        if any(term.get("type") == "uri" and term.get("value") == str(AML["unit-9"]) for term in row.values())
                    )
                    content = {
                        "impact_level": "UNKNOWN", "needs_more_evidence": False, "missing_information": [],
                        "analyzed_change_uris": sorted(expected),
                        "change_analyses": [{"change_uri": uri, "impact_summary": "Explicit selected operation and target are recorded."} for uri in sorted(expected)],
                        "affected_assets": [{"asset_uri": str(AML["unit-9"]), "asset_name": "A plant unit", "impact_kind": "DIRECT", "evidence_status": "CONFIRMED", "evidence_refs": [reference]}],
                        "direct_impact": "The exact selected AML target is identified.",
                        "indirect_impact": "Physical propagation is not established.",
                        "evidence_summary": "Only actual source rows are cited.", "recommendation": "Expert review is required for engineering conclusions.",
                    }
                return {"messages": [SimpleNamespace(content=json.dumps(content))]}

        def create_agent(**options):
            prompt = options["system_prompt"]
            return Agent("orchestrator" if "You are A_O" in prompt else "query" if "You are A_Q" in prompt else "impact")

        return AgentTeam(**kwargs, agent_factory=create_agent)

    result = CIAService(settings, registry, graph, team_factory=factory).analyze(
        "Analyze the plant unit modifications and their explicit dependencies.",
        change_indices=[3, 1] if selection_mode == "numbered" else None,
    )
    assert result["complete"] is True
    assert result["impact_json"]["validation_errors"] == []
    assert set(result["impact_json"]["analyzed_change_uris"]) == expected
    assert {item["change_uri"] for item in result["impact_json"]["change_analyses"]} == expected
    assert [record["number"] for record in result["selected_changes"]] == [1, 3]
    assert result["consistency_checked"] is True
    assert calls == {"impact": 1, "orchestrator": 1 + (selection_mode == "unnumbered"), "query": 0}
