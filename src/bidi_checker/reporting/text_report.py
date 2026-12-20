"""Human-readable terminal reporter.

Layout follows docs/ARCHITECTURE.md section 6.4: findings grouped by file and
ordered by line, then a severity tally, then the run's limitations.

A note on the caret row: ``--show-snippets`` underlines the offending span by
character count. That is arithmetically correct but will not line up visually
on a line containing right-to-left text, because the glyphs are laid out
right-to-left while the caret row runs left-to-right. The column numbers in
the finding remain correct. Snippets are therefore off by default here; the
Phase 2 web UI highlights by offset instead.
"""

from __future__ import annotations

from ..model.finding import Finding
from ..model.report import AnalysisReport
from ..model.severity import Severity

__all__ = ["render"]

_SEVERITY_WIDTH = len("visual review")
_POSITION_WIDTH = 6
_RULE_ID_WIDTH = len("BD-DIR-002")
# Column at which a finding's message starts, so continuation lines align.
_MESSAGE_INDENT = (
    _POSITION_WIDTH + 2 + _SEVERITY_WIDTH + 1 + _RULE_ID_WIDTH + 2
)
_PLURALS = {
    Severity.ERROR: ("error", "errors"),
    Severity.WARNING: ("warning", "warnings"),
    Severity.SUGGESTION: ("suggestion", "suggestions"),
    Severity.VISUAL_REVIEW: ("for visual review", "for visual review"),
}


def render(
    report: AnalysisReport,
    show_snippets: bool = False,
    show_limitations: bool = True,
) -> str:
    """Render the report as plain text."""
    lines: list[str] = []

    for path, findings in _group_by_file(report.findings):
        lines.append(path)
        for finding in findings:
            lines.extend(_format_finding(finding, show_snippets))
        lines.append("")

    lines.append(_tally(report))

    if report.diagnostics:
        lines.append("")
        for diagnostic in report.diagnostics:
            where = f" ({diagnostic.file})" if diagnostic.file else ""
            lines.append(f"{diagnostic.level}: {diagnostic.message}{where}")

    if show_limitations and report.limitations:
        lines.append("Limitations: " + _limitations_summary(report))

    return "\n".join(lines)


def _group_by_file(
    findings: tuple[Finding, ...],
) -> list[tuple[str, list[Finding]]]:
    """Group findings by file, preserving the report's sorted order."""
    grouped: dict[str, list[Finding]] = {}
    for finding in findings:
        grouped.setdefault(finding.location.file, []).append(finding)
    return list(grouped.items())


def _format_finding(finding: Finding, show_snippets: bool) -> list[str]:
    position = f"{finding.location.line}:{finding.location.column or 0}"
    severity = finding.severity.label.ljust(_SEVERITY_WIDTH)
    rule_id = finding.rule_id.ljust(_RULE_ID_WIDTH)
    lines = [
        f"{position:>{_POSITION_WIDTH}}  {severity} {rule_id}  "
        f"{finding.message}"
    ]

    indent = " " * _MESSAGE_INDENT
    if finding.suggestion:
        lines.append(f"{indent}-> {finding.suggestion}")
    for related in finding.related_locations:
        where = f"{related.location.line}:{related.location.column or 0}"
        lines.append(f"{indent}   {where}  {related.message}")
    if show_snippets and finding.snippet:
        for snippet_line in finding.snippet.split("\n"):
            lines.append(f"{indent}   {snippet_line}")
    return lines


def _tally(report: AnalysisReport) -> str:
    """The summary line, e.g. ``1 error, 0 warnings, ...``."""
    if not report.findings:
        return "No findings."
    parts = []
    for severity in (
        Severity.ERROR,
        Severity.WARNING,
        Severity.SUGGESTION,
        Severity.VISUAL_REVIEW,
    ):
        count = report.count(severity)
        singular, plural = _PLURALS[severity]
        parts.append(f"{count} {singular if count == 1 else plural}")
    return ", ".join(parts)


def _limitations_summary(report: AnalysisReport) -> str:
    """Short forms of the standing limitations, for one terminal line."""
    short = {
        "The CSS cascade": "CSS cascade not resolved",
        "JavaScript was not": "JavaScript not executed",
        "Rendered output": "rendered output not inspected",
        "Attribute-level": "columns approximate in malformed markup",
    }
    summarised = []
    for limitation in report.limitations:
        for prefix, text in short.items():
            if limitation.startswith(prefix):
                summarised.append(text)
                break
        else:
            summarised.append(limitation.rstrip("."))
    return "; ".join(summarised) + "."
