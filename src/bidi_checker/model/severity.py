"""Severity, category and confidence vocabularies.

The values are the strings that appear in the JSON report, so they are fixed
by docs/ARCHITECTURE.md section 6.1 and must not be renamed casually.
"""

from __future__ import annotations

from enum import Enum

__all__ = ["Severity", "Category", "FalsePositiveRisk"]


class Severity(str, Enum):
    """How certain the tool is that a human must act.

    See docs/DETECTION_RULES.md section 1. Only ``ERROR`` fails a CI gate by
    default, and a rule may use it only when its logic can tell a defect from
    a deliberate choice (NFR-01).
    """

    ERROR = "error"
    WARNING = "warning"
    SUGGESTION = "suggestion"
    VISUAL_REVIEW = "visual-review"

    @property
    def rank(self) -> int:
        """Ordering for thresholds and sorting. Higher is more severe."""
        return _RANKS[self]

    @property
    def label(self) -> str:
        """Human-readable form for the text reporter."""
        if self is Severity.VISUAL_REVIEW:
            return "visual review"
        return self.value

    @property
    def summary_key(self) -> str:
        """Key used in the report's summary object."""
        return "visualReview" if self is Severity.VISUAL_REVIEW else self.value

    @classmethod
    def from_string(cls, value: str) -> "Severity":
        """Parse a severity, accepting the label form too."""
        normalised = value.strip().lower().replace(" ", "-").replace("_", "-")
        for member in cls:
            if member.value == normalised:
                return member
        raise ValueError(
            f"unknown severity {value!r}; expected one of "
            + ", ".join(m.value for m in cls)
        )


_RANKS = {
    Severity.VISUAL_REVIEW: 0,
    Severity.SUGGESTION: 1,
    Severity.WARNING: 2,
    Severity.ERROR: 3,
}


class Category(str, Enum):
    """The five rule categories of docs/DETECTION_RULES.md."""

    DIRECTION_DECLARATION = "direction-declaration"
    DIRECTION_INHERITANCE = "direction-inheritance"
    MIXED_CONTENT = "mixed-content"
    PHYSICAL_CSS = "physical-css"
    UNICODE_CONTROLS = "unicode-controls"


class FalsePositiveRisk(str, Enum):
    """How likely this rule is to fire on correct code (FR-15)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
