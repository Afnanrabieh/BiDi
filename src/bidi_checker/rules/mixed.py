"""Mixed-content and isolation rules.

BD-MIX-002 is implemented. BD-MIX-001, BD-MIX-003, BD-MIX-004 and BD-MIX-005
are specified in docs/DETECTION_RULES.md and not yet built.
"""

from __future__ import annotations

from typing import Iterable, Iterator

from bs4.element import NavigableString, Tag

from ..context.analysis import NON_CONTENT_ELEMENTS, AnalysisContext
from ..context.direction import document_strong_counts
from ..context.interpolation import (
    Placeholder,
    placeholders_in,
    without_placeholders,
)
from ..context.templating import is_interpolated
from ..context.unicode_bidi import StrongCounts, count_strong
from ..model.finding import ElementRef, Finding, Location
from ..model.severity import Category, FalsePositiveRisk, Severity
from .base import Rule
from .direction import VALID_DIR_VALUES
from .registry import register

__all__ = ["UnisolatedInterpolation"]

# The element HTML added for exactly this problem. It isolates its content
# unconditionally, with no dir needed.
ISOLATING_ELEMENT = "bdi"

# Isolate initiators and their terminator (U+2066-U+2069). An initiator opens
# a scope the surrounding text cannot reorder; PDI closes it. Spelled from the
# vocabulary in context/unicode_bidi.py rather than respelled as a range.
_ISOLATE_INITIATORS = frozenset(
    {
        "\u2066",  # LEFT-TO-RIGHT ISOLATE
        "\u2067",  # RIGHT-TO-LEFT ISOLATE
        "\u2068",  # FIRST STRONG ISOLATE
    }
)
_POP_DIRECTIONAL_ISOLATE = "\u2069"

# Elements that hold text but admit no child elements, so no wrapper can be
# inserted inside them. The suggestion for a placeholder in one of these names
# the remedy that does work there instead of one that cannot be applied.
NO_MARKUP_ELEMENTS = frozenset({"title", "textarea", "option"})

# Elements of NO_MARKUP_ELEMENTS that still accept a dir of their own. <title>
# is not among them: it is not rendered in the page, so a dir on it does not
# isolate an interpolated value from the rest of the title.
_DIR_ON_SELF_ELEMENTS = frozenset({"textarea", "option"})

# Confidence tiers. "Medium" in the specification, set against the values the
# implemented rules already use (BD-DIR-004 reads 0.6 as medium).
CONFIDENCE_WITH_RTL_EVIDENCE = 0.60
CONFIDENCE_WITHOUT_RTL_EVIDENCE = 0.40
# Subtracted when the placeholder names direction-neutral-looking data. The
# specification says such a name "may reasonably lower confidence" -- lower,
# never exempt, so the finding is still made and still reviewable.
NEUTRAL_IDENTIFIER_PENALTY = 0.20


class UnisolatedInterpolation(Rule):
    """BD-MIX-002 -- unknown-direction interpolated value not isolated.

    A template placeholder sits in a text node with no isolation around it.
    What gets substituted -- a user name, a city, a product title -- may be
    left-to-right or right-to-left, and the author cannot know which, so an
    unisolated value reorders the punctuation around it for some users' data
    and not others'. This is the case ``<bdi>`` was added to HTML for.

    Warning, not Error: a placeholder holding an integer or an ISO date needs
    no isolation and the tool cannot read the value's type, so the rule
    cannot tell a defect from a deliberate choice (NFR-01).
    """

    rule_id = "BD-MIX-002"
    category = Category.MIXED_CONTENT
    default_severity = Severity.WARNING
    default_confidence = CONFIDENCE_WITH_RTL_EVIDENCE
    false_positive_risk = FalsePositiveRisk.LOW

    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        # Computed once per file: both are whole-document questions, and the
        # residual cache keeps the isolation test linear in the number of
        # placeholders rather than quadratic.
        document_has_rtl = document_strong_counts(context).rtl > 0
        residuals: dict[int, StrongCounts] = {}

        for placeholder in placeholders_in(context):
            if _is_isolated(placeholder, residuals):
                continue
            yield self._finding(context, placeholder, document_has_rtl)

    # ------------------------------------------------------------ building

    def _finding(
        self,
        context: AnalysisContext,
        placeholder: Placeholder,
        document_has_rtl: bool,
    ) -> Finding:
        parent = placeholder.parent
        tag = parent.name if parent is not None else None

        rtl_evidence = document_has_rtl or _has_rtl_ancestor(parent)
        confidence = (
            CONFIDENCE_WITH_RTL_EVIDENCE
            if rtl_evidence
            else CONFIDENCE_WITHOUT_RTL_EVIDENCE
        )
        neutral = placeholder.is_neutral
        if neutral:
            confidence = round(confidence - NEUTRAL_IDENTIFIER_PENALTY, 2)

        return Finding(
            rule_id=self.rule_id,
            category=self.category,
            severity=self.default_severity,
            confidence=confidence,
            false_positive_risk=self.false_positive_risk,
            message=(
                f"Interpolated value {placeholder.text} is not isolated "
                f"from the text around it."
            ),
            explanation=_explanation(placeholder, rtl_evidence, neutral),
            suggestion=_suggestion(placeholder, tag),
            location=Location.from_span(context.path, placeholder.span),
            element=(
                ElementRef(tag=tag, selector=context.selector_for(parent))
                if parent is not None
                else None
            ),
            snippet=context.source_map.snippet(placeholder.span),
            evidence={
                "matchedText": placeholder.text,
                "identifierWords": list(placeholder.words),
                "neutralIdentifier": neutral,
                "rtlEvidence": rtl_evidence,
                "isolatedBy": None,
                "containingElement": tag,
            },
            docs_anchor=self.docs_anchor,
        )


# ---------------------------------------------------------------- messages


def _explanation(
    placeholder: Placeholder, rtl_evidence: bool, neutral: bool
) -> str:
    text = (
        f"The direction of whatever replaces {placeholder.text} is unknown "
        f"at authoring time, so it may be left-to-right or right-to-left. "
        f"With no isolation around it the Unicode Bidirectional Algorithm "
        f"resolves the neutral characters beside it -- punctuation, "
        f"brackets, spaces -- against the direction of the substituted "
        f"value rather than the direction of the sentence, so they can move "
        f"to the wrong end of it. The defect appears only for the users "
        f"whose data runs the other way, which is why it survives review."
    )
    if rtl_evidence:
        text += (
            " This page carries right-to-left text or declares a "
            "right-to-left direction, so both directions are genuinely in "
            "play here."
        )
    else:
        text += (
            " No right-to-left text or declaration was found on this page, "
            "so the risk depends on what the value holds; the finding is "
            "reported at reduced confidence."
        )
    if neutral:
        text += (
            f" The placeholder names "
            f"{', '.join(placeholder.words)}, which often holds "
            f"direction-neutral data such as a count or an id, so "
            f"confidence is lowered again -- but the tool cannot read the "
            f"value's type and does not exempt it."
        )
    return text


def _suggestion(placeholder: Placeholder, tag: str | None) -> str:
    """The fix, chosen so it can actually be applied where the value sits."""
    if tag in NO_MARKUP_ELEMENTS:
        remedy = (
            f"<{tag}> admits no child elements, so <bdi> cannot be used "
            f"inside it. "
        )
        if tag in _DIR_ON_SELF_ELEMENTS:
            remedy += (
                f'Put dir="auto" on the <{tag}> element itself, or, where '
                f"the value is one part of a longer string, surround it "
                f"with the isolate controls U+2066 LRI (or U+2068 FSI) and "
                f"U+2069 PDI."
            )
        else:
            remedy += (
                "Surround the value with the isolate controls U+2068 FSI "
                "and U+2069 PDI, which need no markup and isolate it from "
                "the rest of the title."
            )
        return remedy
    return (
        f"Wrap the value in <bdi>: <bdi>{placeholder.text}</bdi>. "
        f'A wrapper carrying an explicit dir, including dir="auto", '
        f"isolates it as well."
    )


# --------------------------------------------------------------- isolation


def _isolates(element: Tag) -> bool:
    """True when this element forms an isolation boundary for its content.

    ``<bdi>`` isolates unconditionally -- that is the element's whole
    purpose. Any other element isolates when it carries an explicit, usable
    ``dir``: HTML's own user-agent stylesheet maps ``[dir=ltr i]``,
    ``[dir=rtl i]`` and ``[dir=auto i]`` to ``unicode-bidi: isolate``, which
    is why BD-MIX-002's specification names an explicit ``dir`` as a
    mitigation alongside ``<bdi>``.

    An **invalid** value is not a boundary: the attribute selector matches
    those three keywords only, so a browser ignores ``dir="right"`` and the
    content is not isolated (BD-DIR-003 reports the value itself). A
    **templated** value counts as one, because the tool cannot see what is
    substituted -- the same reading ``rules/direction.py`` already applies.

    ``<bdo dir="…">`` is a boundary too. It isolates its content from the
    surroundings and overrides the order *inside* itself, so the value is not
    exposed to the defect this rule reports; choosing ``<bdo>`` where
    ``<bdi>`` was meant is BD-MIX-005's finding, not this one.
    """
    if element.name == ISOLATING_ELEMENT:
        return True
    value = element.get("dir")
    if not isinstance(value, str):
        return False
    return value.strip().lower() in VALID_DIR_VALUES or is_interpolated(value)


def _isolating_ancestor(parent: Tag | None) -> Tag | None:
    """The nearest element at or above ``parent`` that isolates."""
    node: Tag | None = parent
    while isinstance(node, Tag):
        if _isolates(node):
            return node
        next_node = node.parent
        node = next_node if isinstance(next_node, Tag) else None
    return None


def _is_isolated(
    placeholder: Placeholder,
    residuals: dict[int, StrongCounts],
) -> bool:
    """True when the placeholder is isolated from the text around it.

    Two mechanisms, checked in order.

    **Isolate controls.** An open isolate in the placeholder's own text node
    is checked per offset (:func:`_enclosed_by_isolate`), so a control
    somewhere else in the node does not count.

    **A wrapper element.** The nearest ancestor that is ``<bdi>`` or carries
    an explicit ``dir`` is the candidate. It only isolates the placeholder if
    nothing else in the same isolation scope needs isolating *from* it: the
    canonical defect

    .. code-block:: html

        <p dir="rtl">أهلاً، {{ userName }}! لديك 3 رسائل.</p>

    has a wrapper carrying an explicit ``dir``, and read literally that would
    exempt the rule's own incorrect example. The ``dir`` on the ``<p>``
    isolates the paragraph from its *siblings*; it does nothing for the
    Arabic sentence sharing the paragraph with the placeholder. So the
    wrapper's whole scope is measured: every text node under it, minus the
    text of any nested descendant that isolates independently, minus every
    placeholder span. If strong directional text remains, the wrapper is
    carrying a sentence and the placeholder is not isolated.
    """
    if _enclosed_by_isolate(placeholder):
        return True

    wrapper = _isolating_ancestor(placeholder.parent)
    if wrapper is None:
        return False

    key = id(wrapper)
    residual = residuals.get(key)
    if residual is None:
        residual = _scope_residual(wrapper)
        residuals[key] = residual
    return residual.total == 0


def _scope_residual(wrapper: Tag) -> StrongCounts:
    """Strong characters left in ``wrapper``'s isolation scope.

    "Left" means: after removing every placeholder span, and after excluding
    the text of any descendant that forms an isolation boundary of its own --
    that text belongs to the nested scope, not to this one.
    """
    rtl = ltr = 0
    for text in _scope_texts(wrapper):
        counts = count_strong(without_placeholders(text))
        rtl += counts.rtl
        ltr += counts.ltr
    return StrongCounts(rtl=rtl, ltr=ltr)


def _scope_texts(wrapper: Tag) -> Iterator[str]:
    """Text nodes under ``wrapper`` that belong to its own isolation scope.

    The walk is **scoped to the subtree**, not filtered out of
    ``AnalysisContext.text_nodes()``. Filtering the document's text nodes per
    wrapper is quadratic, and a page of a thousand rows each carrying its own
    ``dir`` is exactly the shape a templated right-to-left page has: measured
    at 2000 rows, the document-wide walk did not finish in two minutes, while
    the scoped walk below runs the same page in well under a second.

    The two exclusions ``text_nodes()`` applies are reproduced here, so the
    numerator and the denominator of the comparison are the same kind of
    text: only plain strings count (a comment and the doctype are
    ``NavigableString`` subclasses, not the class itself), and text inside
    ``<script>`` or ``<style>`` is code, not page content (test plan EC-11).
    """
    for node in wrapper.find_all(string=True):
        if type(node) is not NavigableString:
            continue
        parent = node.parent if isinstance(node.parent, Tag) else None
        if _has_non_content_ancestor(node):
            continue
        if _within_nested_scope(parent, wrapper):
            continue
        yield str(node)


def _has_non_content_ancestor(node) -> bool:
    """True when the string sits inside ``<script>`` or ``<style>``."""
    return any(
        isinstance(ancestor, Tag) and ancestor.name in NON_CONTENT_ELEMENTS
        for ancestor in node.parents
    )


def _within_nested_scope(parent: Tag | None, wrapper: Tag) -> bool:
    """True when ``parent`` sits inside an isolating element below ``wrapper``.

    ``wrapper`` itself is not consulted: the walk stops there, so the
    wrapper's being a boundary does not exclude its own text.
    """
    node: Tag | None = parent
    while isinstance(node, Tag) and node is not wrapper:
        if _isolates(node):
            return True
        next_node = node.parent
        node = next_node if isinstance(next_node, Tag) else None
    return False


def _enclosed_by_isolate(placeholder: Placeholder) -> bool:
    """True when an open isolate control encloses the placeholder.

    A per-offset depth check over the placeholder's own text node: the depth
    must already be above zero where the placeholder starts, and must not
    fall back to zero before it ends. An LRI that closes before the
    placeholder, or a PDI with nothing open, therefore does not silence
    anything -- "there is a control somewhere in this node" is not the
    question the specification asks.
    """
    text = placeholder.node_text
    depth = 0
    for char in text[: placeholder.start]:
        if char in _ISOLATE_INITIATORS:
            depth += 1
        elif char == _POP_DIRECTIONAL_ISOLATE and depth:
            depth -= 1
    if depth == 0:
        return False

    for char in text[placeholder.start:placeholder.end]:
        if char in _ISOLATE_INITIATORS:
            depth += 1
        elif char == _POP_DIRECTIONAL_ISOLATE:
            depth -= 1
            if depth == 0:
                return False
    return True


def _has_rtl_ancestor(parent: Tag | None) -> bool:
    """True when the placeholder sits under an element declaring dir="rtl"."""
    node: Tag | None = parent
    while isinstance(node, Tag):
        value = node.get("dir")
        if isinstance(value, str) and value.strip().lower() == "rtl":
            return True
        next_node = node.parent
        node = next_node if isinstance(next_node, Tag) else None
    return False


register(UnisolatedInterpolation())
