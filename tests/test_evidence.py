"""Evidence provenance checks independent of a model or a live graph."""

import copy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time

import pytest

from llm4cia.evidence import EvidenceError, EvidenceStore, ImpactValidator, is_resource_uri


def result(*rows):
    return {"head": {"vars": ["asset", "label"]}, "results": {"bindings": list(rows)}}


def row(uri="urn:asset:changed", label="Changed asset"):
    return {
        "asset": {"type": "uri", "value": uri},
        "label": {"type": "literal", "value": label, "xml:lang": "en"},
        "quantity": {"type": "literal", "value": "2.50", "datatype": "http://www.w3.org/2001/XMLSchema#decimal"},
    }


def impact(**updates):
    valid = {
        "impact_level": "LOW",
        "needs_more_evidence": False,
        "missing_information": [],
        "affected_assets": [{
            "asset_uri": "urn:asset:changed", "asset_name": "Changed asset",
            "impact_kind": "DIRECT", "evidence_status": "CONFIRMED",
            "evidence_refs": ["Q1:R1"],
        }],
        "direct_impact": "The selected target has an explicit changed property.",
        "indirect_impact": "No indirect effect established.",
        "evidence_summary": "The target is present in Q1:R1.",
        "recommendation": "Validate the proposed modification.",
    }
    return {**valid, **updates}


def test_numbering_preserves_original_typed_results_and_isolates_mutations():
    raw = result(row())
    original = copy.deepcopy(raw)
    store = EvidenceStore()
    first = store.add("SELECT * WHERE { ?s ?p ?o }", raw, "selected target")
    second = store.add("ASK { ?s ?p ?o }", {"head": {}, "boolean": False})
    assert first["packet_id"] == "Q1"
    assert "Q1:R1" in first["graphdb_results"]
    assert first["raw_results"] == original
    assert second["packet_id"] == "Q2"
    assert "Q2:R1" in second["graphdb_results"]
    assert second["meaningful"] is True
    assert '"boolean": false' in second["graphdb_results"]
    assert "selected target" in store.context()
    raw["results"]["bindings"][0]["asset"]["value"] = "urn:mutated:input"
    first["raw_results"]["results"]["bindings"].clear()
    snapshot = store.packets
    snapshot.clear()
    assert store.packets[0]["raw_results"] == original
    assert store.validates_asset_reference("Q1:R1", "urn:asset:changed")


def test_parallel_packets_have_unique_ids_and_unmixed_reference_rows(monkeypatch):
    import llm4cia.evidence as module

    original_dumps = module.json.dumps
    def yielding_dumps(*args, **kwargs):
        time.sleep(0.001)  # Force scheduling between ID allocation and append.
        return original_dumps(*args, **kwargs)
    monkeypatch.setattr(module.json, "dumps", yielding_dumps)
    workers, count = 8, 64
    ready = Barrier(workers)
    store = EvidenceStore()
    def add(number):
        ready.wait(timeout=10)
        uri = f"urn:parallel:asset:{number}"
        return uri, store.add("SELECT * WHERE { ?s ?p ?o }", result(row(uri)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        added = list(pool.map(add, range(count)))
    assert len({packet["packet_id"] for _, packet in added}) == count
    assert {packet["packet_id"] for packet in store.packets} == {f"Q{n}" for n in range(1, count + 1)}
    assert all(store.validates_asset_reference(f"{packet['packet_id']}:R1", uri) for uri, packet in added)


def test_derived_context_keeps_source_queries_for_audit_without_prompt_duplication():
    store = EvidenceStore()
    actual = ["SELECT * WHERE { <urn:source:only-in-audit> ?p ?o }"]
    packet = store.add("DERIVED SOURCE CONTEXT: selected facts, partition 1", result(row()), "selected_change_context", source_queries=actual)
    assert packet["query_kind"] == "derived_context"
    assert packet["retrieval_queries"] == actual
    actual.clear()
    assert store.packets[0]["retrieval_queries"]
    assert "DERIVED SOURCE CONTEXT" in store.context()
    assert "urn:source:only-in-audit" not in store.context()


def test_verified_uri_row_retains_status_and_complete_result():
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    parsed = impact()
    checked = ImpactValidator(store).validate(parsed)
    assert checked["affected_assets"][0]["evidence_status"] == "CONFIRMED"
    assert checked["needs_more_evidence"] is False
    assert checked["validation_errors"] == []
    assert "validation_errors" not in parsed


@pytest.mark.parametrize("refs", [["Q999:R999"], ["Q1:R2"], ["DEP:urn:asset:changed"], ["Q1:R1", "Q9:R1"], "Q1:R1", [], None])
def test_missing_and_invented_references_cannot_establish_asset_impact(refs):
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    data = impact()
    data["affected_assets"][0]["evidence_refs"] = refs
    checked = store.validate_impact(data)
    assert checked["affected_assets"][0]["evidence_status"] == "NOT_ESTABLISHED"
    assert checked["needs_more_evidence"] is True
    assert checked["missing_information"][0]["retrieval_task_for_sparql_agent"]
    assert all(store.validates_asset_reference(ref, "urn:asset:changed") for ref in checked["affected_assets"][0]["evidence_refs"])


@pytest.mark.parametrize("binding", [
    {"asset": {"type": "uri", "value": "urn:asset:other"}},
    {"asset": {"type": "literal", "value": "urn:asset:changed"}},
    {"asset": {"type": "bnode", "value": "urn:asset:changed"}},
])
def test_a_citation_must_contain_the_same_asset_as_a_uri(binding):
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(binding))
    checked = store.validate_impact(impact())
    assert checked["affected_assets"][0]["evidence_status"] == "NOT_ESTABLISHED"
    assert checked["affected_assets"][0]["evidence_refs"] == []


def test_ask_reference_does_not_identify_an_asset():
    store = EvidenceStore()
    store.add("ASK { <urn:asset:changed> ?p ?o }", {"boolean": True})
    assert store.validate_impact(impact())["affected_assets"][0]["evidence_status"] == "NOT_ESTABLISHED"


def test_truncation_is_explicit_and_does_not_certify_complete_coverage():
    store = EvidenceStore(max_rows=1)
    packet = store.add("SELECT * WHERE { ?s ?p ?o }", result(row(), row("urn:asset:hidden")))
    assert packet["row_count"] == 2
    assert packet["visible_row_count"] == 1
    assert packet["truncated"] is True
    assert "TRUNCATED" in packet["graphdb_results"]
    assert store.reference_row("Q1:R2") is None
    checked = store.validate_impact(impact())
    assert checked["needs_more_evidence"] is True
    assert any("truncated" in item for item in checked["validation_errors"])
    assert checked["missing_information"]


@pytest.mark.parametrize("payload", [None, [], {}, {"needs_more_evidence": "false"}, {
    "impact_level": [], "needs_more_evidence": None, "affected_assets": None,
    "missing_information": "unknown", "analyzed_change_uris": {}, "change_analyses": None,
}, {"affected_assets": [{"asset_uri": [], "evidence_status": [], "impact_kind": []}]}])
def test_missing_or_malformed_essential_schema_fails_closed(payload):
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    checked = store.validate_impact(payload)
    assert checked["needs_more_evidence"] is True
    assert isinstance(checked["affected_assets"], list)
    assert isinstance(checked["missing_information"], list)
    assert checked["validation_errors"]


def test_cited_unknown_physical_effect_can_be_a_complete_bounded_answer():
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    data = impact()
    data["affected_assets"][0]["evidence_status"] = "NOT_ESTABLISHED"
    data["direct_impact"] = "The graph neighbor is identified; its physical consequence is not established."
    checked = store.validate_impact(data)
    assert checked["affected_assets"][0]["evidence_status"] == "NOT_ESTABLISHED"
    assert checked["affected_assets"][0]["evidence_refs"] == ["Q1:R1"]
    assert checked["needs_more_evidence"] is False
    assert checked["missing_information"] == []
    assert checked["validation_errors"] == []


@pytest.mark.parametrize("invalid_field,value", [
    ("asset_uri", ""), ("impact_kind", "unknown-kind"),
    ("evidence_refs", ["Q999:R999"]), ("evidence_refs", []),
])
def test_unknown_physical_effect_does_not_excuse_invalid_provenance(invalid_field, value):
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    data = impact()
    data["affected_assets"][0]["evidence_status"] = "NOT_ESTABLISHED"
    data["affected_assets"][0][invalid_field] = value
    checked = store.validate_impact(data)
    assert checked["needs_more_evidence"] is True
    assert checked["missing_information"]
    assert checked["validation_errors"]


@pytest.mark.parametrize("model_flag", [True, False])
def test_deliberate_uncertainty_preserves_model_reported_essential_missing_context(model_flag):
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    data = impact(needs_more_evidence=model_flag, missing_information=[{
        "information_needed": "The selected operation's current value is unresolved.",
        "why_needed": "The requested before/after comparison needs that source fact.",
        "retrieval_task_for_sparql_agent": "Retrieve the selected record's current technical data.",
    }])
    data["affected_assets"][0]["evidence_status"] = "NOT_ESTABLISHED"
    checked = store.validate_impact(data)
    assert checked["needs_more_evidence"] is True
    assert checked["missing_information"] == data["missing_information"]


def test_unknown_effect_does_not_override_truncated_or_controlled_cap_requirements():
    store = EvidenceStore(max_rows=1)
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row(), row("urn:other:asset")))
    store.mark_incomplete("Dependency retrieval exceeded capacity.", "Retrieve the unresolved target's narrower explicit relationships.")
    data = impact()
    data["affected_assets"][0]["evidence_status"] = "NOT_ESTABLISHED"
    checked = store.validate_impact(data)
    assert checked["needs_more_evidence"] is True
    assert any("truncated" in item for item in checked["validation_errors"])
    assert "Dependency retrieval exceeded capacity." in checked["validation_errors"]


def test_empty_results_cannot_turn_a_bare_negative_claim_into_complete_analysis():
    store = EvidenceStore()
    packet = store.add("SELECT * WHERE { ?s ?p ?o }", result())
    assert packet["meaningful"] is False
    checked = store.validate_impact(impact(affected_assets=[]))
    assert checked["needs_more_evidence"] is True


def test_valid_selected_change_coverage_fields_are_preserved_for_service_scope_check():
    store = EvidenceStore()
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    checked = store.validate_impact(impact(
        analyzed_change_uris=["urn:change:selected"],
        change_analyses=[{"change_uri": "urn:change:selected", "impact_summary": "Property update."}],
    ))
    assert checked["analyzed_change_uris"] == ["urn:change:selected"]
    assert checked["change_analyses"][0]["change_uri"] == "urn:change:selected"
    assert checked["needs_more_evidence"] is False


def test_repository_selected_file_iri_is_valid_only_as_a_change_identifier():
    source_uri = "file:///workspace/export/https%3A%2F%2Fexample.test%2FChangeRecords%5B0%5D.None"
    store = EvidenceStore()
    store.set_selected_change_uris([source_uri])
    store.add("DERIVED SOURCE CONTEXT", result({**row(), "record": {"type": "uri", "value": source_uri}}), "selected_change_context")
    data = impact(analyzed_change_uris=[source_uri], change_analyses=[{"change_uri": source_uri, "impact_summary": "Property update."}])
    checked = store.validate_impact(data)
    assert checked["analyzed_change_uris"] == [source_uri]
    assert checked["change_analyses"] == data["change_analyses"]
    assert checked["validation_errors"] == []
    assert checked["needs_more_evidence"] is False
    assert not is_resource_uri(source_uri)
    data["affected_assets"][0]["asset_uri"] = source_uri
    checked = store.validate_impact(data)
    assert checked["affected_assets"][0]["evidence_status"] == "NOT_ESTABLISHED"
    assert checked["affected_assets"][0]["evidence_refs"] == []
    assert checked["needs_more_evidence"] is True


def test_forged_source_task_and_bound_file_iri_do_not_authorize_record_identity():
    source_uri = "file:///workspace/export/not-selected.ttl#record"
    store = EvidenceStore()
    store.add("SELECT ?record WHERE { BIND(<file:///workspace/export/not-selected.ttl#record> AS ?record) }",
              result({**row(), "record": {"type": "uri", "value": source_uri}}), "selected_change_context")
    data = impact(analyzed_change_uris=[source_uri], change_analyses=[{"change_uri": source_uri, "impact_summary": "Untrusted record."}])
    checked = store.validate_impact(data)
    assert checked["analyzed_change_uris"] == []
    assert checked["change_analyses"] == []
    assert checked["needs_more_evidence"] is True


def test_selected_file_identity_does_not_allow_other_file_ids_or_fill_missing_coverage():
    source_uri = "file:///workspace/export/source.ttl#selected"
    store = EvidenceStore()
    store.set_selected_change_uris([source_uri])
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    data = impact(analyzed_change_uris=[source_uri + "-other"], change_analyses=[{"change_uri": source_uri + "-other", "impact_summary": "Different record."}])
    checked = store.validate_impact(data)
    assert checked["analyzed_change_uris"] == []
    assert checked["change_analyses"] == []
    checked = store.validate_impact(impact())
    assert checked["analyzed_change_uris"] == []
    assert checked["change_analyses"] == []


@pytest.mark.parametrize("values", [None, "file:///tmp/source.ttl", [None], ["file:relative/path"], ["file:///tmp/a\nb"], ["file://user:password@host/path"], ["file:///tmp/a>bad"]])
def test_selected_change_identity_registration_rejects_invalid_source_values(values):
    with pytest.raises(EvidenceError):
        EvidenceStore().set_selected_change_uris(values)


def test_selected_change_identity_registration_cannot_change_after_evidence_arrives():
    store = EvidenceStore()
    store.set_selected_change_uris([])
    store.add("SELECT * WHERE { ?s ?p ?o }", result(row()))
    with pytest.raises(EvidenceError, match="before recording evidence"):
        store.set_selected_change_uris(["file:///workspace/other.ttl"])


@pytest.mark.parametrize("raw", [None, [], {}, {"boolean": "false"}, {"results": {"bindings": [None]}}, {"results": {"bindings": [{"asset": {"value": "urn:x"}}]}}, {"results": {"bindings": [{"asset": {"type": [], "value": "urn:x"}}]}}])
def test_invalid_graph_json_cannot_be_registered_as_evidence(raw):
    with pytest.raises(EvidenceError):
        EvidenceStore().add("ASK {}", raw)


@pytest.mark.parametrize("value", [None, 4, "", " label ", "urn:x> } UNION { ?s ?p ?o", "https://example.test/a\nb", "https://u:p@example.test/path"])
def test_unsafe_resource_values_rejected(value):
    assert not is_resource_uri(value)
