"""Character classification tests -- test plan section 3.1, cases UC-01..UC-12.

The expected bidi classes were verified against the Unicode 16.0.0 data in
this project's Python environment.
"""

from __future__ import annotations

import pytest

from bidi_checker.context.unicode_bidi import (
    BIDI_CONTROLS,
    bidi_class,
    count_strong,
    has_strong_rtl,
    is_directional_control,
    is_strong_ltr,
    is_strong_rtl,
)

ARABIC_ALEF = "\u0627"
HEBREW_ALEF = "\u05d0"
ARABIC_INDIC_ZERO = "\u0660"
LRM = "\u200e"
RLM = "\u200f"
ALM = "\u061c"
RLO = "\u202e"
RLI = "\u2067"

# case, character, bidi class, expect strong-RTL, expect strong-LTR
CLASSIFICATION = [
    ("UC-01", ARABIC_ALEF, "AL", True, False),
    ("UC-02", HEBREW_ALEF, "R", True, False),
    ("UC-03", "A", "L", False, True),
    ("UC-04", "5", "EN", False, False),
    ("UC-05", ARABIC_INDIC_ZERO, "AN", False, False),
    ("UC-06", ".", "CS", False, False),
    ("UC-07", "@", "ON", False, False),
    ("UC-08", " ", "WS", False, False),
    ("UC-09", RLM, "R", False, False),
    ("UC-10", ALM, "AL", False, False),
    ("UC-11", RLO, "RLO", False, False),
    ("UC-12", RLI, "RLI", False, False),
]


@pytest.mark.parametrize(
    "case,char,expected_class,expected_rtl,expected_ltr",
    CLASSIFICATION,
    ids=[row[0] for row in CLASSIFICATION],
)
def test_character_classification(
    case, char, expected_class, expected_rtl, expected_ltr
):
    assert bidi_class(char) == expected_class
    assert is_strong_rtl(char) is expected_rtl
    assert is_strong_ltr(char) is expected_ltr


# --------------------------------------------------- the invisible-mark trap


def test_rlm_has_a_strong_rtl_class_but_is_not_a_strong_rtl_character():
    """UC-09. The premise of the exclusion, stated as an assertion."""
    assert bidi_class(RLM) == "R"
    assert is_strong_rtl(RLM) is False


def test_alm_has_a_strong_rtl_class_but_is_not_a_strong_rtl_character():
    """UC-10."""
    assert bidi_class(ALM) == "AL"
    assert is_strong_rtl(ALM) is False


def test_lrm_has_a_strong_ltr_class_but_is_not_a_strong_ltr_character():
    """The mirror case: U+200E is class L and must be excluded too."""
    assert bidi_class(LRM) == "L"
    assert is_strong_ltr(LRM) is False


def test_text_containing_only_invisible_marks_is_not_rtl():
    """The regression this exclusion exists to prevent."""
    assert has_strong_rtl(f"Price: 100{RLM} USD") is False
    assert has_strong_rtl(f"Code: ABC{ALM}123") is False
    assert count_strong(f"plain{RLM}{ALM}text").rtl == 0


def test_every_bidi_control_is_recognised_as_a_control():
    assert len(BIDI_CONTROLS) == 12
    for char in BIDI_CONTROLS:
        assert is_directional_control(char) is True
        assert is_strong_rtl(char) is False
        assert is_strong_ltr(char) is False


# ----------------------------------------------------------- strong counting


def test_counts_pure_arabic():
    counts = count_strong("\u0645\u0631\u062d\u0628\u0627")
    assert (counts.rtl, counts.ltr) == (5, 0)
    assert counts.is_mixed is False
    assert counts.rtl_share == 1.0


def test_counts_pure_english():
    counts = count_strong("Hello")
    assert (counts.rtl, counts.ltr) == (0, 5)
    assert counts.is_mixed is False


def test_counts_mixed_arabic_and_english():
    counts = count_strong("\u0645\u0631\u062d\u0628\u0627 John")
    assert counts.rtl == 5
    assert counts.ltr == 4
    assert counts.is_mixed is True


def test_counts_mixed_hebrew_and_english():
    counts = count_strong("\u05e9\u05dc\u05d5\u05dd John")
    assert counts.rtl == 4
    assert counts.ltr == 4
    assert counts.is_mixed is True


def test_arabic_and_hebrew_together_are_both_counted_as_rtl():
    """Two RTL scripts in one string: classes AL and R both count."""
    arabic = "\u0645\u0631\u062d\u0628\u0627"
    hebrew = "\u05e9\u05dc\u05d5\u05dd"
    counts = count_strong(f"{arabic} {hebrew}")
    assert (counts.rtl, counts.ltr) == (9, 0)


def test_european_digits_in_arabic_are_not_an_ltr_run():
    """TR-05. Prices and dates must not look like a direction conflict."""
    price = "\u0627\u0644\u0633\u0639\u0631"  # "the price"
    counts = count_strong(f"{price} 100 \u0631\u064a\u0627\u0644")
    assert counts.ltr == 0
    assert counts.is_mixed is False


def test_arabic_indic_digits_in_arabic_are_not_an_ltr_run():
    """TR-06."""
    counts = count_strong("\u0627\u0644\u0633\u0639\u0631 \u0661\u0660\u0660")
    assert counts.ltr == 0
    assert counts.is_mixed is False


def test_punctuation_and_whitespace_are_counted_in_neither_direction():
    counts = count_strong("  .,:;!?()[]{}@/-  ")
    assert (counts.rtl, counts.ltr) == (0, 0)
    assert counts.total == 0
    assert counts.rtl_share == 0.0


def test_empty_text_has_no_strong_characters():
    counts = count_strong("")
    assert counts.total == 0
    assert counts.is_mixed is False
    assert has_strong_rtl("") is False


def test_has_strong_rtl_respects_a_minimum():
    text = "a \u0627 b"
    assert has_strong_rtl(text, minimum=1) is True
    assert has_strong_rtl(text, minimum=2) is False
