"""Candidate measures of "is this document predominantly right-to-left?".

BD-DIR-001 asks one quantitative question -- is the undirected text of the
page predominantly right-to-left? -- and the production rule answers it by
counting *characters*. This module implements that measure and four
alternatives behind one interface so they can be scored against the same
labelled corpus.

Every approach shares the production rule's gating exactly: the same root
checks, the same CSS check, the same exclusion of text that declares its own
direction, and the same absolute floor ``MIN_STRONG_RTL``. Only the unit of
measurement and the threshold differ. That is deliberate -- an experiment
that also changed the gating could not attribute a difference in outcome to
the measure under test.

The gating is reused by importing the production helpers, including the
private ``_has_declared_direction``. Re-implementing it here would let the
experiment and the rule drift apart, which would make every number below
describe something other than the rule it is about.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from bs4.element import Tag

from bidi_checker.context.analysis import AnalysisContext
from bidi_checker.context.inline_css import declares_root_direction
from bidi_checker.context.unicode_bidi import (
    BIDI_CONTROLS,
    STRONG_LTR_CLASSES,
    STRONG_RTL_CLASSES,
    bidi_class,
    count_strong,
)
from bidi_checker.rules.direction import (
    MIN_RTL_SHARE,
    MIN_STRONG_RTL,
    _has_declared_direction,
)

__all__ = [
    "APPROACHES",
    "Approach",
    "Decision",
    "Segment",
    "Weights",
    "by_key",
    "decide",
    "undirected_segments",
]

# Elements that start a new line box, so text inside two of them is two
# visually separate pieces of content. Used only by the block-weighted
# approaches. ``title`` is included because it is page content for this rule
# even though it is not rendered in the document flow.
BLOCK_ELEMENTS = frozenset(
    {
        "address", "article", "aside", "blockquote", "body", "button",
        "caption", "dd", "details", "dialog", "div", "dl", "dt",
        "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2",
        "h3", "h4", "h5", "h6", "header", "hgroup", "html", "label",
        "legend", "li", "main", "nav", "ol", "option", "p", "pre",
        "section", "summary", "table", "td", "th", "title", "tr", "ul",
    }
)


@dataclass(frozen=True)
class Segment:
    """One undirected text node, with the element that holds it."""

    parent: Tag | None
    text: str


@dataclass(frozen=True)
class Weights:
    """How much evidence each direction gathered, in an approach's own unit."""

    rtl: float = 0.0
    ltr: float = 0.0

    @property
    def total(self) -> float:
        return self.rtl + self.ltr

    @property
    def share(self) -> float:
        return self.rtl / self.total if self.total else 0.0


# Why an approach produced no finding. Only ``scored`` means the measure was
# consulted at all; the rest are the shared gates, identical for every
# approach, and they are what keeps the comparison honest.
GATE_NO_ROOT = "no-root-element"
GATE_ROOT_HAS_DIR = "root-has-dir"
GATE_CSS_ROOT = "css-declares-root-direction"
GATE_BELOW_FLOOR = "below-minimum-strong-rtl"
GATE_SCORED = "scored"


@dataclass(frozen=True)
class Decision:
    """What one approach concluded about one page."""

    reported: bool
    weights: Weights
    strong_rtl_chars: int
    strong_ltr_chars: int
    gate: str

    @property
    def share(self) -> float:
        return self.weights.share


@dataclass(frozen=True)
class Approach:
    """One candidate measure, ready to be scored."""

    key: str
    name: str
    unit: str
    threshold: float
    scorer: Callable[[Sequence[Segment]], Weights]
    summary: str


# --------------------------------------------------------------- the gates


def undirected_segments(context: AnalysisContext) -> list[Segment] | None:
    """The text BD-DIR-001 would weigh, or ``None`` if a gate stops the rule.

    ``None`` is returned for the three structural gates -- no root element, a
    ``dir`` already on the root, a CSS ``direction`` on the root -- because
    none of them involves the measure under test.
    """
    root = context.soup.find("html")
    if not isinstance(root, Tag):
        return None
    if "dir" in root.attrs:
        return None
    if declares_root_direction(context.soup):
        return None
    return [
        Segment(parent, text)
        for parent, text in context.text_nodes()
        if parent is None or not _has_declared_direction(parent)
    ]


def _gate_reason(context: AnalysisContext) -> str:
    """Which structural gate stopped the rule. Call only when one did."""
    root = context.soup.find("html")
    if not isinstance(root, Tag):
        return GATE_NO_ROOT
    if "dir" in root.attrs:
        return GATE_ROOT_HAS_DIR
    return GATE_CSS_ROOT


def decide(approach: Approach, context: AnalysisContext) -> Decision:
    """Run one approach over one parsed page."""
    segments = undirected_segments(context)
    if segments is None:
        return Decision(
            reported=False,
            weights=Weights(),
            strong_rtl_chars=0,
            strong_ltr_chars=0,
            gate=_gate_reason(context),
        )

    chars = _character_weights(segments)
    weights = approach.scorer(segments)
    if chars.rtl < MIN_STRONG_RTL:
        return Decision(
            reported=False,
            weights=weights,
            strong_rtl_chars=int(chars.rtl),
            strong_ltr_chars=int(chars.ltr),
            gate=GATE_BELOW_FLOOR,
        )
    return Decision(
        reported=weights.share > approach.threshold,
        weights=weights,
        strong_rtl_chars=int(chars.rtl),
        strong_ltr_chars=int(chars.ltr),
        gate=GATE_SCORED,
    )


# ------------------------------------------------------------- the measures


def _character_weights(segments: Sequence[Segment]) -> Weights:
    """Approaches 1 and 2: one vote per visible strong character."""
    rtl = ltr = 0
    for segment in segments:
        counts = count_strong(segment.text)
        rtl += counts.rtl
        ltr += counts.ltr
    return Weights(rtl=rtl, ltr=ltr)


def _word_weights(segments: Sequence[Segment]) -> Weights:
    """Approach 3: one vote per whitespace-delimited word.

    A word is right-to-left when more of its strong characters are
    right-to-left than left-to-right. A word with no strong characters at all
    -- ``15``, ``+972`` -- votes for neither, and neither does a word with an
    exact tie, which is almost always an accidental concatenation.
    """
    rtl = ltr = 0
    for segment in segments:
        for word in segment.text.split():
            counts = count_strong(word)
            if counts.rtl > counts.ltr:
                rtl += 1
            elif counts.ltr > counts.rtl:
                ltr += 1
    return Weights(rtl=rtl, ltr=ltr)


def _run_weights(segments: Sequence[Segment]) -> Weights:
    """Approach 4: one vote per directional run.

    A run is a maximal stretch of same-direction strong text. Neutral and
    weak characters -- spaces, punctuation, digits -- do not end a run, so
    ``Google Maps, WhatsApp`` is one left-to-right run rather than three. A
    text-node boundary does end a run, because two text nodes are two pieces
    of content.
    """
    rtl = ltr = 0
    for segment in segments:
        current: str | None = None
        for char in segment.text:
            if char in BIDI_CONTROLS:
                continue
            cls = bidi_class(char)
            if cls in STRONG_RTL_CLASSES:
                direction = "rtl"
            elif cls in STRONG_LTR_CLASSES:
                direction = "ltr"
            else:
                continue
            if direction != current:
                if direction == "rtl":
                    rtl += 1
                else:
                    ltr += 1
                current = direction
    return Weights(rtl=rtl, ltr=ltr)


def _nearest_block(parent: Tag | None) -> Tag | None:
    """The innermost block-level ancestor of a text node, or ``None``."""
    node: Tag | None = parent
    while isinstance(node, Tag):
        if node.name in BLOCK_ELEMENTS:
            return node
        following = node.parent
        node = following if isinstance(following, Tag) else None
    return None


def _group_by_block(
    segments: Sequence[Segment],
) -> list[Weights]:
    """Character counts per block-level element, in document order."""
    order: list[int] = []
    totals: dict[int, list[int]] = {}
    for segment in segments:
        counts = count_strong(segment.text)
        if not counts.total:
            continue
        block = _nearest_block(segment.parent)
        key = id(block) if block is not None else 0
        if key not in totals:
            totals[key] = [0, 0]
            order.append(key)
        totals[key][0] += counts.rtl
        totals[key][1] += counts.ltr
    return [Weights(rtl=totals[key][0], ltr=totals[key][1]) for key in order]


def _block_majority_weights(segments: Sequence[Segment]) -> Weights:
    """Approach 5: one vote per block element, decided by its own majority.

    Every paragraph, heading and list item counts once, whatever its length,
    so a long English paragraph cannot outvote three short Arabic ones. A
    block whose strong characters tie votes for neither.
    """
    rtl = ltr = 0
    for block in _group_by_block(segments):
        if block.rtl > block.ltr:
            rtl += 1
        elif block.ltr > block.rtl:
            ltr += 1
    return Weights(rtl=rtl, ltr=ltr)


def _block_first_strong_weights(segments: Sequence[Segment]) -> Weights:
    """Variant of approach 5: one vote per block, decided by its first letter.

    This is what ``dir="auto"`` does to a single element, applied per block:
    the first strong character of a block decides that block's direction. It
    is included because it is the browser's own answer to the same question,
    and because it behaves very differently from the majority variant on
    blocks that open in one script and continue in another.
    """
    rtl = ltr = 0
    for direction in _first_strong_per_block(segments):
        if direction == "rtl":
            rtl += 1
        elif direction == "ltr":
            ltr += 1
    return Weights(rtl=rtl, ltr=ltr)


def _first_strong_per_block(segments: Sequence[Segment]) -> list[str]:
    """The direction of each block's first strong character."""
    order: list[int] = []
    decided: dict[int, str] = {}
    for segment in segments:
        block = _nearest_block(segment.parent)
        key = id(block) if block is not None else 0
        if key not in decided:
            decided[key] = ""
            order.append(key)
        if decided[key]:
            continue
        for char in segment.text:
            if char in BIDI_CONTROLS:
                continue
            cls = bidi_class(char)
            if cls in STRONG_RTL_CLASSES:
                decided[key] = "rtl"
                break
            if cls in STRONG_LTR_CLASSES:
                decided[key] = "ltr"
                break
    return [decided[key] for key in order]


# ------------------------------------------------------------- the registry

APPROACHES: tuple[Approach, ...] = (
    Approach(
        key="A1-chars-0.50",
        name="Character share (production)",
        unit="strong characters",
        threshold=MIN_RTL_SHARE,
        scorer=_character_weights,
        summary="One vote per strong character; report above a 0.50 share.",
    ),
    Approach(
        key="A2-chars-0.30",
        name="Character share, threshold 0.30",
        unit="strong characters",
        threshold=0.30,
        scorer=_character_weights,
        summary="Approach 1 with the share threshold lowered to 0.30.",
    ),
    Approach(
        key="A3-words-0.50",
        name="Word share",
        unit="words",
        threshold=MIN_RTL_SHARE,
        scorer=_word_weights,
        summary="One vote per word, by that word's own character majority.",
    ),
    Approach(
        key="A4-runs-0.50",
        name="Text-run share",
        unit="directional runs",
        threshold=MIN_RTL_SHARE,
        scorer=_run_weights,
        summary="One vote per maximal same-direction run of strong text.",
    ),
    Approach(
        key="A5-blocks-0.50",
        name="Block share (block majority)",
        unit="block elements",
        threshold=MIN_RTL_SHARE,
        scorer=_block_majority_weights,
        summary="One vote per block element, by that block's own majority.",
    ),
    Approach(
        key="A5b-blocks-first-0.50",
        name="Block share (first strong per block)",
        unit="block elements",
        threshold=MIN_RTL_SHARE,
        scorer=_block_first_strong_weights,
        summary="One vote per block element, by its first strong character.",
    ),
)


def by_key(key: str) -> Approach:
    """Look one approach up by its key."""
    for approach in APPROACHES:
        if approach.key == key:
            return approach
    raise KeyError(key)
