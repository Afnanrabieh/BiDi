"""Direction-declaration rules.

BD-DIR-001, BD-DIR-002, BD-DIR-003 and BD-DIR-004 are implemented. BD-DIR-005
is specified in docs/DETECTION_RULES.md and not yet built.
"""

from __future__ import annotations

from typing import Iterable

from bs4.element import Tag

from ..context.analysis import AnalysisContext
from ..context.direction import (
    document_strong_counts,
    outermost_declarations,
    subtree_share,
)
from ..context.inline_css import (
    declares_direction_for,
    declares_root_direction,
)
from ..context.language import LanguageDirection, direction_of_language
from ..context.templating import is_interpolated
from ..context.unicode_bidi import StrongCounts, count_strong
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

__all__ = [
    "MissingRootDir",
    "DirContradictsLang",
    "InvalidDirValue",
    "DirectionBelowRoot",
]

# Only these two dir values make a directional claim that can contradict
# lang. "auto" defers to the content, so it is never a contradiction, and an
# invalid value is BD-DIR-003's concern, not this rule's.
DIRECTIONAL_VALUES = frozenset({"ltr", "rtl"})

# Everything the dir attribute accepts. "auto" makes no directional claim of
# its own -- it defers to the content -- so it is valid (BD-DIR-003) without
# being contradictable (BD-DIR-002).
VALID_DIR_VALUES = DIRECTIONAL_VALUES | {"auto"}

# BD-DIR-001 thresholds. The absolute count is the documented default N; the
# share is the documented mitigation, "require strong-RTL characters to
# exceed both an absolute count and a share of all strong characters", and it
# is what keeps a predominantly English page that quotes one Arabic phrase
# from being told to set dir="rtl" on its root.
MIN_STRONG_RTL = 3
MIN_RTL_SHARE = 0.5

# <bdo> exists to *override* direction: "bidirectional override". A dir on it
# is a rendering instruction about character order, not a claim about the
# language of the content, so a dir that disagrees with lang is what the
# element is for rather than a contradiction. DETECTION_RULES.md says as much
# under BD-MIX-005: "<bdo> is genuinely correct for demonstrating or forcing
# raw order."
#
# <bdi> is deliberately NOT excluded. It *isolates* a run without overriding
# it, and an explicit dir on it still declares that run's base direction, so
# a dir contradicting lang is as wrong there as on a <span>.
OVERRIDE_ELEMENTS = frozenset({"bdo"})

_DIRECTION_WORDS = {"rtl": "right-to-left", "ltr": "left-to-right"}


class MissingRootDir(Rule):
    """BD-DIR-001 -- missing ``dir`` on ``<html>`` with RTL content.

    The document's visible text is predominantly right-to-left but the root
    element declares no base direction, so the browser falls back to
    left-to-right.

    Three conditions must all hold, following the documented detection logic:
    enough strong right-to-left text, no ``dir`` on ``<html>``, and no CSS
    ``direction`` on ``html``/``:root``/``body`` in the document's own
    markup. Invisible directional marks are excluded from the character count
    -- U+200F and U+061C carry strong classes, so counting them would report
    an English page holding one invisible mark as a right-to-left document
    (test plan UC-09 and UC-10).
    """

    rule_id = "BD-DIR-001"
    category = Category.DIRECTION_DECLARATION
    default_severity = Severity.ERROR
    default_confidence = 0.9
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        root = context.soup.find("html")
        if not isinstance(root, Tag):
            # A fragment has no root element to carry dir, and it is normally
            # embedded in a document whose root does. Reporting an Error here
            # could not distinguish a defect from a deliberate choice.
            return
        if "dir" in root.attrs:
            # Present but wrong is BD-DIR-002's or BD-DIR-003's concern; this
            # rule reports only the absent attribute.
            return

        counts, first_rtl = _strong_text_counts(context)
        if counts.rtl < MIN_STRONG_RTL:
            return
        if counts.rtl_share <= MIN_RTL_SHARE:
            return  # Mostly left-to-right: the root should stay ltr.
        if declares_root_direction(context.soup):
            return  # Declared in CSS instead -- BD-INH-002's concern.

        tag_span = context.tag_span(root)
        if tag_span is None:
            return  # No position: a finding without one would be worse.

        lang_value = context.attribute_value(root, "lang")
        related: list[RelatedLocation] = []
        lang_attr = context.attribute_span(root, "lang")
        if lang_value is not None and lang_attr is not None:
            related.append(
                RelatedLocation(
                    location=Location.from_span(context.path, lang_attr.full),
                    message=(
                        f'The document declares lang="{lang_value}" here, '
                        f"but no matching base direction."
                    ),
                )
            )
        content_span = (
            context.tag_span(first_rtl) if first_rtl is not None else None
        )
        if content_span is not None:
            related.append(
                RelatedLocation(
                    location=Location.from_span(context.path, content_span),
                    message="Right-to-left text appears here.",
                )
            )

        share = round(counts.rtl_share, 3)
        evidence: dict[str, object] = {
            "strongRtlCount": counts.rtl,
            "strongLtrCount": counts.ltr,
            "rtlShare": share,
            "minimumStrongRtl": MIN_STRONG_RTL,
            "minimumRtlShare": MIN_RTL_SHARE,
        }
        if lang_value is not None:
            evidence["rootLang"] = lang_value

        yield Finding(
            rule_id=self.rule_id,
            category=self.category,
            severity=self.default_severity,
            confidence=self.default_confidence,
            false_positive_risk=self.false_positive_risk,
            message=(
                "Document contains right-to-left text but the <html> "
                "element has no dir attribute."
            ),
            explanation=(
                f"{counts.rtl} of the {counts.total} strong directional "
                f"characters in text that declares no direction of its own "
                f"are right-to-left. With no dir on the root element the "
                f"base direction defaults to left-to-right, so right-to-left "
                f"paragraphs align to the wrong edge, punctuation at the "
                f"end of a sentence resolves against the wrong base "
                f"direction and moves to the wrong side, and the scrollbar "
                f"and other user-agent affordances stay on the left."
            ),
            suggestion=(
                'Add dir="rtl" to the <html> element. If the document is '
                "not mainly right-to-left, declare dir on the element that "
                "wraps the right-to-left content instead."
            ),
            location=Location.from_span(context.path, tag_span),
            element=ElementRef(
                tag=root.name,
                selector=context.selector_for(root),
                attribute=None,
            ),
            snippet=context.source_map.snippet(tag_span),
            evidence=evidence,
            related_locations=tuple(related),
            docs_anchor=self.docs_anchor,
        )


def _strong_text_counts(
    context: AnalysisContext,
) -> tuple[StrongCounts, Tag | None]:
    """Count strong characters in *undirected* text, and locate the first.

    Text in ``<script>`` and ``<style>`` is excluded by the context, so an
    Arabic string literal in a script is not page content (test plan EC-11).

    Text inside an element that declares its own ``dir`` is excluded too.
    That text's base direction *is* declared -- just not on the root -- and
    saying otherwise would be false. It is the difference between this rule
    and BD-DIR-004 ("direction declared below ``<html>`` only"), which is
    the rule that reports a ``dir`` in the wrong place, at Warning. The
    exclusion also resolves an asymmetry in the specification, whose CSS
    condition names ``body`` while its attribute condition names only
    ``html``: a ``dir`` on ``<body>`` and a CSS ``direction`` on ``body``
    declare the same thing and are now treated alike.
    """
    rtl = ltr = 0
    first_rtl: Tag | None = None
    for parent, text in context.text_nodes():
        if parent is not None and _has_declared_direction(parent):
            continue
        counts = count_strong(text)
        rtl += counts.rtl
        ltr += counts.ltr
        if first_rtl is None and counts.rtl and parent is not None:
            first_rtl = parent
    return StrongCounts(rtl=rtl, ltr=ltr), first_rtl


def _has_declared_direction(element: Tag) -> bool:
    """True when the element or an ancestor declares a usable ``dir``.

    An invalid value is not a declaration: the browser ignores it, so the
    text really is undirected (BD-DIR-003 reports the value itself). A
    templated value is treated as a declaration, because the tool cannot see
    what is substituted and suppressing an Error is the safe way to be wrong.
    """
    for node in (element, *element.parents):
        if not isinstance(node, Tag):
            continue
        value = node.get("dir")
        if not isinstance(value, str):
            continue
        if value.lower() in VALID_DIR_VALUES or is_interpolated(value):
            return True
    return False


class DirContradictsLang(Rule):
    """BD-DIR-002 -- ``dir`` contradicts ``lang``.

    An element declares a language written in one direction while declaring
    the opposite ``dir``. The two attributes make contradictory claims about
    the same content, so one of them is wrong.

    Severity is Error because the rule can tell a defect from a deliberate
    choice. It stays silent wherever it cannot: a bi-script language without
    a script subtag and an unrecognised language are both undetermined and
    produce nothing; an explicit script subtag overrides the language
    default, so the transliteration case (``lang="ar-Latn" dir="ltr"``)
    resolves correctly rather than firing; and ``<bdo>``, whose whole
    purpose is overriding direction, is out of scope.
    """

    rule_id = "BD-DIR-002"
    category = Category.DIRECTION_DECLARATION
    default_severity = Severity.ERROR
    default_confidence = 0.95
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        for element in context.elements_with_all_attributes("lang", "dir"):
            if element.name in OVERRIDE_ELEMENTS:
                continue  # Deliberate override, not a contradiction.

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


class InvalidDirValue(Rule):
    """BD-DIR-003 -- invalid ``dir`` value.

    ``dir`` is an enumerated attribute accepting only ``ltr``, ``rtl`` and
    ``auto``, matched ASCII case-insensitively. A browser ignores any other
    value and falls back to inheritance, so the author believes a direction
    is set when it is not and nothing in the rendered page says otherwise.

    Two cases are deliberately not reported. ``dir="RTL"`` is valid, because
    the match is case-insensitive (test plan DC-09). A value holding a
    template placeholder -- ``dir="{{ direction }}"`` -- is substituted
    server-side, so the markup this tool sees is not what the browser sees.
    """

    rule_id = "BD-DIR-003"
    category = Category.DIRECTION_DECLARATION
    default_severity = Severity.ERROR
    default_confidence = 0.95
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        for element in context.elements_with_attribute("dir"):
            value = context.raw_attribute_value(element, "dir")
            if value is None:  # pragma: no cover - guarded by the iterator
                continue
            if value.lower() in VALID_DIR_VALUES:
                continue
            if is_interpolated(value):
                continue  # Substituted before a browser sees it.

            finding = self._build_finding(context, element, value)
            if finding is not None:
                yield finding

    # ------------------------------------------------------------- building

    def _build_finding(
        self,
        context: AnalysisContext,
        element: Tag,
        value: str,
    ) -> Finding | None:
        dir_attr = context.attribute_span(element, "dir")
        if dir_attr is None:
            # Same reasoning as BD-DIR-002: no position, no finding.
            return None

        trimmed = value.strip().lower()
        nearest = _nearest_valid_dir(value)
        shown = f'dir="{value}"'

        if not value:
            message = (
                "The dir attribute has no value, and an empty dir is not a "
                "valid direction."
            )
        else:
            message = (
                f"{shown} is not a valid direction. The dir attribute "
                f"accepts only ltr, rtl, or auto."
            )

        explanation = (
            "dir is an enumerated attribute: a value outside ltr, rtl, and "
            "auto is not a recognised keyword, so the browser ignores the "
            "attribute entirely and the element inherits its base direction "
            "from its parent. The direction the author intended is never "
            "applied."
        )
        if trimmed in VALID_DIR_VALUES:
            explanation += (
                f' Here the value is "{trimmed}" surrounded by whitespace. '
                f"Enumerated attribute values are matched exactly apart "
                f"from ASCII case, so the whitespace makes the value "
                f"invalid even though the keyword itself is spelled "
                f"correctly."
            )

        if nearest is not None:
            suggestion = f'Change {shown} to dir="{nearest}".'
        elif not value:
            suggestion = (
                'Give dir a value of "ltr", "rtl", or "auto", or remove the '
                "attribute to inherit the base direction from the parent."
            )
        else:
            suggestion = (
                f'Replace {shown} with dir="ltr", dir="rtl", or '
                f'dir="auto", or remove the attribute to inherit the base '
                f"direction from the parent."
            )

        evidence: dict[str, object] = {
            "declaredDir": value,
            "validValues": sorted(VALID_DIR_VALUES),
            "isEmpty": not value,
        }
        if nearest is not None:
            evidence["nearestValidValue"] = nearest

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
            related_locations=(),
            docs_anchor=self.docs_anchor,
        )


# Values whose intended direction is obvious, so the finding can name the
# correction instead of only listing the three legal keywords. Kept small on
# purpose: a wrong guess here is worse than no guess.
_NEAREST_VALID_DIR = {
    "right": "rtl",
    "right-to-left": "rtl",
    "righttoleft": "rtl",
    "rl": "rtl",
    "left": "ltr",
    "left-to-right": "ltr",
    "lefttoright": "ltr",
    "lr": "ltr",
    "automatic": "auto",
}


def _nearest_valid_dir(value: str) -> str | None:
    """The valid value this one was probably meant to be, if it is obvious."""
    trimmed = value.strip().lower()
    if trimmed in VALID_DIR_VALUES:
        return trimmed  # Correct keyword, surrounded by whitespace.
    return _NEAREST_VALID_DIR.get(trimmed)


# ------------------------------------------------------------- BD-DIR-004

# The fraction of the document's strong text a declaration's subtree must
# cover before it counts as the page's base direction rather than a marked-up
# region inside it. The specification's discriminator: "checking whether the
# directed subtree holds most of the document's strong text".
MIN_SUBTREE_SHARE = 0.5


def _declares_any_direction(element: Tag) -> bool:
    """True when this element alone declares a usable ``dir``.

    The same vocabulary test ``_has_declared_direction`` applies per node, as
    a standalone predicate: an invalid value is not a declaration because the
    browser ignores it, and a templated value is treated as one because the
    tool cannot see what is substituted.
    """
    value = element.get("dir")
    if not isinstance(value, str):
        return False
    return value.lower() in VALID_DIR_VALUES or is_interpolated(value)


def _declares_rtl(element: Tag) -> bool:
    """True when this element declares ``dir="rtl"`` specifically.

    ``auto`` is excluded deliberately. It makes no directional claim of its
    own -- BD-DIR-002 skips it for the same reason and BD-DIR-003 counts it
    valid -- and it is the value authors choose on purpose for content whose
    direction they cannot know. Recorded as a documented false negative under
    BD-DIR-004: the root-level defect is real for a predominantly RTL page
    using ``dir="auto"`` below the root, and goes unreported.
    """
    value = element.get("dir")
    if not isinstance(value, str):
        return False
    return value.lower() == "rtl"


class DirectionBelowRoot(Rule):
    """BD-DIR-004 -- direction declared below ``<html>`` only.

    The page's base direction is right-to-left and is declared on ``<body>``
    or on a wrapper rather than on the root. Text inside that subtree is
    ordered correctly, so nothing looks wrong inside the page, but everything
    the root governs is still left-to-right: which side the viewport
    scrollbar sits on, the alignment of user-agent UI such as dialogs and
    form controls, and any element rendered outside the wrapper.

    This rule closes the gap BD-DIR-001 deliberately left. BD-DIR-001
    excludes text that declares its own direction from its counts, so markup
    like ``<html lang="ar"><body dir="rtl">`` produced no finding at all.
    It is a Warning rather than an Error because the discriminator -- whether
    the directed subtree holds most of the document's strong text -- is a
    heuristic: a deliberately left-to-right page containing one right-to-left
    region should mark the region, not the root, and that is correct.
    """

    rule_id = "BD-DIR-004"
    category = Category.DIRECTION_DECLARATION
    default_severity = Severity.WARNING
    default_confidence = 0.6
    false_positive_risk = FalsePositiveRisk.MEDIUM

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        root = context.soup.find("html")
        if not isinstance(root, Tag):
            # A fragment has no root to hoist a declaration to, and is
            # normally embedded in a document whose root carries one.
            return
        if _declares_any_direction(root):
            return  # Declared at the root: 001, 002 and 003 own that case.
        if declares_direction_for(context.soup, "root"):
            return  # Declared at the root in CSS, via html or :root.

        document = document_strong_counts(context)
        if document.rtl < MIN_STRONG_RTL:
            return
        if document.rtl_share <= MIN_RTL_SHARE:
            # Predominantly left-to-right. A right-to-left region inside such
            # a page is correctly marked on the region, which is exactly the
            # false positive the specification's limitations warn about.
            return

        candidates = outermost_declarations(context, _declares_rtl)
        share = subtree_share(context, candidates, document)
        declared_in_css = False

        if not candidates or share <= MIN_SUBTREE_SHARE:
            # No attribute candidate covers the page. The other half of the
            # detection logic is a CSS declaration on body, which reaches all
            # of the document's text by definition.
            body = context.soup.find("body")
            if not isinstance(body, Tag):
                return
            if not declares_direction_for(context.soup, "body"):
                return
            candidates = (body,)
            share = subtree_share(context, candidates, document)
            declared_in_css = True
            if share <= MIN_SUBTREE_SHARE:
                return

        yield self._finding(
            context, root, candidates, share, declared_in_css, document
        )

    def _finding(
        self,
        context: AnalysisContext,
        root: Tag,
        candidates: tuple[Tag, ...],
        share: float,
        declared_in_css: bool,
        document: StrongCounts,
    ) -> Finding:
        subject = candidates[0]
        attribute = None if declared_in_css else "dir"
        span = (
            context.tag_span(subject)
            if declared_in_css
            else _dir_attribute_span(context, subject)
        )
        if span is None:  # pragma: no cover - defended, not reachable in tests
            span = context.tag_span(subject)

        how = (
            f"a CSS direction declaration on <{subject.name}>"
            if declared_in_css
            else f'dir="rtl" on <{subject.name}>'
        )
        extra = (
            f" and {len(candidates) - 1} further element(s)"
            if len(candidates) > 1
            else ""
        )
        message = (
            f"Base direction is declared by {how}{extra}, not on <html>. "
            f"The root element is still left-to-right."
        )
        explanation = (
            f"This subtree holds {share:.0%} of the document's strong "
            f"directional text, so it is the page's base direction rather "
            f"than a right-to-left region inside a left-to-right page. "
            f"Declared here, the ordering inside the subtree is correct but "
            f"everything the root governs is not: the side the viewport "
            f"scrollbar appears on, the alignment of user-agent UI such as "
            f"dialogs and form controls, and any element rendered outside "
            f"the subtree. HTML's own guidance is to set the base direction "
            f"on the root element."
        )
        if len(candidates) > 1:
            explanation += (
                f" {len(candidates)} sibling declarations cover the page "
                f"between them; none holds a majority alone, but the root "
                f"carrying none of them is the same mistake."
            )

        lang = context.attribute_value(root, "lang")
        suggestion = (
            f'Move the declaration to the root: <html'
            f'{f" lang=\"{lang}\"" if lang else ""} dir="rtl">, and remove '
            f"it from <{subject.name}> unless that subtree genuinely differs "
            f"from the page."
        )

        related: list[RelatedLocation] = []
        root_span = context.tag_span(root)
        if root_span is not None:
            related.append(
                RelatedLocation(
                    location=Location.from_span(context.path, root_span),
                    message=(
                        "The root element declares no base direction; this "
                        "is where it belongs."
                    ),
                )
            )
        for other in candidates[1:]:
            other_span = _dir_attribute_span(context, other)
            if other_span is not None:
                related.append(
                    RelatedLocation(
                        location=Location.from_span(
                            context.path, other_span
                        ),
                        message=(
                            f"<{other.name}> also declares the base "
                            f"direction here."
                        ),
                    )
                )

        return Finding(
            rule_id=self.rule_id,
            category=self.category,
            severity=self.default_severity,
            confidence=self.default_confidence,
            false_positive_risk=self.false_positive_risk,
            message=message,
            explanation=explanation,
            suggestion=suggestion,
            location=Location.from_span(context.path, span),
            element=ElementRef(
                tag=subject.name,
                selector=context.selector_for(subject),
                attribute=attribute,
            ),
            snippet=context.source_map.snippet(span),
            evidence={
                "declaredOn": subject.name,
                "declaredVia": "css" if declared_in_css else "dir-attribute",
                "subtreeShare": round(share, 3),
                "declarationCount": len(candidates),
                "strongRtlCount": document.rtl,
                "strongLtrCount": document.ltr,
                "rtlShare": round(document.rtl_share, 3),
            },
            related_locations=tuple(related),
            docs_anchor=self.docs_anchor,
        )


def _dir_attribute_span(context: AnalysisContext, element: Tag):
    """The span of an element's ``dir`` attribute, if it can be located."""
    attribute = context.attribute_span(element, "dir")
    return attribute.full if attribute is not None else None


register(MissingRootDir())
register(DirContradictsLang())
register(InvalidDirValue())
register(DirectionBelowRoot())
