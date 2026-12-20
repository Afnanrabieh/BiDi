"""The canonical finding model.

Every reporter is a projection of this (goal G3 in docs/ARCHITECTURE.md), so
the field names here map one-to-one onto the JSON schema in section 6.1.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from typing import Any

from ..sourcemap import Span
from .severity import Category, FalsePositiveRisk, Severity

__all__ = ["Location", "RelatedLocation", "ElementRef", "Finding"]


@dataclass(frozen=True)
class Location:
    """Where in a file a finding sits. Lines and columns are 1-based."""

    file: str
    line: int
    column: int | None = None
    end_line: int | None = None
    end_column: int | None = None

    @classmethod
    def from_span(cls, file: str, span: Span) -> "Location":
        """Build a location from a SourceMap span."""
        return cls(
            file=file,
            line=span.line,
            column=span.column,
            end_line=span.end_line if span.end_line != span.line else None,
            end_column=span.end_column,
        )

    def to_json(self) -> dict[str, Any]:
        """Omit optional fields that are not set, as the schema allows."""
        data: dict[str, Any] = {"file": self.file, "line": self.line}
        if self.column is not None:
            data["column"] = self.column
        if self.end_line is not None:
            data["endLine"] = self.end_line
        if self.end_column is not None:
            data["endColumn"] = self.end_column
        return data

    @property
    def sort_key(self) -> tuple[str, int, int]:
        return (self.file, self.line, self.column or 0)


@dataclass(frozen=True)
class RelatedLocation:
    """A secondary location, such as the other half of a contradiction."""

    location: Location
    message: str

    def to_json(self) -> dict[str, Any]:
        return {"location": self.location.to_json(), "message": self.message}


@dataclass(frozen=True)
class ElementRef:
    """Which element, and optionally which attribute, a finding points at."""

    tag: str | None = None
    selector: str | None = None
    attribute: str | None = None

    def to_json(self) -> dict[str, Any]:
        data = {
            "tag": self.tag,
            "selector": self.selector,
            "attribute": self.attribute,
        }
        return {k: v for k, v in data.items() if v is not None}


@dataclass(frozen=True)
class Finding:
    """One reported problem.

    ``confidence`` and ``false_positive_risk`` exist because two findings from
    the same rule can deserve different trust (FR-15).
    """

    rule_id: str
    category: Category
    severity: Severity
    message: str
    location: Location
    confidence: float = 1.0
    false_positive_risk: FalsePositiveRisk = FalsePositiveRisk.LOW
    explanation: str | None = None
    suggestion: str | None = None
    element: ElementRef | None = None
    snippet: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    related_locations: tuple[RelatedLocation, ...] = ()
    docs_anchor: str | None = None

    @property
    def id(self) -> str:
        """Stable identifier, so reports can be diffed between runs.

        Derived from the rule and the location only, never from a timestamp,
        so repeated runs on unchanged input give identical ids (NFR-05).
        """
        seed = "|".join(
            [
                self.rule_id,
                self.location.file,
                str(self.location.line),
                str(self.location.column or 0),
            ]
        )
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8]

    @property
    def dedupe_key(self) -> tuple[str, str, int, int]:
        """Same rule at the same place is reported once (FR-17)."""
        return (
            self.rule_id,
            self.location.file,
            self.location.line,
            self.location.column or 0,
        )

    def with_severity(self, severity: Severity) -> "Finding":
        """Return a copy at a different severity, for config overrides."""
        if severity is self.severity:
            return self
        return replace(self, severity=severity)

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "ruleId": self.rule_id,
            "category": self.category.value,
            "severity": self.severity.value,
            "confidence": self.confidence,
            "falsePositiveRisk": self.false_positive_risk.value,
            "message": self.message,
        }
        if self.explanation is not None:
            data["explanation"] = self.explanation
        if self.suggestion is not None:
            data["suggestion"] = self.suggestion
        data["location"] = self.location.to_json()
        if self.element is not None:
            data["element"] = self.element.to_json()
        if self.snippet is not None:
            data["snippet"] = self.snippet
        data["evidence"] = dict(self.evidence)
        data["relatedLocations"] = [
            related.to_json() for related in self.related_locations
        ]
        if self.docs_anchor is not None:
            data["docsAnchor"] = self.docs_anchor
        return data
