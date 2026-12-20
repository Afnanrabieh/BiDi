"""JSON reporter.

``ensure_ascii=False`` throughout: Arabic and Hebrew are written as real
UTF-8 characters, not ``\\uXXXX`` escapes, so the report stays readable and
round-trips byte-for-byte (test cases EN-02, EN-03).
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from ..model.report import AnalysisReport

__all__ = ["to_dict", "render", "write"]


def to_dict(report: AnalysisReport) -> dict:
    """The report as plain data, matching docs/ARCHITECTURE.md section 6.2."""
    return report.to_json()


def render(report: AnalysisReport, indent: int = 2) -> str:
    """Serialise the report as JSON text."""
    return json.dumps(
        to_dict(report),
        ensure_ascii=False,
        indent=indent,
        sort_keys=False,
    )


def write(report: AnalysisReport, path: Path, indent: int = 2) -> None:
    """Write the report to a file as UTF-8 with LF line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(render(report, indent=indent))
        handle.write("\n")
