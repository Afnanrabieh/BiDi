"""In-source suppression comments (FR-32).

A reviewed false positive can be silenced at its location:

.. code-block:: html

    <!-- bidi-check-disable-next-line BD-DIR-002 -->
    <p lang="ar" dir="ltr">Marhaban, this line is a transliteration</p>

The documented form is ``<!-- bidi-check-disable-next-line RULE-ID -->``.
Several rule IDs may be listed, separated by spaces or commas. With no rule
ID the comment suppresses every rule on the next line, which is blunt; naming
the rule is preferred and the only form the documentation advertises.

Why this exists. BD-DIR-002's documented limitations name one case the rule
cannot resolve from the markup alone: content transliterated into Latin
characters but tagged as bare ``lang="ar"``. The documentation's own answer is
"it justifies the suppression mechanism (FR-32) rather than weakening the
rule". This is that mechanism, and it works for every rule, so the 24 rules
still to come inherit it.

Comments are read from the raw source rather than from the parsed tree, so a
suppression works in ``<head>``, between attributes of a multi-line tag, and
in markup a parser rearranges.

Nothing is suppressed silently: a comment that names an unregistered rule, or
that matches no finding, is reported as a diagnostic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .model.finding import Finding
from .model.report import Diagnostic

__all__ = [
    "DIRECTIVE",
    "Suppression",
    "find_suppressions",
    "apply_suppressions",
]

DIRECTIVE = "bidi-check-disable-next-line"

# An HTML comment carrying the directive. Non-greedy so adjacent comments on
# one line stay separate; DOTALL so a comment may wrap across lines.
_COMMENT = re.compile(
    r"<!--\s*" + re.escape(DIRECTIVE) + r"(?P<rules>.*?)-->",
    re.DOTALL | re.IGNORECASE,
)

_RULE_ID = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+")


@dataclass(frozen=True)
class Suppression:
    """One suppression comment.

    ``target_line`` is the line whose findings it silences -- the line after
    the one the comment ends on. ``rule_ids`` empty means every rule.
    """

    comment_line: int
    target_line: int
    rule_ids: frozenset[str]

    def covers(self, finding: Finding) -> bool:
        if finding.location.line != self.target_line:
            return False
        return not self.rule_ids or finding.rule_id in self.rule_ids


def find_suppressions(source: str) -> tuple[Suppression, ...]:
    """Read every suppression comment out of the raw source."""
    found: list[Suppression] = []
    for match in _COMMENT.finditer(source):
        comment_line = source.count("\n", 0, match.start()) + 1
        end_line = source.count("\n", 0, match.end()) + 1
        rule_ids = frozenset(
            rule.upper() for rule in _RULE_ID.findall(match.group("rules"))
        )
        found.append(
            Suppression(
                comment_line=comment_line,
                target_line=end_line + 1,
                rule_ids=rule_ids,
            )
        )
    return tuple(found)


def apply_suppressions(
    findings: list[Finding],
    suppressions: tuple[Suppression, ...],
    path: str,
    known_rule_ids: frozenset[str] = frozenset(),
) -> tuple[list[Finding], list[Diagnostic]]:
    """Drop suppressed findings, and report what each comment did.

    Returns the findings that survive and the diagnostics explaining the
    comments that named an unknown rule or silenced nothing.
    """
    if not suppressions:
        return findings, []

    kept: list[Finding] = []
    used: set[int] = set()
    for finding in findings:
        index = _first_cover(finding, suppressions)
        if index is None:
            kept.append(finding)
        else:
            used.add(index)

    diagnostics = _report(suppressions, used, path, known_rule_ids)
    return kept, diagnostics


# --------------------------------------------------------------- internals


def _first_cover(
    finding: Finding,
    suppressions: tuple[Suppression, ...],
) -> int | None:
    for index, suppression in enumerate(suppressions):
        if suppression.covers(finding):
            return index
    return None


def _report(
    suppressions: tuple[Suppression, ...],
    used: set[int],
    path: str,
    known_rule_ids: frozenset[str],
) -> list[Diagnostic]:
    """A suppression that does nothing is worth saying out loud.

    A typo in a rule ID would otherwise leave the author believing a real
    finding had been reviewed and accepted.
    """
    diagnostics: list[Diagnostic] = []
    for index, suppression in enumerate(suppressions):
        if known_rule_ids:
            unknown = sorted(suppression.rule_ids - known_rule_ids)
            if unknown:
                diagnostics.append(
                    Diagnostic(
                        "warning",
                        f"suppression comment on line "
                        f"{suppression.comment_line} names an unknown "
                        f"rule: " + ", ".join(unknown),
                        file=path,
                    )
                )
        if index not in used:
            diagnostics.append(
                Diagnostic(
                    "info",
                    f"suppression comment on line "
                    f"{suppression.comment_line} matched no finding on "
                    f"line {suppression.target_line}",
                    file=path,
                )
            )
    return diagnostics
