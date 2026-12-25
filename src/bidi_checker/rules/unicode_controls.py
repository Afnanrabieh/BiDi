"""Unicode bidirectional control character rules.

BD-UNI-001 and BD-UNI-002 are implemented. BD-UNI-003 and BD-UNI-004 are
specified in docs/DETECTION_RULES.md and not yet built.

The two rules here are deliberately layered rather than exclusive, which is
the reading their specifications ask for:

* **BD-UNI-001 reports every legacy control, wherever it sits**, at Warning.
  Its detection logic is "scan the whole file including attribute values and
  comments" and "report each" -- unconditional.
* **BD-UNI-002 escalates the subset that can spoof**, at Error. Its own
  specification says "the plain occurrence is already covered by BD-UNI-001;
  this rule escalates the dangerous positions."

So one U+202E in an ``href`` produces two findings with two rule ids. That is
not duplication: FR-17 and :attr:`Finding.dedupe_key` define a duplicate as
*the same rule* at one location, and the repository already works this way --
BD-DIR-002 and BD-DIR-003 co-fire on a single ``dir`` attribute, where
DETECTION_RULES.md says "both findings are true". Suppressing BD-UNI-001 at
escalated positions would instead mean that disabling BD-UNI-002 (FR-31)
silenced the dangerous case entirely, which is the worse failure. The two
findings cross-reference each other so the relationship is visible in the
report rather than left for the reader to infer.
"""

from __future__ import annotations

from typing import Iterable

from ..context.analysis import AnalysisContext
from ..context.control_scan import (
    LEGACY_CONTROLS,
    OVERRIDE_CONTROLS,
    ControlForm,
    Occurrence,
    RegionKind,
    has_balanced_controls,
    regions_of,
    scan_controls,
)
from ..model.finding import ElementRef, Finding, Location
from ..model.severity import Category, FalsePositiveRisk, Severity
from .base import Rule
from .registry import register

__all__ = ["LegacyBidiControls", "OverrideSpoofing"]

# The modern replacements BD-UNI-001 directs authors to.
_ISOLATE_ADVICE = (
    "Use <bdi>, or the isolate controls U+2066 LRI / U+2067 RLI / "
    "U+2068 FSI with U+2069 PDI, which cannot reorder the text around them."
)


class _Reason:
    """Why BD-UNI-002 considers one occurrence dangerous.

    Plain string constants rather than an enum: these values appear only in
    the ``evidence`` object of a finding, and the severity vocabularies in
    model/severity.py are the ones the JSON schema pins.
    """

    ATTRIBUTE = "attribute-value"
    COMMENT = "comment"
    ANCHOR_TEXT = "anchor-text"
    UNBALANCED_FILE = "unbalanced-file"


_REASON_TEXT = {
    _Reason.ATTRIBUTE: (
        "it sits inside an attribute value, where the displayed value and "
        "the value the browser uses can differ"
    ),
    _Reason.COMMENT: (
        "it sits inside a comment, where it reorders what a reviewer reads "
        "without changing what the machine executes"
    ),
    _Reason.ANCHOR_TEXT: (
        "it sits inside a link's visible label, where it can disguise the "
        "destination a user believes they are clicking"
    ),
    _Reason.UNBALANCED_FILE: (
        "this file uses no balanced bidirectional controls elsewhere, so a "
        "lone override here has no legitimate scope to close"
    ),
}


def _spoofing_reason(
    occurrence: Occurrence, file_is_balanced: bool
) -> str | None:
    """The reason BD-UNI-002 reports this occurrence, or None if it does not.

    The order is the specification's own, most specific first, so a control
    in an ``href`` is reported as an attribute-value case even in a file that
    would also satisfy the catch-all clause.
    """
    region = occurrence.region
    if region.kind is RegionKind.ATTRIBUTE_VALUE:
        return _Reason.ATTRIBUTE
    if region.kind is RegionKind.COMMENT:
        return _Reason.COMMENT
    if region.is_inside("a"):
        return _Reason.ANCHOR_TEXT
    if not file_is_balanced:
        return _Reason.UNBALANCED_FILE
    return None


def _element_ref(occurrence: Occurrence) -> ElementRef | None:
    """Which element and attribute the occurrence sits in, where known.

    ``selector`` is deliberately left unset: the scanner is a lexer over raw
    text and has no element identity to build a CSS path from. A wrong
    selector would be worse than none.
    """
    region = occurrence.region
    tag = region.element
    if tag is None and region.open_elements:
        tag = region.open_elements[-1]
    if tag is None and region.attribute is None:
        return None
    return ElementRef(tag=tag, attribute=region.attribute)


def _where(occurrence: Occurrence) -> str:
    """A short human phrase for where an occurrence sits."""
    region = occurrence.region
    if region.kind is RegionKind.ATTRIBUTE_VALUE:
        return f"the {region.attribute} attribute of <{region.element}>"
    if region.kind is RegionKind.COMMENT:
        return "an HTML comment"
    if region.kind is RegionKind.RAW_TEXT:
        return f"the <{region.element}> element"
    if region.is_inside("a"):
        return "the text of a link"
    if region.open_elements:
        return f"the text of <{region.open_elements[-1]}>"
    return "the document text"


def _written_as(occurrence: Occurrence) -> str:
    """How the control is spelled in the source, for the message."""
    if occurrence.form is ControlForm.HTML_ENTITY:
        return f", written as the HTML entity {occurrence.span.text}"
    if occurrence.form is ControlForm.CSS_ESCAPE:
        return f", written as the CSS escape {occurrence.span.text.strip()}"
    return ""


class LegacyBidiControls(Rule):
    """BD-UNI-001 -- deprecated embedding/override control characters.

    Reports U+202A LRE, U+202B RLE, U+202C PDF, U+202D LRO and U+202E RLO
    wherever they appear in the file, including inside attribute values,
    comments, and ``<script>`` or ``<style>`` bodies (test plan EC-11).

    Only literal codepoints are reported. The escaped forms belong to
    BD-UNI-002, whose limitations require them and which test plan EC-10
    names as the rule that scans entity-decoded input; BD-UNI-001's own
    detection logic is specified against "raw file bytes, decoded".
    """

    rule_id = "BD-UNI-001"
    category = Category.UNICODE_CONTROLS
    default_severity = Severity.WARNING
    default_confidence = 0.95
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        regions = regions_of(context.source)
        balanced = has_balanced_controls(context.source)
        occurrences = scan_controls(
            context.source,
            LEGACY_CONTROLS,
            context.source_map,
            include_escaped=False,
            regions=regions,
        )
        for occurrence in occurrences:
            yield self._finding(context, occurrence, balanced)

    def _finding(
        self,
        context: AnalysisContext,
        occurrence: Occurrence,
        file_is_balanced: bool,
    ) -> Finding:
        escalated = (
            occurrence.char in OVERRIDE_CONTROLS
            and _spoofing_reason(occurrence, file_is_balanced) is not None
        )
        message = (
            f"Deprecated bidirectional control "
            f"{occurrence.codepoint} {occurrence.abbreviation} in "
            f"{_where(occurrence)}."
        )
        explanation = (
            f"{occurrence.codepoint} is {occurrence.name}, one of the legacy "
            f"embedding and override controls. Unicode now directs authors "
            f"to the isolate controls instead: an embedding lets the run "
            f"inside it affect the ordering of the text around it, and an "
            f"isolate does not. The characters are also invisible in an "
            f"editor and nest fragilely, so one unterminated control "
            f"silently reorders every following paragraph."
        )
        if escalated:
            explanation += (
                " BD-UNI-002 reports this same character separately, at "
                "Error, because its position lets it disguise what the "
                "page actually does."
            )

        evidence: dict[str, object] = {
            "codepoint": occurrence.codepoint,
            "characterName": occurrence.name,
            "abbreviation": occurrence.abbreviation,
            "context": occurrence.region.kind.value,
            "escalatedByBdUni002": escalated,
        }
        if occurrence.region.attribute is not None:
            evidence["attribute"] = occurrence.region.attribute

        return Finding(
            rule_id=self.rule_id,
            category=self.category,
            severity=self.default_severity,
            confidence=self.default_confidence,
            false_positive_risk=self.false_positive_risk,
            message=message,
            explanation=explanation,
            suggestion=(
                f"Remove {occurrence.abbreviation} "
                f"({occurrence.codepoint}). {_ISOLATE_ADVICE}"
            ),
            location=Location.from_span(context.path, occurrence.span),
            element=_element_ref(occurrence),
            snippet=context.source_map.snippet(occurrence.span),
            evidence=evidence,
            related_locations=(),
            docs_anchor=self.docs_anchor,
        )


class OverrideSpoofing(Rule):
    """BD-UNI-002 -- override controls spoofing display order.

    Reports U+202E RLO and U+202D LRO where they can make displayed text
    differ from the underlying text: in an attribute value, in the text of an
    ``<a>``, in a comment, or anywhere in a file that uses no balanced
    bidirectional controls of its own.

    Unlike BD-UNI-001 this rule also matches the escaped forms its
    specification names -- ``&#x202E;`` and ``&#8238;`` anywhere, and CSS
    ``\\202e`` escapes inside a ``<style>`` body or a ``style`` attribute --
    because an escape is exactly as effective as the literal character and a
    character scan cannot see it.

    Error severity is justified against NFR-01 because the finding does not
    rest on a judgement about design intent: an override in these positions
    makes the rendered text disagree with the source whatever the author
    meant by it.
    """

    rule_id = "BD-UNI-002"
    category = Category.UNICODE_CONTROLS
    default_severity = Severity.ERROR
    default_confidence = 0.95
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        regions = regions_of(context.source)
        balanced = has_balanced_controls(context.source)
        occurrences = scan_controls(
            context.source,
            OVERRIDE_CONTROLS,
            context.source_map,
            include_escaped=True,
            regions=regions,
        )
        for occurrence in occurrences:
            reason = _spoofing_reason(occurrence, balanced)
            if reason is None:
                continue
            yield self._finding(context, occurrence, reason, balanced)

    def _finding(
        self,
        context: AnalysisContext,
        occurrence: Occurrence,
        reason: str,
        file_is_balanced: bool,
    ) -> Finding:
        message = (
            f"Direction override {occurrence.codepoint} "
            f"{occurrence.abbreviation} in {_where(occurrence)}"
            f"{_written_as(occurrence)}: displayed text can differ from the "
            f"underlying text here."
        )
        explanation = (
            f"{occurrence.codepoint} is {occurrence.name}. It forces every "
            f"following character into one direction until it is popped, so "
            f"what a reader sees is not the order the characters are stored "
            f"in. Reported because {_REASON_TEXT[reason]}. This is the "
            f"mechanism behind filename spoofing and the Trojan Source class "
            f"of attacks: a reviewer reads one thing and the machine does "
            f"another."
        )
        if occurrence.is_escaped:
            explanation += (
                " The escaped form is reported because a browser decodes it "
                "to the same character; it is not safer than the literal "
                "control."
            )

        evidence: dict[str, object] = {
            "codepoint": occurrence.codepoint,
            "characterName": occurrence.name,
            "abbreviation": occurrence.abbreviation,
            "reason": reason,
            "context": occurrence.region.kind.value,
            "form": occurrence.form.value,
            "fileHasBalancedControls": file_is_balanced,
            "alsoReportedByBdUni001": (
                occurrence.form is ControlForm.LITERAL
            ),
        }
        if occurrence.region.attribute is not None:
            evidence["attribute"] = occurrence.region.attribute

        return Finding(
            rule_id=self.rule_id,
            category=self.category,
            severity=self.default_severity,
            confidence=self.default_confidence,
            false_positive_risk=self.false_positive_risk,
            message=message,
            explanation=explanation,
            suggestion=(
                f"Remove {occurrence.abbreviation} "
                f"({occurrence.codepoint}) from {_where(occurrence)}. If a "
                f"reversed display is genuinely required, use "
                f'<bdo dir="rtl"> so the intent is visible in the markup.'
            ),
            location=Location.from_span(context.path, occurrence.span),
            element=_element_ref(occurrence),
            snippet=context.source_map.snippet(occurrence.span),
            evidence=evidence,
            related_locations=(),
            docs_anchor=self.docs_anchor,
        )


register(LegacyBidiControls())
register(OverrideSpoofing())
