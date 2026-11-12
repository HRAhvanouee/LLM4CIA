import pytest

from llm4cia.selection import ChangeSelectionError, ChangeSelector


@pytest.mark.parametrize(("text", "expected"), [
    ("Analyze changes 1 and 3", (1, 3)),
    ("Analyze the first and third changes", (1, 3)),
    ("Analyze change record number 27", (27,)),
    ("changes 2, 4 and 7", (2, 4, 7)),
    ("changes 2 through 5", (2, 3, 4, 5)),
    ("changes 2-5", (2, 3, 4, 5)),
    ("change 2 and change 6", (2, 6)),
    ("change 1, 1, 3", (1, 3)),
    ("changes 1st and 12th", (1, 12)),
    ("اصلاح اول و سوم رو آنالیز کن", (1, 3)),
    ("تغییرهای ۱ و ۳ را تحلیل کن", (1, 3)),
    ("تغییرات ٢، ٤ و ٧", (2, 4, 7)),
    ("تغییر ۲ تا ۵", (2, 3, 4, 5)),
    ("Analyze change 8 and assess a pressure increase from 10 to 20", (8,)),
    ("Analyze change 8 and assess a pressure increase from 1.5 to 2.5 kPa", (8,)),
    ("Analyze change 8: pressure is 1.5 kPa", (8,)),
    ("Increase pressure from 1 to 3 kPa", None),
    ("Increase pressure from 1.5 to 2.5 kPa", None),
    ("Show all changes", None),
    ("Show all tanks", None),
    ("There are exchanges 1 and 3", None),
])
def test_selection_is_generic_and_keeps_engineering_values_out_of_scope(text, expected):
    assert ChangeSelector.parse(text) == expected


@pytest.mark.parametrize("text", [
    "changes 0 and 2", "change -2", "changes 5 to 2", "changes 1 to 2000",
    "changes 1 and", "changes 1 to", "all changes except 2", "تغییرات بجز ۲",
    "Analyze change 1.5", "changes 1 and 2.5", "changes 1 to 2.5",
    "Analyze 1.5 changes", "change .5", "تغییر ۱٫۵ را بررسی کن",
])
def test_ambiguous_or_invalid_selection_requires_explicit_input(text):
    with pytest.raises(ChangeSelectionError):
        ChangeSelector.parse(text)


@pytest.mark.parametrize("explicit", [[], [True], [0], [-2], [1.0], ["1"], [2, 2], "1,3"])
def test_invalid_api_selection_rejected(explicit):
    with pytest.raises(ChangeSelectionError):
        ChangeSelector.parse("changes 1 and 3", explicit)


def test_explicit_selection_overrides_natural_language_without_model_guessing():
    assert ChangeSelector.parse("changes 1 and 3", [5, 2]) == (5, 2)
