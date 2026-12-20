"""Character classification by Unicode bidirectional class.

Every direction decision in this tool starts here. Classification uses
``unicodedata.bidirectional`` rather than hand-maintained codepoint ranges
(requirement FR-12), which is where naive implementations go wrong.

The critical subtlety
---------------------
The invisible directional marks carry *strong* bidi classes:

===========  =====  =========================
Codepoint    Class  Name
===========  =====  =========================
U+200E       ``L``  LEFT-TO-RIGHT MARK
U+200F       ``R``  RIGHT-TO-LEFT MARK
U+061C       ``AL`` ARABIC LETTER MARK
===========  =====  =========================

So a document whose only "right-to-left character" is an invisible RLM would
be classified as containing Arabic or Hebrew text by a check that merely asks
for class ``R`` or ``AL``. :func:`is_strong_rtl` and :func:`is_strong_ltr`
therefore exclude the marks and the embedding/isolate controls. This is test
plan cases UC-09 and UC-10, and limitation L6 in docs/MVP_REQUIREMENTS.md.

All class values here were verified against the Unicode 16.0.0 data shipped
with Python 3.14 in this project's environment.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

__all__ = [
    "DIRECTIONAL_MARKS",
    "ISOLATE_CONTROLS",
    "EMBEDDING_CONTROLS",
    "BIDI_CONTROLS",
    "STRONG_RTL_CLASSES",
    "STRONG_LTR_CLASSES",
    "bidi_class",
    "is_directional_control",
    "is_strong_rtl",
    "is_strong_ltr",
    "StrongCounts",
    "count_strong",
    "has_strong_rtl",
]

# Zero-width marks that nudge neighbouring neutrals. Visible to the Unicode
# algorithm, invisible to a reader -- and strongly classed, hence excluded.
DIRECTIONAL_MARKS = frozenset(
    {
        "\u200e",  # LEFT-TO-RIGHT MARK        (class L)
        "\u200f",  # RIGHT-TO-LEFT MARK        (class R)
        "\u061c",  # ARABIC LETTER MARK        (class AL)
    }
)

# The modern isolate controls (BD-UNI-003).
ISOLATE_CONTROLS = frozenset(
    {
        "\u2066",  # LEFT-TO-RIGHT ISOLATE
        "\u2067",  # RIGHT-TO-LEFT ISOLATE
        "\u2068",  # FIRST STRONG ISOLATE
        "\u2069",  # POP DIRECTIONAL ISOLATE
    }
)

# The legacy embedding and override controls (BD-UNI-001, BD-UNI-002).
EMBEDDING_CONTROLS = frozenset(
    {
        "\u202a",  # LEFT-TO-RIGHT EMBEDDING
        "\u202b",  # RIGHT-TO-LEFT EMBEDDING
        "\u202c",  # POP DIRECTIONAL FORMATTING
        "\u202d",  # LEFT-TO-RIGHT OVERRIDE
        "\u202e",  # RIGHT-TO-LEFT OVERRIDE
    }
)

BIDI_CONTROLS = DIRECTIONAL_MARKS | ISOLATE_CONTROLS | EMBEDDING_CONTROLS

# Strong classes, per the Unicode Bidirectional Algorithm (UAX #9).
STRONG_RTL_CLASSES = frozenset({"R", "AL"})
STRONG_LTR_CLASSES = frozenset({"L"})


def bidi_class(char: str) -> str:
    """Return the Unicode bidirectional class of a single character.

    Returns ``""`` for characters with no assigned class, which is what
    ``unicodedata`` does and what callers should treat as "not strong".
    """
    return unicodedata.bidirectional(char)


def is_directional_control(char: str) -> bool:
    """True for an invisible mark, isolate, embedding or override."""
    return char in BIDI_CONTROLS


def is_strong_rtl(char: str) -> bool:
    """True for a visible right-to-left letter, such as Arabic or Hebrew.

    Excludes U+200F and U+061C even though their bidi classes are ``R`` and
    ``AL`` (UC-09, UC-10).
    """
    if char in BIDI_CONTROLS:
        return False
    return bidi_class(char) in STRONG_RTL_CLASSES


def is_strong_ltr(char: str) -> bool:
    """True for a visible left-to-right letter.

    Excludes U+200E, whose bidi class is ``L``.
    """
    if char in BIDI_CONTROLS:
        return False
    return bidi_class(char) in STRONG_LTR_CLASSES


@dataclass(frozen=True)
class StrongCounts:
    """How many visible strong characters of each direction a text holds."""

    rtl: int = 0
    ltr: int = 0

    @property
    def total(self) -> int:
        return self.rtl + self.ltr

    @property
    def is_mixed(self) -> bool:
        """True when both directions are present.

        The precondition BD-MIX-001 looks for.
        """
        return self.rtl > 0 and self.ltr > 0

    @property
    def rtl_share(self) -> float:
        """Proportion of strong characters that are right-to-left, 0.0--1.0."""
        return self.rtl / self.total if self.total else 0.0


def count_strong(text: str) -> StrongCounts:
    """Count visible strong characters by direction.

    Weak classes -- European digits (``EN``), Arabic-Indic digits (``AN``) --
    and neutrals are not counted in either direction. Digits inside Arabic
    text are normal and are not a direction conflict (test plan TR-05, TR-06).
    """
    rtl = ltr = 0
    for char in text:
        if char in BIDI_CONTROLS:
            continue
        cls = bidi_class(char)
        if cls in STRONG_RTL_CLASSES:
            rtl += 1
        elif cls in STRONG_LTR_CLASSES:
            ltr += 1
    return StrongCounts(rtl=rtl, ltr=ltr)


def has_strong_rtl(text: str, minimum: int = 1) -> bool:
    """True when ``text`` holds at least ``minimum`` visible RTL letters."""
    return count_strong(text).rtl >= minimum
