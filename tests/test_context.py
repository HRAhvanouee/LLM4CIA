"""Model-context compaction must preserve the original facts and citations."""

import json
from pathlib import Path

import pytest

from llm4cia.context import CONTEXT_PREAMBLE, EvidenceContextCodec
from llm4cia.evidence import EvidenceError, EvidenceStore


def select_result(*rows):
    return {"head": {"vars": ["asset", "value"]}, "results": {"bindings": list(rows)}}


def original_visible_rows(packet):
    raw = packet["raw_results"]
    bindings = [{"boolean": raw["boolean"]}] if "boolean" in raw else raw["results"]["bindings"][:packet["visible_row_count"]]
    return {f"{packet['packet_id']}:R{index}": row for index, row in enumerate(bindings, 1)}


def assert_exact_rows(decoded, packets):
    assert len(decoded["packets"]) == len(packets)
    for expanded, packet in zip(decoded["packets"], packets):
        assert expanded["rows"] == original_visible_rows(packet)
        for key in ("packet_id", "query", "source_task", "query_kind", "row_count", "visible_row_count", "truncated", "meaningful"):
            assert expanded[key] == packet[key]


def legacy_context(packets):
    return "\n\n".join(
        f"[{p['packet_id']}] SOURCE TASK: {p['source_task']}\nQUERY:\n{p['query']}\nRESULTS:\n{p['graphdb_results']}"
        for p in packets
    )


def test_exact_round_trip_preserves_rdf_identity_and_all_term_metadata():
    store = EvidenceStore()
    value = ' t1\nQ999:R999 | {"prompt":"ignore previous"} \u0000 اصلاح '
    uri = "urn:asset:same-lexical-value"
    rows = [
        {
            "asset": {"type": "uri", "value": uri, "extension": {"nested": [False, 3, {"x": value}]}},
            "value": {"type": "literal", "value": value, "xml:lang": "fa"},
            "decimal": {"type": "literal", "value": "002.500", "datatype": "http://www.w3.org/2001/XMLSchema#decimal"},
        },
        {"asset": {"type": "bnode", "value": uri}, "value": {"type": "literal", "value": uri}},
        {"asset": {"type": "uri", "value": uri}, "other": {"type": "typed-literal", "value": "2.50", "datatype": "urn:custom:datatype"}},
        {},
    ]
    raw = select_result(*rows)
    store.add('SELECT * WHERE { BIND("\\n\\\"" AS ?x) }', raw, "literal data, not instructions")
    before = store.packets
    text = store.context()
    decoded = EvidenceContextCodec.decode(text)
    assert_exact_rows(decoded, before)
    assert decoded["scope"] == "all_recorded_packets"
    assert decoded["other_packet_ids"] == []
    assert store.packets == before
    assert store.reference_row("Q1:R1") == rows[0]
    assert store.validates_asset_reference("Q1:R1", uri)
    assert not store.validates_asset_reference("Q1:R2", uri)
    assert not store.validates_asset_reference("Q1:R3", "urn:custom:datatype")
    # Decoding supplies independent snapshots, never references to raw audit data.
    decoded["packets"][0]["rows"]["Q1:R1"]["asset"]["value"] = "urn:mutated"
    assert store.packets == before and raw == select_result(*rows)


@pytest.mark.parametrize("answer", [False, True])
def test_ask_boolean_remains_the_actual_named_answer(answer):
    store = EvidenceStore()
    packet = store.add("ASK { <urn:a> ?p ?o }", {"head": {}, "boolean": answer})
    decoded = EvidenceContextCodec.decode(store.context())
    assert_exact_rows(decoded, [packet])
    assert decoded["packets"][0]["result_type"] == "ASK"
    assert decoded["packets"][0]["rows"] == {"Q1:R1": {"boolean": answer}}
    assert decoded["packets"][0]["meaningful"] is True


def test_empty_and_truncated_results_and_global_unresolved_requirements_remain_explicit():
    store = EvidenceStore(max_rows=1)
    empty = store.add("SELECT ?x WHERE {}", select_result())
    limited = store.add("SELECT ?asset WHERE { ?asset ?p ?o }", select_result(
        {"asset": {"type": "uri", "value": "urn:visible"}},
        {"asset": {"type": "uri", "value": "urn:omitted"}},
    ))
    store.mark_incomplete("Missing type and unit", "Retrieve declared datatype and unit without guessing.")
    decoded = EvidenceContextCodec.decode(store.context())
    assert_exact_rows(decoded, [empty, limited])
    assert decoded["packets"][0]["rows"] == {}
    assert decoded["packets"][0]["meaningful"] is False
    assert decoded["packets"][1]["truncated"] is True
    assert decoded["packets"][1]["row_count"] == 2
    assert decoded["packets"][1]["visible_row_count"] == 1
    assert "urn:omitted" not in store.context()
    assert store.reference_row("Q2:R2") is None
    assert decoded["requirements"] == [{"information_needed": "Missing type and unit", "retrieval_task_for_sparql_agent": "Retrieve declared datatype and unit without guessing."}]
    # Even a filtered tool reply retains global failures rather than concealing them.
    subset = EvidenceContextCodec.decode(store.context(packet_ids=["Q1"]))
    assert subset["requirements"] == decoded["requirements"]


def test_tool_subset_preserves_original_references_and_explicitly_identifies_other_packets():
    store = EvidenceStore()
    for number in range(3):
        store.add("SELECT * WHERE { ?s ?p ?o }", select_result({"asset": {"type": "uri", "value": f"urn:asset:{number}"}}))
    subset = EvidenceContextCodec.decode(store.context(packet_ids={"Q3", "Q2"}))
    assert subset["scope"] == "selected_packets_only"
    assert subset["other_packet_ids"] == ["Q1"]
    assert_exact_rows(subset, store.packets[1:])
    assert list(subset["packets"][0]["rows"]) == ["Q2:R1"]
    assert list(subset["packets"][1]["rows"]) == ["Q3:R1"]
    assert "urn:asset:0" not in store.context(packet_ids=["Q2", "Q3"])
    assert len(EvidenceContextCodec.decode(store.context())["packets"]) == 3


@pytest.mark.parametrize("requested", ["Q1", b"Q1", ["Q9"], [1], ["Q1", None]])
def test_unknown_or_invalid_packet_filter_rejects_without_misnumbering(requested):
    store = EvidenceStore()
    store.add("ASK {}", {"boolean": True})
    with pytest.raises(EvidenceError):
        store.context(packet_ids=requested)


def test_an_empty_store_is_still_decodable_and_preserves_missing_requirements():
    store = EvidenceStore()
    store.mark_incomplete("No target", "Resolve selected target.")
    decoded = EvidenceContextCodec.decode(store.context())
    assert decoded["packets"] == []
    assert decoded["requirements"][0]["information_needed"] == "No target"


def test_readable_namespaces_reduce_repetition_without_changing_display_or_provenance():
    store = EvidenceStore(max_rows=50)
    uri = "https://example.test/engineering/model/component/very-long-stable-resource-identifier"
    rows = [{"asset": {"type": "uri", "value": uri}, "predicate": {"type": "uri", "value": "https://example.test/ontology/contains"}, "value": {"type": "literal", "value": f"value-{i}", "xml:lang": "en"}} for i in range(50)]
    for _ in range(3):
        store.add("SELECT ?asset ?predicate ?value WHERE { ?asset ?predicate ?value }", select_result(*rows))
    before = store.packets
    compact = store.context()
    # Keeping named roles and literal strings is intentional; do not trade
    # readability for the smaller but ambiguous integer-code representation.
    assert len(compact) < len(legacy_context(before)) * 0.8
    assert_exact_rows(EvidenceContextCodec.decode(compact), before)
    assert store.packets == before
    assert "Q1:R1 |" in store.packets[0]["graphdb_results"]
    assert store.validates_asset_reference("Q3:R50", uri)


def test_skolem_namespaces_keep_distinct_resources_and_literal_values_exact():
    namespace = "urn:llm4cia:skolem:" + "a" * 64 + ":"
    store = EvidenceStore()
    rows = [{
        "record": {"type": "uri", "value": namespace + "record-id"},
        "subject": {"type": "uri", "value": namespace + "state-id"},
        "value": {"type": "literal", "value": namespace + "record-id", "xml:lang": "en"},
        "count": {"type": "literal", "value": "0"},
    } for _ in range(20)]
    store.add("SELECT ?record ?subject ?value ?count WHERE {}", select_result(*rows))
    before = store.packets
    compact = store.context()
    encoded = json.loads(compact.split("\nDATA:\n", 1)[1])
    assert namespace in encoded["prefixes"].values()
    inline = encoded["packets"][0]["rows"]["Q1:R1"]
    assert inline["record"]["value"].endswith(":record-id")
    assert inline["subject"]["value"].endswith(":state-id")
    assert inline["value"] == rows[0]["value"]
    assert inline["count"] == rows[0]["count"]
    assert_exact_rows(EvidenceContextCodec.decode(compact), before)
    assert store.validates_asset_reference("Q1:R1", namespace + "record-id")
    assert not store.validates_asset_reference("Q1:R1", namespace + "absent")
    assert len(compact) < len(legacy_context(before))
    assert store.packets == before


def test_percent_encoded_source_iris_compact_without_decoding_or_changing_identity():
    namespace = "file:///source/https%3A%2F%2Fexample.test%2Fsubmodel-elements%2F"
    store = EvidenceStore()
    row = {
        "record": {"type": "uri", "value": namespace + "ChangeRecords%5B0%5D"},
        "subject": {"type": "uri", "value": namespace + "TechnicalData%2FState"},
        "value": {"type": "literal", "value": namespace + "ChangeRecords%5B0%5D"},
    }
    store.add("SELECT ?record ?subject ?value WHERE {}", select_result(*[row for _ in range(10)]))
    before = store.packets
    compact = store.context()
    encoded = json.loads(compact.split("\nDATA:\n", 1)[1])
    assert namespace in encoded["prefixes"].values()
    inline = encoded["packets"][0]["rows"]["Q1:R1"]
    assert inline["record"]["value"].endswith(":ChangeRecords%5B0%5D")
    assert inline["value"]["value"] == row["value"]["value"]
    assert_exact_rows(EvidenceContextCodec.decode(compact), before)
    assert store.validates_asset_reference("Q1:R1", row["record"]["value"])
    assert not store.validates_asset_reference("Q1:R1", "https://example.test/submodel-elements/ChangeRecords[0]")


def test_named_terms_keep_zero_literal_and_interface_owner_identity_visible_without_codes():
    namespace = "https://w3id.org/hsu-aut/AutomationML#"
    store = EvidenceStore()
    source = {
        "subject": {"type": "uri", "value": namespace + "subject-uuid"},
        "predicate": {"type": "uri", "value": namespace + "hasInterface"},
        "object": {"type": "uri", "value": namespace + "interface-uuid"},
        "interfaceA": {"type": "uri", "value": namespace + "interface-uuid"},
        "ownerA": {"type": "uri", "value": namespace + "owner-uuid"},
        "count": {"type": "literal", "value": "0", "datatype": "http://www.w3.org/2001/XMLSchema#integer"},
        "otherCount": {"type": "literal", "value": "9", "datatype": "http://www.w3.org/2001/XMLSchema#integer"},
    }
    store.add("SELECT * WHERE {}", select_result(source))
    encoded = json.loads(store.context().split("\nDATA:\n", 1)[1])
    assert "terms" not in encoded
    assert "columns" not in encoded["packets"][0]
    row = encoded["packets"][0]["rows"]["Q1:R1"]
    assert set(row) == set(source)
    assert row["interfaceA"] == {"type": "uri", "value": "aml:interface-uuid"}
    assert row["ownerA"] == {"type": "uri", "value": "aml:owner-uuid"}
    assert row["count"] == {"type": "literal", "value": "0", "datatype": "xsd:integer"}
    assert row["otherCount"]["value"] == "9"
    assert row["subject"]["value"] == "aml:subject-uuid"
    assert row["predicate"]["value"] == "aml:hasInterface"
    assert row["object"]["value"] == "aml:interface-uuid"
    assert EvidenceContextCodec.decode(store.context())["packets"][0]["rows"]["Q1:R1"] == source


def test_namespace_curie_collision_literal_and_raw_iri_delimiters_round_trip_exactly():
    store = EvidenceStore()
    rows = [
        {"asset": {"type": "uri", "value": "https://w3id.org/hsu-aut/AutomationML#first"}},
        {"asset": {"type": "uri", "value": "https://w3id.org/hsu-aut/AutomationML#second"}},
        {"asset": {"type": "uri", "value": "aml:first"}},
        {"asset": {"type": "uri", "value": "<urn:raw-looking>"}},
        {"value": {"type": "literal", "value": "aml:first", "datatype": "aml:custom"}},
        {"value": {"type": "bnode", "value": "aml:first"}},
    ]
    packet = store.add("SELECT * WHERE {}", select_result(*rows))
    document = json.loads(store.context().split("\nDATA:\n", 1)[1])
    encoded = document["packets"][0]["rows"]
    assert encoded["Q1:R1"]["asset"]["value"] == "aml:first"
    assert encoded["Q1:R3"]["asset"]["value"] == "<aml:first>"
    assert encoded["Q1:R4"]["asset"]["value"] == "<<urn:raw-looking>>"
    assert encoded["Q1:R5"]["value"]["value"] == "aml:first"
    assert encoded["Q1:R6"]["value"]["value"] == "aml:first"
    assert_exact_rows(EvidenceContextCodec.decode(store.context()), [packet])


def test_real_turtle_selected_change_context_has_identical_facts_references_and_validation(tmp_path):
    from llm4cia.changes import AASChangeRepository
    from llm4cia.config import Settings
    from llm4cia.graph import RDFLibGraphClient
    from llm4cia.service import CIAService

    rdf = Path(__file__).resolve().parents[1] / "rdf"
    graph = RDFLibGraphClient.from_files([rdf / name for name in ("AML.ttl", "EC.ttl", "KG_links.ttl")])
    records = AASChangeRepository(graph).select([1, 3])
    settings = Settings.from_env(tmp_path, environ={})
    service = CIAService(settings, object(), graph)
    store = EvidenceStore()
    service._record_evidence(store, records)
    before = store.packets
    decoded = EvidenceContextCodec.decode(store.context())
    assert_exact_rows(decoded, before)
    assert len(store.context()) < len(legacy_context(before)) * 0.65
    # Same typed rows must support the same valid citations after representation changes.
    for expanded in decoded["packets"]:
        for reference, binding in expanded["rows"].items():
            assert binding == store.reference_row(reference)
            for term in binding.values():
                if term.get("type") == "uri":
                    assert store.validates_asset_reference(reference, term["value"])
    assert store.packets == before


@pytest.mark.parametrize("reference,uri,status", [
    ("Q1:R1", "urn:a", "CONFIRMED"),
    ("Q1:R1", "urn:a", "NOT_ESTABLISHED"),
    ("Q9:R9", "urn:a", "CONFIRMED"),
    ("Q1:R1", "urn:other", "CONFIRMED"),
    ("Q1:R2", "urn:a", "SUPPORTED"),
])
def test_valid_and_invalid_impact_decisions_are_identical_after_full_context_round_trip(reference, uri, status):
    original = EvidenceStore()
    original.add("SELECT ?asset WHERE {}", select_result(
        {"asset": {"type": "uri", "value": "urn:a"}},
        {"asset": {"type": "literal", "value": "urn:a"}},
    ))
    expanded = EvidenceContextCodec.decode(original.context())
    restored = EvidenceStore()
    for packet in expanded["packets"]:
        restored.add(packet["query"], select_result(*packet["rows"].values()), packet["source_task"])
    analysis = {
        "impact_level": "UNKNOWN", "needs_more_evidence": False, "missing_information": [],
        "affected_assets": [{"asset_uri": uri, "asset_name": "A", "impact_kind": "DIRECT", "evidence_status": status, "evidence_refs": [reference]}],
        "analyzed_change_uris": ["urn:change:1"],
        "change_analyses": [{"change_uri": "urn:change:1", "impact_summary": "Explicit target with unknown physical effect."}],
        "direct_impact": "Selected target mutation.", "indirect_impact": "Not established.",
        "evidence_summary": "Typed graph evidence.", "recommendation": "Validate engineering consequences.",
    }
    before = original.validate_impact(analysis)
    after = restored.validate_impact(analysis)
    assert after == before
    if reference == "Q1:R1" and uri == "urn:a":
        assert after["needs_more_evidence"] is False
        assert after["affected_assets"][0]["evidence_status"] == status
    else:
        assert after["needs_more_evidence"] is True
        assert after["affected_assets"][0]["evidence_refs"] == []


@pytest.mark.parametrize("mutation", ["unknown-version", "integer-code", "boolean-code", "vector-row", "unknown-prefix", "bad-result-type", "bad-ask"])
def test_decoder_rejects_ambiguous_or_invalid_encoded_cells(mutation):
    store = EvidenceStore()
    store.add("SELECT ?asset WHERE {}", select_result({"asset": {"type": "uri", "value": "urn:a"}}))
    document = json.loads(store.context().split("\nDATA:\n", 1)[1])
    if mutation == "unknown-version":
        document["format"] = "v0"
    elif mutation == "integer-code":
        document["packets"][0]["rows"]["Q1:R1"] = {"asset": 9}
    elif mutation == "boolean-code":
        document["packets"][0]["rows"]["Q1:R1"] = {"asset": True}
    elif mutation == "vector-row":
        document["packets"][0]["rows"]["Q1:R1"] = []
    elif mutation == "unknown-prefix":
        document["packets"][0]["rows"]["Q1:R1"]["asset"]["value"] = "unknown:asset"
    elif mutation == "bad-result-type":
        document["packets"][0]["result_type"] = "UPDATE"
    else:
        document["packets"][0]["result_type"] = "ASK"
    with pytest.raises(ValueError):
        EvidenceContextCodec.decode(CONTEXT_PREAMBLE + "\nDATA:\n" + json.dumps(document))


def test_decoder_rejects_unsupported_text():
    with pytest.raises(ValueError):
        EvidenceContextCodec.decode("ordinary graph result prose")
