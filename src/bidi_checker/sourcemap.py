"""Map parsed HTML elements back to positions in the original source.

Why this module exists
----------------------
BeautifulSoup gives an element's ``sourceline`` and ``sourcepos``, but:

* ``sourcepos`` means different things per backend -- ``html.parser``
  reports the offset of the tag's opening ``<``, while ``html5lib``
  reports the offset of its closing ``>``. Both are verified in
  ``tests/test_parser_backends.py``.
* Neither backend reports *attribute* positions at all, and findings
  such as BD-DIR-002 must point at the ``dir`` attribute itself.
* BeautifulSoup normalises markup, so an element's serialised form does not
  necessarily match the bytes in the file.

So positions are recovered from the raw source text instead, using the
element's line only as a starting point. See docs/ARCHITECTURE.md 4.2.

Conventions
-----------
Lines and columns are **1-based**, counted in **characters** (not
bytes), which matches tinycss2 and ordinary editor behaviour.
``Span.end_column`` is **inclusive**: the column of the last character.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

__all__ = ["Span", "Attribute", "SourceMap"]

# Characters that terminate an attribute name.
_NAME_STOP = frozenset('=/>"\'')
_QUOTES = frozenset("\"'")


@dataclass(frozen=True)
class Span:
    """A region of source text.

    Columns are 1-based and ``end_column`` is inclusive.
    """

    line: int
    column: int
    end_line: int
    end_column: int
    text: str

    @property
    def is_single_line(self) -> bool:
        return self.line == self.end_line


@dataclass(frozen=True)
class Attribute:
    """One attribute of a tag, with the spans a finding may want to point at.

    ``full`` covers ``dir="ltr"``, ``name`` covers ``dir``, and ``value``
    covers ``ltr`` without its quotes. ``value`` is ``None`` for a
    valueless attribute such as ``disabled``.
    """

    name: str
    full: Span
    name_span: Span
    value: Span | None


class SourceMap:
    """Locate tags and attributes in a source string by line and column."""

    def __init__(self, text: str, filename: str | None = None) -> None:
        self.text = text
        self.filename = filename
        # Absolute offset at which each line begins. Index 0 is line 1.
        starts = [0]
        for i, ch in enumerate(text):
            if ch == "\n":
                starts.append(i + 1)
        self._line_starts = starts

    # ---------------------------------------------------------------- basics

    @property
    def line_count(self) -> int:
        return len(self._line_starts)

    def line_text(self, line: int) -> str:
        """Return one line, without its trailing newline."""
        if not 1 <= line <= self.line_count:
            raise IndexError(
                f"line {line} out of range 1..{self.line_count}"
            )
        start = self._line_starts[line - 1]
        if line < self.line_count:
            end = self._line_starts[line] - 1
        else:
            end = len(self.text)
        return self.text[start:end].rstrip("\r")

    def offset_of(self, line: int, column: int) -> int:
        """Convert a 1-based (line, column) to an absolute offset."""
        return self._line_starts[line - 1] + (column - 1)

    def position_of(self, offset: int) -> tuple[int, int]:
        """Convert an absolute offset to a 1-based (line, column)."""
        line = bisect_right(self._line_starts, offset)
        return line, offset - self._line_starts[line - 1] + 1

    def _span(self, start: int, end: int) -> Span:
        """Build a Span from a half-open offset range [start, end)."""
        line, column = self.position_of(start)
        end_line, end_column = self.position_of(max(end - 1, start))
        return Span(line, column, end_line, end_column, self.text[start:end])

    # ------------------------------------------------------------------ tags

    def find_tag(
        self, tag_name: str, from_line: int = 1, occurrence: int = 0
    ) -> Span | None:
        """Find an opening tag ``<tag_name ...>`` at or after ``from_line``.

        The span covers the whole opening tag, which may span lines.

        ``occurrence`` selects among several tags of the same name: 0 is the
        first at or after ``from_line``, 1 the next, and so on. A line can
        hold more than one tag of a name, and the backends report only a
        line, so the caller supplies the index -- see
        :meth:`bidi_checker.context.analysis.AnalysisContext.tag_span`.
        """
        needle = "<" + tag_name.lower()
        pos = self._line_starts[from_line - 1]
        lowered = self.text.lower()
        remaining = occurrence
        while True:
            start = lowered.find(needle, pos)
            if start == -1:
                return None
            after = start + len(needle)
            # Reject a prefix match such as <h1 when looking for <h.
            if after < len(self.text) and (
                self.text[after].isalnum() or self.text[after] in "-_:"
            ):
                pos = after
                continue
            end = self._tag_end(start)
            if remaining == 0:
                return self._span(start, end)
            remaining -= 1
            pos = after

    def _tag_end(self, start: int) -> int:
        """Return the offset just past the ``>`` closing the tag at ``start``.

        Quoted attribute values are skipped, so a ``>`` inside a value does not
        end the tag.
        """
        i = start + 1
        quote = ""
        n = len(self.text)
        while i < n:
            ch = self.text[i]
            if quote:
                if ch == quote:
                    quote = ""
            elif ch in _QUOTES:
                quote = ch
            elif ch == ">":
                return i + 1
            i += 1
        return n  # Unterminated tag: treat the rest of the file as the tag.

    def find_text(self, needle: str, *, from_offset: int = 0) -> Span | None:
        """Locate a literal string in the source at or after ``from_offset``.

        Offset-based rather than line-based on purpose. The parser backends
        record ``sourceline`` on elements but on **no string at all**, so a
        text node has no position of its own and the only way to place one is
        to search the raw text for it. A caller walking text nodes in document
        order therefore owns a monotonic cursor and passes it here, which is
        what keeps two identical placeholders on one line apart.

        This method knows nothing about markup: an occurrence inside a
        comment, an attribute value or a ``<script>`` body is as findable as
        one in page text. Filtering those out is the caller's job, through
        :func:`bidi_checker.context.control_scan.regions_of` -- see
        ``context/interpolation.py``. Keeping the two separate is what stops
        ``SourceMap`` growing a second opinion about HTML structure.
        """
        if not needle:
            return None
        index = self.text.find(needle, max(from_offset, 0))
        if index == -1:
            return None
        return self._span(index, index + len(needle))

    # ------------------------------------------------------------ attributes

    def attributes(self, tag_span: Span) -> list[Attribute]:
        """Parse the attributes of an opening tag located by span."""
        start = self.offset_of(tag_span.line, tag_span.column)
        end = start + len(tag_span.text)
        # Skip "<" and the tag name.
        i = start + 1
        while i < end and not self.text[i].isspace():
            if self.text[i] in "/>":
                break
            i += 1

        found: list[Attribute] = []
        while i < end:
            ch = self.text[i]
            if ch.isspace() or ch == "/":
                i += 1
                continue
            if ch == ">":
                break

            name_start = i
            while i < end and not self.text[i].isspace():
                if self.text[i] in _NAME_STOP:
                    break
                i += 1
            name_end = i
            if name_end == name_start:  # Stray character; do not loop forever.
                i += 1
                continue

            value_span: Span | None = None
            full_end = name_end

            j = i
            while j < end and self.text[j].isspace():
                j += 1
            if j < end and self.text[j] == "=":
                j += 1
                while j < end and self.text[j].isspace():
                    j += 1
                if j < end and self.text[j] in _QUOTES:
                    quote = self.text[j]
                    value_start = j + 1
                    close = self.text.find(quote, value_start)
                    if close == -1 or close >= end:
                        close = end - 1
                    value_span = self._span(value_start, close)
                    full_end = close + 1
                    i = full_end
                else:  # Unquoted value.
                    value_start = j
                    while j < end and not self.text[j].isspace():
                        if self.text[j] == ">":
                            break
                        j += 1
                    value_span = self._span(value_start, j)
                    full_end = j
                    i = j
            else:
                i = name_end

            found.append(
                Attribute(
                    name=self.text[name_start:name_end].lower(),
                    full=self._span(name_start, full_end),
                    name_span=self._span(name_start, name_end),
                    value=value_span,
                )
            )
        return found

    def find_attribute(
        self,
        tag_name: str,
        attr_name: str,
        from_line: int = 1,
        occurrence: int = 0,
    ) -> Attribute | None:
        """Locate an attribute of a matching ``tag_name``.

        ``occurrence`` is passed through to :meth:`find_tag`.
        """
        tag_span = self.find_tag(tag_name, from_line, occurrence)
        if tag_span is None:
            return None
        wanted = attr_name.lower()
        for attr in self.attributes(tag_span):
            if attr.name == wanted:
                return attr
        return None

    def attribute_of(
        self, tag, attr_name: str, occurrence: int = 0
    ) -> Attribute | None:
        """Locate an attribute of a BeautifulSoup ``Tag``.

        Uses only ``tag.sourceline``, never ``sourcepos``, because the two
        supported backends disagree about what ``sourcepos`` means.
        ``occurrence`` distinguishes tags of the same name sharing that line.
        """
        line = getattr(tag, "sourceline", None)
        if line is None:
            return None
        return self.find_attribute(
            tag.name, attr_name, from_line=line, occurrence=occurrence
        )

    # --------------------------------------------------------------- display

    def snippet(self, span: Span, marker: str = "^") -> str:
        """Render the span's first line with a marker underlining the span.

        The marker is aligned by character count. In a terminal showing RTL
        text this will not line up visually, because the glyphs are laid out
        right-to-left while the marker row is left-to-right. The column numbers
        remain correct; see docs/SPIKE_RESULTS.md.
        """
        line_text = self.line_text(span.line)
        width = (
            span.end_column - span.column + 1
            if span.is_single_line
            else max(len(line_text) - span.column + 1, 1)
        )
        return f"{line_text}\n{' ' * (span.column - 1)}{marker * width}"
