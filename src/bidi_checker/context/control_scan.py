"""Locating bidirectional control characters in raw source, with context.

This is the shared scanner behind BD-UNI-001 and BD-UNI-002. Both rules need
the same three things, and neither can get them from the parse tree:

1. **Every occurrence, including the ones the parser throws away.** BD-UNI-001
   is specified to "scan the whole file including attribute values and
   comments". BeautifulSoup keeps comments as nodes but records no position
   for any string, so a comment's controls are unreachable through the tree.
2. **The source context of each occurrence.** BD-UNI-002 fires only where an
   override can make displayed text differ from the underlying text: in an
   attribute value, in the text of an ``<a>``, or in a comment. That is a
   question about *where in the markup* an offset sits.
3. **Escaped forms.** ``&#x202E;`` is invisible to a character scan of the
   decoded source but is exactly as dangerous, and BD-UNI-002's limitations
   require it to be matched.

So this module lexes the raw text into regions and reports occurrences against
them. Positions come from :class:`~bidi_checker.sourcemap.SourceMap`, so they
are the same 1-based line/column pairs every other rule reports.

Scope. The lexer answers "what kind of markup is this offset inside?" and
nothing more. It is not an HTML parser and must not become one: element
nesting is tracked only to the depth BD-UNI-002 needs (is an ``<a>`` open?),
and malformed markup degrades to :data:`RegionKind.TEXT` rather than raising.
``AnalysisContext.soup`` remains the structural authority for every other
purpose.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache

from ..sourcemap import Span
from .unicode_bidi import EMBEDDING_CONTROLS, ISOLATE_CONTROLS, bidi_class

__all__ = [
    "LEGACY_CONTROLS",
    "OVERRIDE_CONTROLS",
    "RAW_TEXT_ELEMENTS",
    "ControlForm",
    "Occurrence",
    "Region",
    "RegionKind",
    "control_abbreviation",
    "control_name",
    "has_balanced_controls",
    "regions_of",
    "scan_controls",
]

# The five codepoints BD-UNI-001 reports: the legacy embedding and override
# controls. Identical to EMBEDDING_CONTROLS, aliased because the rule's
# specification names them as a set in their own right.
LEGACY_CONTROLS = EMBEDDING_CONTROLS

# The two BD-UNI-002 escalates. An *override* forces character order, which is
# what makes displayed text diverge from the underlying bytes; an *embedding*
# only nests a run and cannot spoof.
OVERRIDE_CONTROLS = frozenset(
    {
        "\u202d",  # LEFT-TO-RIGHT OVERRIDE
        "\u202e",  # RIGHT-TO-LEFT OVERRIDE
    }
)

# Elements whose content is raw text: a "<" inside them starts no tag. Lexing
# them as markup would mis-read a comparison in a script as an element.
RAW_TEXT_ELEMENTS = frozenset({"script", "style"})

# Isolate initiators pair with PDI; embedding and override initiators pair
# with PDF. The two nest independently (BD-UNI-003's specification says so),
# so :func:`has_balanced_controls` keeps separate depths. Both sets are
# derived from the vocabularies in unicode_bidi rather than respelled here.
_ISOLATE_TERMINATOR = "\u2069"  # POP DIRECTIONAL ISOLATE
_EMBEDDING_TERMINATOR = "\u202c"  # POP DIRECTIONAL FORMATTING
_ISOLATE_INITIATORS = ISOLATE_CONTROLS - {_ISOLATE_TERMINATOR}
_EMBEDDING_INITIATORS = EMBEDDING_CONTROLS - {_EMBEDDING_TERMINATOR}


class RegionKind(str, Enum):
    """What kind of markup a stretch of source is.

    Only the distinctions BD-UNI-002 draws are modelled. ``TEXT`` is the
    fallback for anything else, including malformed markup.
    """

    TEXT = "text"
    COMMENT = "comment"
    ATTRIBUTE_VALUE = "attribute-value"
    TAG = "tag"
    DOCTYPE = "doctype"
    RAW_TEXT = "raw-text"


class ControlForm(str, Enum):
    """How a control character is written in the source.

    The distinction matters because BD-UNI-001 is specified against the
    decoded codepoints only, while BD-UNI-002's limitations require the
    escaped forms to be matched as well.
    """

    LITERAL = "literal"
    HTML_ENTITY = "html-entity"
    CSS_ESCAPE = "css-escape"


@dataclass(frozen=True)
class Region:
    """One lexed stretch of source, as a half-open offset range.

    ``element`` is the tag name the region belongs to, where that is
    meaningful: the element being opened for :data:`RegionKind.TAG` and
    :data:`RegionKind.ATTRIBUTE_VALUE`, and the containing element for
    :data:`RegionKind.RAW_TEXT`. ``attribute`` is set only on an attribute
    value. ``open_elements`` is the tag-name stack at this point, innermost
    last, which is how "inside the text of an ``<a>``" is answered.
    """

    kind: RegionKind
    start: int
    end: int
    element: str | None = None
    attribute: str | None = None
    open_elements: tuple[str, ...] = ()

    def contains(self, offset: int) -> bool:
        return self.start <= offset < self.end

    def is_inside(self, element: str) -> bool:
        """True when ``element`` is an open ancestor of this region."""
        return element in self.open_elements


@dataclass(frozen=True)
class Occurrence:
    """One bidirectional control character found in the source.

    ``char`` is the decoded control. ``span`` covers what was actually
    written, so for an escaped form it is the whole ``&#x202E;``, which is
    what a reader needs to see underlined in the snippet.
    """

    char: str
    form: ControlForm
    span: Span
    region: Region

    @property
    def name(self) -> str:
        """The Unicode name, e.g. ``RIGHT-TO-LEFT OVERRIDE``."""
        return control_name(self.char)

    @property
    def abbreviation(self) -> str:
        """The short bidi-class form, e.g. ``RLO``."""
        return control_abbreviation(self.char)

    @property
    def codepoint(self) -> str:
        """The ``U+202E`` form."""
        return f"U+{ord(self.char):04X}"

    @property
    def is_escaped(self) -> bool:
        return self.form is not ControlForm.LITERAL


def control_name(char: str) -> str:
    """The Unicode name of a control character."""
    return unicodedata.name(char, f"U+{ord(char):04X}")


def control_abbreviation(char: str) -> str:
    """The conventional abbreviation, taken from the bidi class.

    For U+202A--U+202E the Unicode bidirectional class *is* the abbreviation
    (``LRE``, ``RLE``, ``PDF``, ``LRO``, ``RLO``), verified against the
    Unicode 16.0.0 data in this workspace, so there is no table to maintain.
    """
    return bidi_class(char) or f"U+{ord(char):04X}"


# ------------------------------------------------------------------ lexing

# <!-- ... --> ; DOTALL because a comment may wrap lines, non-greedy so two
# comments on one line stay separate.
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
# <!DOCTYPE html> and friends.
_DOCTYPE = re.compile(r"<![^->][^>]*>?", re.DOTALL)
# An opening or closing tag name: <a, </a, <my-element.
_TAG_START = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9:_.-]*)")
# One attribute inside a tag: name, optional = value, value optionally quoted.
_ATTRIBUTE = re.compile(
    r"""(?P<name>[^\s=/>"'][^\s=/>]*)      # attribute name
        (?:\s*=\s*                         # optional value
            (?P<value>"[^"]*"|'[^']*'|[^\s>]+)
        )?""",
    re.VERBOSE,
)
# Elements that never have a closing tag, so they must not be pushed onto the
# open-element stack. Only the ones that can legally appear in a body.
_VOID_ELEMENTS = frozenset(
    {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }
)


@lru_cache(maxsize=4)
def regions_of(text: str) -> tuple[Region, ...]:
    """Lex ``text`` into contiguous regions covering every offset.

    The regions tile the whole string in order, so a binary search over their
    starts answers "what is at this offset?". Unterminated constructs run to
    the end of the input rather than raising, because NFR-03 requires that
    no input crashes the analyser.

    The result is cached on the source text. BD-UNI-001 and BD-UNI-002 are
    separate rule objects that each receive only an ``AnalysisContext``, with
    no shared scratch space, so without this they would lex every file twice
    -- measurably, about 20% of the analysis time for a 500 KB page. Caching
    is safe because the function is pure and returns frozen dataclasses in an
    immutable tuple. The bound is small on purpose: the whole benefit comes
    from consecutive rules reading one file, not from remembering a corpus.
    """
    regions: list[Region] = []
    stack: list[str] = []
    position = 0
    length = len(text)

    while position < length:
        next_lt = text.find("<", position)
        if next_lt == -1:
            _append(regions, RegionKind.TEXT, position, length, stack)
            break
        if next_lt > position:
            _append(regions, RegionKind.TEXT, position, next_lt, stack)
            position = next_lt

        comment = _COMMENT.match(text, position)
        if comment is not None:
            _append(
                regions, RegionKind.COMMENT, position, comment.end(), stack
            )
            position = comment.end()
            continue

        tag = _TAG_START.match(text, position)
        if tag is None:
            doctype = _DOCTYPE.match(text, position)
            if doctype is not None and doctype.end() > position:
                kind = RegionKind.DOCTYPE
                _append(regions, kind, position, doctype.end(), stack)
                position = doctype.end()
                continue
            # A bare "<" that starts nothing: ordinary text.
            _append(regions, RegionKind.TEXT, position, next_lt + 1, stack)
            position = next_lt + 1
            continue

        closing = tag.group(1) == "/"
        name = tag.group(2).lower()
        end = _tag_end(text, position)
        _lex_tag(regions, text, position, end, name, stack, closing)

        if closing:
            _pop(stack, name)
            position = end
            continue

        self_closing = text[max(end - 2, position):end].startswith("/")
        if not self_closing and name not in _VOID_ELEMENTS:
            stack.append(name)
            if name in RAW_TEXT_ELEMENTS:
                position = _lex_raw_text(regions, text, end, name, stack)
                continue
        position = end

    if not regions:
        regions.append(Region(RegionKind.TEXT, 0, length))
    return tuple(regions)


def _append(
    regions: list[Region],
    kind: RegionKind,
    start: int,
    end: int,
    stack: list[str],
    element: str | None = None,
    attribute: str | None = None,
) -> None:
    if end <= start:
        return
    regions.append(
        Region(
            kind=kind,
            start=start,
            end=end,
            element=element,
            attribute=attribute,
            open_elements=tuple(stack),
        )
    )


def _pop(stack: list[str], name: str) -> None:
    """Close ``name``, discarding anything left unclosed inside it."""
    if name not in stack:
        return
    while stack:
        if stack.pop() == name:
            return


def _tag_end(text: str, start: int) -> int:
    """Offset just past the ``>`` closing the tag at ``start``.

    Mirrors :meth:`bidi_checker.sourcemap.SourceMap._tag_end`: a ``>`` inside
    a quoted attribute value does not end the tag. Duplicated rather than
    shared because that method is private to a class built around a different
    index, and importing it would couple the lexer to it for four lines.
    """
    i = start + 1
    quote = ""
    while i < len(text):
        char = text[i]
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == ">":
            return i + 1
        i += 1
    return len(text)


def _lex_tag(
    regions: list[Region],
    text: str,
    start: int,
    end: int,
    name: str,
    stack: list[str],
    closing: bool,
) -> None:
    """Emit the TAG region and an ATTRIBUTE_VALUE region per quoted value."""
    if closing:
        _append(regions, RegionKind.TAG, start, end, stack, element=name)
        return

    # Attributes begin after "<name".
    cursor = start + 1 + len(name)
    inner_end = end - 1 if text[end - 1:end] == ">" else end
    # The element being opened is not yet on the stack, but an attribute of
    # <a href="..."> is "inside an <a>" for reporting purposes.
    attr_stack = [*stack, name]
    emitted = start

    for match in _ATTRIBUTE.finditer(text, cursor, inner_end):
        value = match.group("value")
        if value is None:
            continue
        quoted = value[:1] in ("\"", "'")
        value_start = match.start("value") + (1 if quoted else 0)
        value_end = match.end("value") - (1 if quoted else 0)
        if value_end <= value_start:
            continue
        _append(
            regions, RegionKind.TAG, emitted, value_start, stack, element=name
        )
        _append(
            regions,
            RegionKind.ATTRIBUTE_VALUE,
            value_start,
            value_end,
            attr_stack,
            element=name,
            attribute=match.group("name").lower(),
        )
        emitted = value_end

    _append(regions, RegionKind.TAG, emitted, end, stack, element=name)


def _lex_raw_text(
    regions: list[Region],
    text: str,
    start: int,
    name: str,
    stack: list[str],
) -> int:
    """Consume a <script>/<style> body, which contains no markup."""
    closer = re.compile(r"</" + re.escape(name) + r"\s*>", re.IGNORECASE)
    match = closer.search(text, start)
    body_end = match.start() if match else len(text)
    _append(regions, RegionKind.RAW_TEXT, start, body_end, stack, element=name)
    if match is None:
        return len(text)
    _append(
        regions, RegionKind.TAG, match.start(), match.end(), stack,
        element=name,
    )
    _pop(stack, name)
    return match.end()


# --------------------------------------------------------------- scanning

# &#x202E; / &#X202E; / &#8238; -- the escaped forms BD-UNI-002 must match.
_HTML_ENTITY = re.compile(r"&#(?:[xX](?P<hex>[0-9a-fA-F]+)|(?P<dec>\d+));")
# A CSS escape: backslash, 1-6 hex digits, optional single trailing space.
_CSS_ESCAPE = re.compile(r"\\(?P<hex>[0-9a-fA-F]{1,6})[ \t\n\r\f]?")


def scan_controls(
    text: str,
    wanted: frozenset[str],
    source_map,
    *,
    include_escaped: bool = False,
    regions: tuple[Region, ...] | None = None,
) -> tuple[Occurrence, ...]:
    """Find every occurrence of ``wanted`` in ``text``, in document order.

    ``wanted`` is a set of control characters. With ``include_escaped`` the
    scan also reports ``&#x202E;``-style HTML entities anywhere, and CSS
    ``\\202e`` escapes inside a ``<style>`` body or a ``style`` attribute.
    ``source_map`` supplies positions and must index exactly ``text``.

    Pass ``regions`` to reuse one lex of the same text across both rules.
    """
    if regions is None:
        regions = regions_of(text)
    starts = [region.start for region in regions]
    found: list[tuple[int, Occurrence]] = [
        (
            offset,
            _occurrence(
                char, ControlForm.LITERAL, offset, offset + 1,
                text, source_map, regions, starts,
            ),
        )
        for offset, char in enumerate(text)
        if char in wanted
    ]

    if include_escaped:
        found.extend(_escaped(text, wanted, source_map, regions, starts))
        found.sort(key=lambda pair: pair[0])
    return tuple(occurrence for _, occurrence in found)


def _escaped(
    text: str,
    wanted: frozenset[str],
    source_map,
    regions: tuple[Region, ...],
    starts: list[int],
) -> list[tuple[int, Occurrence]]:
    """HTML entity and CSS escape occurrences of ``wanted``."""
    found: list[tuple[int, Occurrence]] = []

    for match in _HTML_ENTITY.finditer(text):
        hex_digits = match.group("hex")
        digits = hex_digits or match.group("dec")
        char = _char_of(digits, 16 if hex_digits else 10)
        if char is None or char not in wanted:
            continue
        found.append(
            (
                match.start(),
                _occurrence(
                    char, ControlForm.HTML_ENTITY, match.start(), match.end(),
                    text, source_map, regions, starts,
                ),
            )
        )

    for match in _CSS_ESCAPE.finditer(text):
        char = _char_of(match.group("hex"), 16)
        if char is None or char not in wanted:
            continue
        if not _is_css(_region_at(regions, starts, match.start())):
            continue
        found.append(
            (
                match.start(),
                _occurrence(
                    char, ControlForm.CSS_ESCAPE, match.start(), match.end(),
                    text, source_map, regions, starts,
                ),
            )
        )
    return found


def _is_css(region: Region) -> bool:
    """True where a backslash escape is a CSS escape rather than a character.

    Only two places in an HTML file hold CSS: the body of a ``<style>``
    element and a ``style`` attribute. A backslash anywhere else is literal
    text, so reading it as an escape would invent findings.
    """
    if region.kind is RegionKind.RAW_TEXT:
        return region.element == "style"
    if region.kind is RegionKind.ATTRIBUTE_VALUE:
        return region.attribute == "style"
    return False


def _char_of(digits: str, base: int) -> str | None:
    """Decode a numeric escape, or None when it is not a valid codepoint."""
    try:
        value = int(digits, base)
    except ValueError:  # pragma: no cover - the regex admits only digits
        return None
    return chr(value) if 0 <= value <= 0x10FFFF else None


def _occurrence(
    char: str,
    form: ControlForm,
    start: int,
    end: int,
    text: str,
    source_map,
    regions: tuple[Region, ...],
    starts: list[int],
) -> Occurrence:
    line, column = source_map.position_of(start)
    end_line, end_column = source_map.position_of(max(end - 1, start))
    return Occurrence(
        char=char,
        form=form,
        span=Span(line, column, end_line, end_column, text[start:end]),
        region=_region_at(regions, starts, start),
    )


def _region_at(
    regions: tuple[Region, ...], starts: list[int], offset: int
) -> Region:
    """The region holding ``offset``; TEXT when none does.

    The regions tile the text in ascending order, so the candidate is the
    last one starting at or before ``offset``.
    """
    index = bisect_right(starts, offset) - 1
    if 0 <= index < len(regions) and regions[index].contains(offset):
        return regions[index]
    return Region(RegionKind.TEXT, offset, offset + 1)


# ---------------------------------------------------------------- balance


def has_balanced_controls(text: str) -> bool:
    """True when ``text`` uses bidi controls, and uses them in balanced form.

    This answers the final clause of BD-UNI-002's detection logic, "or
    anywhere in a file with no other balanced bidi controls". A file whose
    controls all pair up is using them deliberately, so an override in it is
    judged by position alone; a file holding a lone, unterminated override is
    suspicious wherever that override sits.

    Balanced means: at least one initiator/terminator pair matched, no
    initiator left open, and no terminator seen with nothing open. Isolates
    and embeddings are counted separately because they nest independently.
    """
    isolate_depth = 0
    embedding_depth = 0
    pairs = 0

    for char in text:
        if char in _ISOLATE_INITIATORS:
            isolate_depth += 1
        elif char == _ISOLATE_TERMINATOR:
            if isolate_depth == 0:
                return False
            isolate_depth -= 1
            pairs += 1
        elif char in _EMBEDDING_INITIATORS:
            embedding_depth += 1
        elif char == _EMBEDDING_TERMINATOR:
            if embedding_depth == 0:
                return False
            embedding_depth -= 1
            pairs += 1

    if isolate_depth or embedding_depth:
        return False
    return pairs > 0
