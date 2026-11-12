"""Selection uses arbitrary catalog URIs and preserves repository ordering."""

import json

import pytest

from llm4cia.scope import ChangeScopeResolver


class Planner:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def resolve_scope(self, user_request, catalog_context):
        self.calls.append((user_request, json.loads(catalog_context)))
        return self.response


@pytest.fixture
def records():
    return [{
        "uri": f"urn:change:arbitrary-{number * 17}",
        "list_uri": "urn:list:first" if number < 4 else "urn:list:second",
        "number": number,
        "type": "DELETE" if number == 4 else "PATCH",
        "target_uris": [f"urn:asset:plant-{number}"],
        "facts": [{"subject": f"urn:asset:plant-{number}", "predicate": "https://w3id.org/hsu-aut/AutomationML#hasName", "object": {"type": "literal", "value": f"Pump {number}"}}],
        "state_differences": [{"path": ["Speed"], "kind": "modified", "current_values": [{"type": "literal", "value": "10"}], "changed_values": [{"type": "literal", "value": str(number + 20)}]}],
    } for number in range(1, 7)]


def test_explicit_numbers_preserve_preselected_records_without_planner(records):
    chosen = [records[0], records[4]]
    planner = Planner(None)
    assert ChangeScopeResolver().resolve("Analyze changes 1 and 5", chosen, (1, 5), planner) is chosen
    assert planner.calls == []


def test_no_candidates_needs_no_model():
    planner = Planner(None)
    assert ChangeScopeResolver().resolve("Show pump properties", [], None, planner) == []
    assert planner.calls == []


@pytest.mark.parametrize("prompt", [
    "Analyze all changes",
    "Review ALL the change records.",
    "Assess all engineering changes and their dependencies",
    "Please analyze the impact of all changes.",
    "All changes",
    "همه تغییرات را بررسی کن",
    "تاثیر تمام اصلاحات را تحلیل کن",
    "لطفا همه تغییرات را بررسی کنید.",
    "کلیه رکوردهای تغییر",
])
def test_explicit_all_selects_entire_catalog_without_planner(records, prompt):
    planner = Planner(None)
    assert ChangeScopeResolver().resolve(prompt, records, None, planner) is records
    assert planner.calls == []


@pytest.mark.parametrize("prompt", [
    "Review overall changes", "Analyze all changes except the pump replacement",
    "Not all changes affect this tank", "Analyze all changes affecting Pump 2",
    "Analyze all changes concerning Pump A",
    "Analyze all changes, but only PATCH operations",
    "Analyze all changes from the second list",
    "For Pump A, analyze all changes",
    "Analyze all changes and their dependencies, only in subsystem A",
    "همه تغییرات مربوط به پمپ دوم را بررسی کن",
    "همه تغییرات را بررسی کن، فقط موارد مربوط به پمپ",
    "برای پمپ همه تغییرات را تحلیل کن",
    "تمام اصلاحات از لیست دوم را بررسی کن",
])
def test_all_phrase_requires_bounded_nouns_and_no_exclusions(records, prompt):
    planner = Planner({"mode": "CIA", "change_uris": [records[1]["uri"]]})
    assert ChangeScopeResolver().resolve(prompt, records, None, planner) == [records[1]]
    assert len(planner.calls) == 1


def test_unnumbered_named_selection_uses_catalog_and_preserves_source_order(records):
    planner = Planner({"mode": "CIA", "change_uris": [records[4]["uri"], records[1]["uri"]]})
    result = ChangeScopeResolver().resolve("Analyze the pump speed changes for Pumps 2 and 5", records, None, planner)
    assert result == [records[1], records[4]]
    prompt, catalog = planner.calls[0]
    assert prompt == "Analyze the pump speed changes for Pumps 2 and 5"
    assert len(catalog) == 6
    assert catalog[1]["target_labels"] == {"urn:asset:plant-2": ["Pump 2"]}
    assert catalog[1]["state_differences"][0]["path"] == ["Speed"]
    assert "facts" not in catalog[1]


def test_informational_mode_does_not_force_catalog_into_cia(records):
    planner = Planner({"mode": "INFORMATIONAL", "change_uris": []})
    assert ChangeScopeResolver().resolve("Show the properties of Pump 2", records, None, planner) == []


@pytest.mark.parametrize("response", [
    None,
    [],
    "CIA",
    {},
    {"mode": "NEEDS_SELECTION", "change_uris": []},
    {"mode": "CIA", "change_uris": []},
    {"mode": "INFORMATIONAL", "change_uris": ["urn:change:arbitrary-17"]},
    {"mode": "UNKNOWN", "change_uris": []},
    {"mode": "CIA", "change_uris": "urn:change:arbitrary-17"},
    {"mode": "CIA", "change_uris": [None]},
    {"mode": "CIA", "change_uris": ["urn:change:missing"]},
    {"mode": "CIA", "change_uris": ["urn:change:arbitrary-17", "urn:change:missing"]},
    {"mode": "CIA", "change_uris": ["urn:change:arbitrary-17", "urn:change:arbitrary-17"]},
])
def test_invalid_or_ambiguous_planner_results_require_explicit_selection(records, response):
    with pytest.raises(ValueError, match="Specify change numbers"):
        ChangeScopeResolver().resolve("Analyze the replacement", records, None, Planner(response))


def test_multiple_lists_are_distinguished_by_record_uri(records):
    records[4]["number"] = records[1]["number"]
    planner = Planner({"mode": "CIA", "change_uris": [records[4]["uri"]]})
    assert ChangeScopeResolver().resolve("Analyze Pump 5's change", records, None, planner) == [records[4]]


def test_same_uri_membership_in_multiple_lists_is_ambiguous(records):
    records[4]["uri"] = records[1]["uri"]
    planner = Planner({"mode": "CIA", "change_uris": [records[1]["uri"]]})
    with pytest.raises(ValueError, match="change list URI"):
        ChangeScopeResolver().resolve("Analyze the pump speed change", records, None, planner)


def test_scope_resolution_does_not_mutate_records(records):
    before = json.dumps(records, sort_keys=True)
    ChangeScopeResolver().resolve("Inspect the second pump's modification", records, None, Planner({"mode": "CIA", "change_uris": [records[1]["uri"]]}))
    assert json.dumps(records, sort_keys=True) == before
