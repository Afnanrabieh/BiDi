"""Command-line interface.

    bidi-check test_pages/incorrect.html

Exit codes:

* ``0`` -- no finding at or above the fail threshold
* ``1`` -- at least one such finding
* ``2`` -- the tool could not run (bad arguments, unreadable input)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .analyzer import AnalysisOptions, analyze, analyze_source
from .console import configure_stdio, safe_text
from .model.report import AnalysisReport
from .model.severity import Severity
from .reporting import json_report, text_report

__all__ = ["main", "build_parser"]

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bidi-check",
        description=(
            "Detect bidirectional (RTL/LTR) problems in HTML interfaces."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="HTML files or directories to analyse. Omit to read stdin.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="write the report to this file instead of stdout",
    )
    parser.add_argument(
        "--fail-on",
        choices=tuple(s.value for s in Severity) + ("never",),
        default=Severity.ERROR.value,
        help=(
            "lowest severity that makes the exit code non-zero "
            "(default: error)"
        ),
    )
    parser.add_argument(
        "--disable",
        action="append",
        default=[],
        metavar="RULE_ID",
        help="disable a rule; repeatable",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="input encoding (default: utf-8)",
    )
    parser.add_argument(
        "--show-snippets",
        action="store_true",
        help=(
            "show source snippets in text output; caret alignment is not "
            "reliable on right-to-left lines"
        ),
    )
    parser.add_argument(
        "--no-limitations",
        action="store_true",
        help="omit the limitations line from text output",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"bidi-check {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    args = build_parser().parse_args(argv)

    options = AnalysisOptions(
        disabled_rules=frozenset(args.disable),
        encoding=args.encoding,
    )

    try:
        if args.paths:
            report = analyze(args.paths, options)
        else:
            report = analyze_source(sys.stdin.read(), "<stdin>", options)
    except OSError as exc:
        print(f"bidi-check: {exc}", file=sys.stderr)
        return EXIT_ERROR

    rendered = _render(report, args)
    if args.output is not None:
        _write(report, args, rendered)
    else:
        print(safe_text(rendered))

    if _has_blocking_errors(report.diagnostics):
        return EXIT_ERROR
    return _exit_code(report, args.fail_on)


# --------------------------------------------------------------- internals


def _render(report: AnalysisReport, args: argparse.Namespace) -> str:
    if args.format == "json":
        return json_report.render(report)
    return text_report.render(
        report,
        show_snippets=args.show_snippets,
        show_limitations=not args.no_limitations,
    )


def _write(
    report: AnalysisReport,
    args: argparse.Namespace,
    rendered: str,
) -> None:
    if args.format == "json":
        json_report.write(report, args.output)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    print(f"report written to {args.output.as_posix()}")


def _has_blocking_errors(diagnostics) -> bool:
    """An unreadable input is a tool failure, not a finding."""
    return any(d.level == "error" and d.file for d in diagnostics)


def _exit_code(report: AnalysisReport, fail_on: str) -> int:
    if fail_on == "never":
        return EXIT_OK
    threshold = Severity.from_string(fail_on)
    highest = report.highest_severity
    if highest is not None and highest.rank >= threshold.rank:
        return EXIT_FINDINGS
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
