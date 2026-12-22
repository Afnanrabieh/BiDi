"""Orchestration: inputs in, one AnalysisReport out.

This is the function every client calls -- the CLI now, the FastAPI endpoint
in Phase 2 (architecture goal G1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .context.analysis import DEFAULT_BACKEND, AnalysisContext
from .loader import LoadError, discover, display_path_for, load
from .model.finding import Finding
from .model.report import (
    STANDING_LIMITATIONS,
    AnalysisReport,
    Configuration,
    Diagnostic,
    Target,
)
from .model.severity import Severity
from .rules import registry
from .suppression import apply_suppressions, find_suppressions

# Importing the rule modules is what registers the rules.
from .rules import direction as _direction  # noqa: F401

__all__ = ["AnalysisOptions", "analyze", "analyze_source"]


@dataclass(frozen=True)
class AnalysisOptions:
    """How a run should behave. Defaults make the tool work with no config."""

    disabled_rules: frozenset[str] = frozenset()
    severity_overrides: dict[str, Severity] = field(default_factory=dict)
    strict: bool = False
    encoding: str = "utf-8"
    backend: str = DEFAULT_BACKEND
    root: Path | None = None


def analyze(
    inputs: list[Path] | list[str],
    options: AnalysisOptions | None = None,
) -> AnalysisReport:
    """Analyse every supported file under ``inputs``."""
    options = options or AnalysisOptions()
    paths = [Path(item) for item in inputs]

    findings: list[Finding] = []
    diagnostics: list[Diagnostic] = []
    analyzed: list[str] = []

    for target in paths:
        try:
            discovered = discover(target)
        except LoadError as exc:
            diagnostics.append(
                Diagnostic("error", str(exc), file=target.as_posix())
            )
            continue

        if not discovered:
            diagnostics.append(
                Diagnostic(
                    "warning",
                    "no HTML files found under this path",
                    file=target.as_posix(),
                )
            )

        for path in discovered:
            shown = display_path_for(path, options.root)
            try:
                loaded = load(
                    path, root=options.root, encoding=options.encoding
                )
            except LoadError as exc:
                diagnostics.append(Diagnostic("error", str(exc), file=shown))
                continue

            analyzed.append(loaded.display_path)
            context = AnalysisContext.from_source(
                path=loaded.display_path,
                source=loaded.source,
                backend=options.backend,
            )
            file_findings, file_diagnostics = _run_rules(context, options)
            findings.extend(file_findings)
            diagnostics.extend(file_diagnostics)

    return _assemble(
        inputs=[p.as_posix() for p in paths],
        analyzed=analyzed,
        findings=findings,
        diagnostics=diagnostics,
        options=options,
    )


def analyze_source(
    source: str,
    path: str = "<stdin>",
    options: AnalysisOptions | None = None,
) -> AnalysisReport:
    """Analyse HTML held in memory, for stdin and for the Phase 2 API."""
    options = options or AnalysisOptions()
    context = AnalysisContext.from_source(
        path=path, source=source, backend=options.backend
    )
    findings, diagnostics = _run_rules(context, options)
    return _assemble(
        inputs=[path],
        analyzed=[path],
        findings=findings,
        diagnostics=diagnostics,
        options=options,
    )


# --------------------------------------------------------------- internals


def _run_rules(
    context: AnalysisContext,
    options: AnalysisOptions,
) -> tuple[list[Finding], list[Diagnostic]]:
    """Run every enabled rule. A failing rule is a diagnostic, not a crash."""
    findings: list[Finding] = []
    diagnostics: list[Diagnostic] = []

    for rule in registry.enabled_rules(set(options.disabled_rules)):
        try:
            findings.extend(rule.check(context))
        except Exception as exc:  # FR-13: isolate rule failures.
            diagnostics.append(
                Diagnostic(
                    "error",
                    f"rule {rule.rule_id} failed: "
                    f"{type(exc).__name__}: {exc}",
                    file=context.path,
                )
            )

    # FR-32: an author may silence a reviewed false positive in the source.
    findings, suppression_notes = apply_suppressions(
        findings,
        find_suppressions(context.source),
        path=context.path,
        known_rule_ids=frozenset(registry.rule_ids()),
    )
    diagnostics.extend(suppression_notes)
    return findings, diagnostics


def _assemble(
    inputs: list[str],
    analyzed: list[str],
    findings: list[Finding],
    diagnostics: list[Diagnostic],
    options: AnalysisOptions,
) -> AnalysisReport:
    processed = _apply_overrides(_dedupe(findings), options.severity_overrides)
    processed.sort(key=lambda f: (f.location.sort_key, f.rule_id))

    disabled = tuple(sorted(options.disabled_rules))
    for rule_id in disabled:
        if rule_id not in registry.rule_ids():
            diagnostics.append(
                Diagnostic("warning", f"unknown rule disabled: {rule_id}")
            )

    return AnalysisReport(
        generated_at=_timestamp(),
        target=Target(
            inputs=tuple(inputs),
            analyzed_files=tuple(analyzed),
            unresolved_references=(),
        ),
        configuration=Configuration(
            disabled_rules=disabled,
            severity_overrides={
                rule: severity.value
                for rule, severity in sorted(
                    options.severity_overrides.items()
                )
            },
            strict=options.strict,
        ),
        findings=tuple(processed),
        limitations=STANDING_LIMITATIONS,
        diagnostics=tuple(diagnostics),
        tool_version=__version__,
    )


def _dedupe(findings: list[Finding]) -> list[Finding]:
    """One finding per rule per location (FR-17), keeping document order."""
    seen: set[tuple[str, str, int, int]] = set()
    unique: list[Finding] = []
    for finding in findings:
        if finding.dedupe_key in seen:
            continue
        seen.add(finding.dedupe_key)
        unique.append(finding)
    return unique


def _apply_overrides(
    findings: list[Finding],
    overrides: dict[str, Severity],
) -> list[Finding]:
    if not overrides:
        return findings
    return [
        finding.with_severity(overrides[finding.rule_id])
        if finding.rule_id in overrides
        else finding
        for finding in findings
    ]


def _timestamp() -> str:
    """UTC, to the second, in the Z form the schema example uses."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return now.isoformat().replace("+00:00", "Z")
