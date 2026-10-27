from llm4cia.presentation import ImpactPresenter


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
