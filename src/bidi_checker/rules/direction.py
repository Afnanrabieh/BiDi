"""Direction-declaration rules.

Only BD-DIR-002 is implemented. The other rules in this category
(BD-DIR-001, 003, 004, 005) are specified in docs/DETECTION_RULES.md and not
yet built.
"""

from __future__ import annotations

from typing import Iterable

from ..context.analysis import AnalysisContext
from ..context.language import LanguageDirection, direction_of_language
from ..model.finding import (
    ElementRef,
    Finding,
    Location,
    RelatedLocation,
)
from ..model.severity import Category, FalsePositiveRisk, Severity
from ..sourcemap import Attribute
from .base import Rule
from .registry import register

__all__ = ["DirContradictsLang"]

# Only these two dir values make a directional claim that can contradict
# lang. "auto" defers to the content, so it is never a contradiction, and an
# invalid value is BD-DIR-003's concern, not this rule's.
DIRECTIONAL_VALUES = frozenset({"ltr", "rtl"})

_DIRECTION_WORDS = {"rtl": "right-to-left", "ltr": "left-to-right"}


class DirContradictsLang(Rule):
    """BD-DIR-002 -- ``dir`` contradicts ``lang``.

    An element declares a language written in one direction while declaring
    the opposite ``dir``. The two attributes make contradictory claims about
    the same content, so one of them is wrong.

    Severity is Error because the rule can tell a defect from a deliberate
    choice: a bi-script language without a script subtag is treated as
    undetermined and produces nothing, and an explicit script subtag
    overrides the language default, so the transliteration case
    (``lang="ar-Latn" dir="ltr"``) resolves correctly rather than firing.
    """

    rule_id = "BD-DIR-002"
    category = Category.DIRECTION_DECLARATION
    default_severity = Severity.ERROR
    default_confidence = 0.95
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        for element in context.elements_with_all_attributes("lang", "dir"):
            lang_value = context.attribute_value(element, "lang")
            dir_value = context.attribute_value(element, "dir")
            if lang_value is None or dir_value is None:
                continue

            declared_dir = dir_value.strip().lower()
            if declared_dir not in DIRECTIONAL_VALUES:
                continue  # "auto", or invalid -- see BD-DIR-003.

            resolved = direction_of_language(lang_value)
            if not resolved.is_determined:
                continue  # Ambiguous or unknown script: stay silent.
            if resolved.direction == declared_dir:
                continue  # They agree.

            finding = self._build_finding(
                context, element, lang_value, declared_dir, resolved
            )
            if finding is not None:
                yield finding

    # ------------------------------------------------------------- building

    def _build_finding(
        self,
        context: AnalysisContext,
        element,
        lang_value: str,
        declared_dir: str,
        resolved: LanguageDirection,
    ) -> Finding | None:
        dir_attr = context.source_map.attribute_of(element, "dir")
        if dir_attr is None:
            # The parser saw the attribute but it could not be located in the
            # raw text. Reporting a finding with no position would be worse
            # than reporting none; the engine records the gap as a diagnostic.
            return None
        lang_attr = context.source_map.attribute_of(element, "lang")

        expected_dir = resolved.direction or ""
        language = resolved.language_name
        direction_words = _DIRECTION_WORDS[expected_dir]

        message = (
            f'Element declares lang="{lang_value}" '
            f"(a {direction_words} language) "
            f'but dir="{declared_dir}".'
        )
        explanation = (
            f"{language} is written {direction_words}. "
            f'With dir="{declared_dir}" the base direction is '
            f"{_DIRECTION_WORDS[declared_dir]}, so paragraphs align to the "
            f"wrong edge and punctuation at the ends of sentences resolves "
            f"against the wrong base direction."
        )
        suggestion = (
            f'Change dir="{declared_dir}" to dir="{expected_dir}" on the '
            f"<{element.name}> element."
        )

        evidence: dict[str, object] = {
            "langSubtag": resolved.primary,
            "langScriptDirection": expected_dir,
            "declaredDir": declared_dir,
            "resolvedVia": resolved.source,
        }
        if resolved.script is not None:
            evidence["scriptSubtag"] = resolved.script

        return Finding(
            rule_id=self.rule_id,
            category=self.category,
            severity=self.default_severity,
            confidence=self.default_confidence,
            false_positive_risk=self.false_positive_risk,
            message=message,
            explanation=explanation,
            suggestion=suggestion,
            location=Location.from_span(context.path, dir_attr.full),
            element=ElementRef(
                tag=element.name,
                selector=context.selector_for(element),
                attribute="dir",
            ),
            snippet=context.source_map.snippet(dir_attr.full),
            evidence=evidence,
            related_locations=_related(context, lang_attr, lang_value),
            docs_anchor=self.docs_anchor,
        )


def _related(
    context: AnalysisContext,
    lang_attr: Attribute | None,
    lang_value: str,
) -> tuple[RelatedLocation, ...]:
    """Point at the other half of the contradiction, the ``lang`` attribute."""
    if lang_attr is None:
        return ()
    return (
        RelatedLocation(
            location=Location.from_span(context.path, lang_attr.full),
            message=f'The conflicting lang="{lang_value}" is declared here.',
        ),
    )


register(DirContradictsLang())
