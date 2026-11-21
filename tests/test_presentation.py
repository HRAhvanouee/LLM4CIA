from llm4cia.presentation import ImpactPresenter, without_row_references


def test_presentation_keeps_uncertainty_and_evidence_visible():
    output = ImpactPresenter().render({
        "impact_level": "UNKNOWN", "needs_more_evidence": True,
        "missing_information": [{"information_needed": "connection", "why_needed": "indirect path"}],
        "change_analyses": [{"change_uri": "urn:change", "impact_summary": "Needs review"}],
        "affected_assets": [{"asset_uri": "urn:asset", "asset_name": "Pump", "impact_kind": "DIRECT",
                             "evidence_status": "NOT_ESTABLISHED", "evidence_refs": []}],
    }, 2, ["Iteration limit"])
    for text in ("UNKNOWN", "Pump", "NOT_ESTABLISHED", "connection", "Iteration limit", "urn:change"):
        assert text in output


def test_empty_successful_presentation():
    assert "None reported" in ImpactPresenter().render({}, 1, [])


def test_compact_view_preserves_source_values_that_resemble_row_references():
    original = {
        "direct_impact": 'Set the tag to "Q1:R1" and use `Q1:R2` as a label (Q2:R3, Q2:R4).',
        "affected_assets": [{"asset_name": "Q1:R2", "asset_uri": "urn:Q1:R2", "evidence_refs": ["Q2:R3"]}],
    }
    compact = without_row_references(original)
    assert compact["direct_impact"] == 'Set the tag to "Q1:R1" and use `Q1:R2` as a label.'
    assert compact["affected_assets"] == [{"asset_name": "Q1:R2", "asset_uri": "urn:Q1:R2"}]
    assert original["affected_assets"][0]["evidence_refs"] == ["Q2:R3"]
