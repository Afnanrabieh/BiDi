"""The report envelope: metadata, summary, findings, limitations, diagnostics.

Schema laid out in docs/ARCHITECTURE.md section 6.2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .finding import Finding
from .severity import Severity

__all__ = [
    "SCHEMA_VERSION",
    "TOOL_NAME",
    "RULE_SET_VERSION",
    "STANDING_LIMITATIONS",
    "Diagnostic",
    "Target",
    "Configuration",
    "AnalysisReport",
]

SCHEMA_VERSION = "1.0"
TOOL_NAME = "bidi-ui-checker"
RULE_SET_VERSION = "0.1"

# FR-23: every report states the limitations that applied to the run, so a
# reader does not over-trust it. Wording from docs/ARCHITECTURE.md 6.3.
STANDING_LIMITATIONS: tuple[str, ...] = (
    "The CSS cascade, specificity, and media queries were not resolved; "
    "CSS findings report declarations, not computed styles.",
    "JavaScript was not executed; content rendered at runtime was not "
    "analysed.",
    "Rendered output was not inspected; findings are static risk signals, "
    "not confirmed visual defects.",
    "Attribute-level columns are derived from raw source text and may be "
    "approximate in malformed markup.",
)


@dataclass(frozen=True)
class Diagnostic:
    """A note about the run itself, not about the analysed code."""

    level: str
    message: str
    file: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "message": self.message,
            "file": self.file,
        }


@dataclass(frozen=True)
class Target:
    """What was asked for, and what was actually read."""

    inputs: tuple[str, ...] = ()
    analyzed_files: tuple[str, ...] = ()
    unresolved_references: tuple[str, ...] = ()

    def to_json(self) -> dict[str, Any]:
        return {
            "inputs": list(self.inputs),
            "analyzedFiles": list(self.analyzed_files),
            "unresolvedReferences": list(self.unresolved_references),
        }


@dataclass(frozen=True)
class Configuration:
    """The configuration the run used, echoed back into the report."""

    disabled_rules: tuple[str, ...] = ()
    severity_overrides: dict[str, str] = field(default_factory=dict)
    strict: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "disabledRules": list(self.disabled_rules),
            "severityOverrides": dict(self.severity_overrides),
            "strict": self.strict,
        }


@dataclass(frozen=True)
class AnalysisReport:
    """The complete result of one analysis run."""

    generated_at: str
    target: Target = Target()
    configuration: Configuration = Configuration()
    findings: tuple[Finding, ...] = ()
    limitations: tuple[str, ...] = STANDING_LIMITATIONS
    diagnostics: tuple[Diagnostic, ...] = ()
    tool_version: str = "0.0.0"

    @property
    def highest_severity(self) -> Severity | None:
        """The most severe finding present, or None if there are none."""
        if not self.findings:
            return None
        return max((f.severity for f in self.findings), key=lambda s: s.rank)

    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity is severity)

    @property
    def summary(self) -> dict[str, Any]:
        by_rule: dict[str, int] = {}
        by_category: dict[str, int] = {}
        for finding in self.findings:
            by_rule[finding.rule_id] = by_rule.get(finding.rule_id, 0) + 1
            key = finding.category.value
            by_category[key] = by_category.get(key, 0) + 1

        data: dict[str, Any] = {"total": len(self.findings)}
        for severity in Severity:
            data[severity.summary_key] = self.count(severity)
        data["byRule"] = dict(sorted(by_rule.items()))
        data["byCategory"] = dict(sorted(by_category.items()))
        return data

    def to_json(self) -> dict[str, Any]:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "tool": {
                "name": TOOL_NAME,
                "version": self.tool_version,
                "ruleSetVersion": RULE_SET_VERSION,
            },
            "generatedAt": self.generated_at,
            "target": self.target.to_json(),
            "configuration": self.configuration.to_json(),
            "summary": self.summary,
            "findings": [f.to_json() for f in self.findings],
            "limitations": list(self.limitations),
            "diagnostics": [d.to_json() for d in self.diagnostics],
        }
