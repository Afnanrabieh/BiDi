"""Finding template placeholders in page text, and placing them in the source.

BD-MIX-002 reports an interpolated value that sits in a text node without
isolation. Two things make that harder than it sounds, and both are solved
here rather than in the rule:

1. **A text node has no position.** BeautifulSoup records ``sourceline`` on
   elements and on *no string at all* -- verified in this workspace, and the
   same gap that made ``context/control_scan.py`` necessary. So a placeholder
   is placed by searching the raw source for it, through
   :meth:`~bidi_checker.sourcemap.SourceMap.find_text`.

2. **The same placeholder text appears in places the rule excludes.** Given

   .. code-block:: html

       <!-- {{ userName }} --> <p dir="rtl">مرحبا {{ userName }}</p>

   a forward search from the paragraph's line finds the occurrence inside the
   comment first. Every candidate offset is therefore checked against the
   regions :func:`~bidi_checker.context.control_scan.regions_of` lexes, and
   anything that is not :data:`RegionKind.TEXT` is skipped over.

A **monotonic cursor** ties the two together. ``text_nodes()`` yields in
document order, so the raw offsets of successive text nodes only increase; a
cursor that never moves backwards therefore gives two identical placeholders
on one line two distinct columns, with no occurrence index to maintain.

Where a placeholder cannot be mapped to the source at all -- BeautifulSoup
decodes entities, so ``{{ a &amp; b }}`` in the file is ``{{ a & b }}`` in the
tree and no literal search can find it -- it is **skipped silently**. A rule
has no channel for a diagnostic (``Rule.check`` yields findings only), and a
finding with no position would be worse than none: the precedent is
BD-DIR-003, which drops an attribute it cannot locate.

The interpolation syntaxes themselves are **not** respelled here.
``context/templating.py`` owns them, BD-DIR-003 depends on exactly that
vocabulary for its attribute exemption, and the two rules are specified
against one list. What this module adds is the two things a text node needs
and an attribute value does not: overlap merging and identifier tokenisation.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Iterator

from bs4.element import Tag

from ..sourcemap import Span
from .analysis import AnalysisContext
from .control_scan import RegionKind, regions_of
from .templating import INTERPOLATION_PATTERNS

__all__ = [
    "NEUTRAL_IDENTIFIER_WORDS",
    "Placeholder",
    "identifier_words",
    "is_neutral_identifier",
    "merged_spans",
    "placeholders_in",
    "without_placeholders",
]

# Placeholder names whose value is direction-neutral often enough to lower
# confidence -- a count, a total, an index, an id. The list is the one named
# in BD-MIX-002's limitations. Matching is by *word*, not by substring, so
# "idiom" is not read as "id"; see :func:`identifier_words`.
NEUTRAL_IDENTIFIER_WORDS = frozenset(
    {"count", "total", "num", "qty", "index", "id"}
)

# A run of identifier characters inside a placeholder. Everything else --
# braces, percent signs, dots, pipes, parentheses -- is a delimiter or an
# operator, so splitting on it costs nothing and spares this module a table
# of per-syntax delimiters.
_IDENTIFIER_RUN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# One word inside an identifier run. The three alternatives, in order:
# an acronym (``HTML`` in ``HTMLParser``, ``ID`` in ``userID``), a
# capitalised word (``Count`` in ``itemCount``), and a lower-case or numeric
# run (``item``).
_IDENTIFIER_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+")


@dataclass(frozen=True)
class Placeholder:
    """One template placeholder found in page text.

    ``text`` is what was matched (``{{ userName }}``); ``parent`` is the
    element holding the text node, which is where the isolation walk starts;
    ``node_text`` is that whole text node with ``start``/``end`` indexing
    into it, which is what the isolate-control depth check needs; ``span`` is
    the placeholder's position in the raw source.
    """

    text: str
    parent: Tag | None
    node_text: str
    start: int
    end: int
    span: Span

    @property
    def words(self) -> tuple[str, ...]:
        """The identifier words the placeholder names."""
        return identifier_words(self.text)

    @property
    def is_neutral(self) -> bool:
        """True when the placeholder names direction-neutral-looking data."""
        return is_neutral_identifier(self.text)


# ------------------------------------------------------------- identifiers


def identifier_words(text: str) -> tuple[str, ...]:
    """Split a placeholder into lower-cased identifier words.

    The normalisation, stated exactly because BD-MIX-002's confidence
    depends on it:

    1. Every run matching ``[A-Za-z_][A-Za-z0-9_]*`` is taken; everything
       else in the placeholder -- the delimiters of all seven syntaxes,
       ``.``, ``|``, ``(``, ``)``, ``[``, ``]``, whitespace -- is a separator.
    2. Each run is split at underscores.
    3. Each part is split at camel-case boundaries: an acronym run, a
       capitalised word, or a lower-case/numeric run.
    4. Every word is lower-cased.

    So ``{{ account_id }}`` gives ``("account", "id")``, ``{{ itemCount }}``
    gives ``("item", "count")``, ``{{ userID }}`` gives ``("user", "id")``,
    and ``{{ idiom }}`` gives ``("idiom",)`` -- which is why ``idiom`` is not
    mistaken for ``id``.

    The conversion letter of a printf placeholder survives as a word of its
    own (``%(name)s`` gives ``("name", "s")``), which is harmless: no single
    letter is in :data:`NEUTRAL_IDENTIFIER_WORDS`.
    """
    words: list[str] = []
    for run in _IDENTIFIER_RUN.findall(text):
        for part in run.split("_"):
            if part:
                words.extend(
                    word.lower() for word in _IDENTIFIER_WORD.findall(part)
                )
    return tuple(words)


def is_neutral_identifier(text: str) -> bool:
    """True when any identifier word names direction-neutral data."""
    return any(
        word in NEUTRAL_IDENTIFIER_WORDS for word in identifier_words(text)
    )


# ------------------------------------------------------------ span merging


def merged_spans(text: str) -> tuple[tuple[int, int], ...]:
    """Placeholder spans in ``text``, overlaps resolved, in document order.

    The shared patterns overlap by construction: the generous ``{ … }`` form
    matches *inside* the others, so ``{{ userName }}`` produces both
    ``(0, 14)`` and ``(1, 13)``, and ``{% if x %}`` produces the same span
    twice. Reported as they come, every Mustache placeholder would yield two
    findings one column apart -- which ``Finding.dedupe_key`` does not
    collapse, because the columns genuinely differ.

    So matches are sorted by start offset, longest first at equal starts, and
    any match **fully contained** in one already accepted is discarded. A
    merely overlapping match is kept: containment is the relationship the
    pattern overlap actually produces.

    Narrowing the patterns themselves is not an option. BD-DIR-003's
    attribute exemption reads the same list, and moving an Error rule's
    exemption boundary to tidy a Warning rule's output would be the wrong
    trade.
    """
    matches: list[tuple[int, int]] = []
    for pattern in INTERPOLATION_PATTERNS:
        for match in pattern.finditer(text):
            if match.end() > match.start():
                matches.append((match.start(), match.end()))

    matches.sort(key=lambda pair: (pair[0], -(pair[1] - pair[0])))
    accepted: list[tuple[int, int]] = []
    for start, end in matches:
        if any(
            kept_start <= start and end <= kept_end
            for kept_start, kept_end in accepted
        ):
            continue
        accepted.append((start, end))
    return tuple(sorted(accepted))


def without_placeholders(text: str) -> str:
    """``text`` with every placeholder span removed.

    What remains is the prose around the interpolation, which is what
    BD-MIX-002 measures when it asks whether other strong directional text
    shares the placeholder's isolation scope.
    """
    spans = merged_spans(text)
    if not spans:
        return text
    kept: list[str] = []
    cursor = 0
    for start, end in spans:
        kept.append(text[cursor:start])
        cursor = end
    kept.append(text[cursor:])
    return "".join(kept)


# ---------------------------------------------------------------- locating


def placeholders_in(context: AnalysisContext) -> Iterator[Placeholder]:
    """Every locatable placeholder in the document's page text, in order.

    Text inside ``<script>`` and ``<style>``, and text in comments, never
    appears: ``AnalysisContext.text_nodes()`` excludes both already. Attribute
    values are excluded because this walks text nodes, which is the scope
    BD-MIX-002 is specified against.
    """
    regions = regions_of(context.source)
    starts = [region.start for region in regions]
    cursor = 0

    for parent, node_text in context.text_nodes():
        for start, end in merged_spans(node_text):
            needle = node_text[start:end]
            located = _locate(context, needle, cursor, regions, starts)
            if located is None:
                # Not findable in the raw source -- entity-decoded text, or
                # markup the parser rearranged. Skipped silently; the cursor
                # stays put so later placeholders are unaffected.
                continue
            span, offset = located
            cursor = offset + len(needle)
            yield Placeholder(
                text=needle,
                parent=parent,
                node_text=node_text,
                start=start,
                end=end,
                span=span,
            )


def _locate(
    context: AnalysisContext,
    needle: str,
    cursor: int,
    regions: tuple,
    starts: list[int],
) -> tuple[Span, int] | None:
    """The first occurrence of ``needle`` at or after ``cursor`` in page text.

    Occurrences inside a comment, an attribute value, a tag, a doctype or a
    ``<script>``/``<style>`` body are skipped over rather than reported: they
    are positions this rule does not cover, and pointing at one would be a
    finding in a place the rule just excluded.
    """
    source_map = context.source_map
    search_from = cursor
    while True:
        span = source_map.find_text(needle, from_offset=search_from)
        if span is None:
            return None
        offset = source_map.offset_of(span.line, span.column)
        if _is_page_text(regions, starts, offset):
            return span, offset
        search_from = offset + 1


def _is_page_text(regions: tuple, starts: list[int], offset: int) -> bool:
    """True when ``offset`` sits in a TEXT region of the lexed source."""
    index = bisect_right(starts, offset) - 1
    if not 0 <= index < len(regions):
        return False
    region = regions[index]
    return region.contains(offset) and region.kind is RegionKind.TEXT
