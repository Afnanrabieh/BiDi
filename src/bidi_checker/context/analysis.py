"""The prepared, read-only context every rule reads.

Parsing and position lookup happen once per file here, so rules never touch a
parser or re-implement direction resolution (architecture goal G2).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

from bs4 import BeautifulSoup
from bs4.element import NavigableString, Tag

from ..sourcemap import Attribute, SourceMap, Span

__all__ = ["DEFAULT_BACKEND", "NON_CONTENT_ELEMENTS", "AnalysisContext"]

# html.parser is the verified default: it reports reliable line numbers, is
# unaffected by a UTF-8 BOM, and needs no third-party dependency.
# See docs/SPIKE_RESULTS.md section 2.
DEFAULT_BACKEND = "html.parser"

# Text inside these elements is code or styling, never page content, so it is
# excluded from the content scans (test plan EC-11). Unicode-control rules
# that must scan them anyway read ``source`` directly.
NON_CONTENT_ELEMENTS = frozenset({"script", "style"})


@dataclass(frozen=True)
class AnalysisContext:
    """One analysed file, parsed and ready for rules to inspect.

    ``path`` is the display path used in findings; ``source`` is the raw
    decoded text that ``source_map`` indexes.
    """

    path: str
    source: str
    soup: BeautifulSoup
    source_map: SourceMap
    # Lazily built index of same-name tags per source line; see
    # :meth:`occurrence_of`. Mutated in place, never reassigned, so the
    # dataclass stays frozen in the sense that matters.
    _same_line_tags: dict[tuple[str, int], list[int]] = field(
        default_factory=dict, compare=False, repr=False
    )
    # Lazily built index of nth-of-type positions per (parent, tag name);
    # see :meth:`selector_for`. Mutated in place like the index above, and
    # safe for the same reason: the parsed tree is never modified during a
    # run, and every tag it keys is reachable from ``soup`` for the whole
    # life of the context, so no object is freed and no ``id`` is reused.
    _sibling_positions: dict[tuple[int, str], dict[int, int]] = field(
        default_factory=dict, compare=False, repr=False
    )

    @classmethod
    def from_source(
        cls,
        path: str,
        source: str,
        backend: str = DEFAULT_BACKEND,
    ) -> "AnalysisContext":
        return cls(
            path=path,
            source=source,
            soup=BeautifulSoup(source, backend),
            source_map=SourceMap(source, filename=path),
        )

    # ------------------------------------------------------------ traversal

    def elements(self) -> Iterator[Tag]:
        """Every element in the document, in document order."""
        for node in self.soup.find_all(True):
            if isinstance(node, Tag):
                yield node

    def elements_with_all_attributes(self, *names: str) -> Iterator[Tag]:
        """Elements carrying all of ``names`` as non-empty attributes."""
        for element in self.elements():
            if all(_attribute_text(element, name) for name in names):
                yield element

    def elements_with_attribute(self, name: str) -> Iterator[Tag]:
        """Elements carrying ``name``, whether or not it has a value.

        Unlike :meth:`elements_with_all_attributes` this keeps ``dir=""`` and
        the valueless ``dir``, because an empty value is itself the defect
        BD-DIR-003 reports.
        """
        for element in self.elements():
            if name in element.attrs:
                yield element

    def text_nodes(self) -> Iterator[tuple[Tag | None, str]]:
        """Visible text nodes with their parent element, in document order.

        Comments, the doctype and processing instructions are excluded by
        type, and text inside :data:`NON_CONTENT_ELEMENTS` is excluded
        because it is code rather than page content.
        """
        for node in self.soup.find_all(string=True):
            # Comment, Doctype, CData and the rest are NavigableString
            # subclasses; only plain text is the class itself.
            if type(node) is not NavigableString:
                continue
            if _has_ancestor(node, NON_CONTENT_ELEMENTS):
                continue
            parent = node.parent if isinstance(node.parent, Tag) else None
            yield parent, str(node)

    # -------------------------------------------------------------- helpers

    def attribute_value(self, element: Tag, name: str) -> str | None:
        """An attribute's value as text, or None when absent or empty."""
        return _attribute_text(element, name)

    def raw_attribute_value(self, element: Tag, name: str) -> str | None:
        """An attribute's value as text, keeping the empty string.

        ``None`` means the attribute is absent; ``""`` means it is present
        with no value, which :meth:`attribute_value` cannot express.
        """
        return _attribute_raw(element, name)

    # ------------------------------------------------------------ positions

    def occurrence_of(self, element: Tag) -> int:
        """How many tags of this element's name precede it on its own line.

        The parser backends report an element's line but no usable column, so
        ``SourceMap`` locates a tag by searching from that line. Two tags of
        one name on a single line are then indistinguishable; this index is
        what tells them apart.
        """
        line = getattr(element, "sourceline", None)
        if line is None:
            return 0
        key = (element.name, line)
        group = self._same_line_tags.get(key)
        if group is None:
            group = [
                id(other)
                for other in self.elements()
                if other.name == element.name
                and getattr(other, "sourceline", None) == line
            ]
            self._same_line_tags[key] = group
        try:
            return group.index(id(element))
        except ValueError:  # pragma: no cover - element not from this soup
            return 0

    def tag_span(self, element: Tag) -> Span | None:
        """Locate an element's opening tag in the raw source."""
        line = getattr(element, "sourceline", None)
        if line is None:
            return None
        return self.source_map.find_tag(
            element.name,
            from_line=line,
            occurrence=self.occurrence_of(element),
        )

    def attribute_span(self, element: Tag, name: str) -> Attribute | None:
        """Locate one of an element's attributes in the raw source."""
        return self.source_map.attribute_of(
            element, name, occurrence=self.occurrence_of(element)
        )

    def selector_for(self, element: Tag) -> str:
        """A readable CSS path, such as ``body > p:nth-of-type(2)``.

        Good enough to identify the element in a report; not guaranteed to be
        a uniquely matching selector in a malformed document.

        The nth-of-type positions of one parent's children are computed once
        and reused (:data:`_sibling_positions`). Recomputing them per call
        made naming N findings cost O(N^2) in a parent holding N same-name
        children, which is the shape of a templated list: measured at 4,700
        rows, naming the elements was 35 of the run's 37 seconds.
        """
        parts: list[str] = []
        current: Tag | None = element
        while isinstance(current, Tag) and current.name != "[document]":
            parts.append(_selector_step(current, self._sibling_positions))
            parent = current.parent
            current = parent if isinstance(parent, Tag) else None
        return " > ".join(reversed(parts))


def _attribute_raw(element: Tag, name: str) -> str | None:
    """Read an attribute as a string, flattening the multi-valued case.

    BeautifulSoup returns a list for attributes such as ``class``. Direction
    attributes are never multi-valued, but the helper stays total. ``None``
    only ever means the attribute is absent.
    """
    raw = element.get(name)
    if raw is None:
        return None
    return " ".join(raw) if isinstance(raw, list) else str(raw)


def _attribute_text(element: Tag, name: str) -> str | None:
    """As :func:`_attribute_raw`, but an empty value reads as absent."""
    value = _attribute_raw(element, name)
    if value is None:
        return None
    return value if value.strip() else None


def _has_ancestor(node, names: frozenset[str]) -> bool:
    """True when any ancestor element of ``node`` is one of ``names``."""
    for parent in node.parents:
        if isinstance(parent, Tag) and parent.name in names:
            return True
    return False


def _selector_step(
    element: Tag, positions: dict[tuple[int, str], dict[int, int]]
) -> str:
    """One segment of a CSS path, disambiguated by position when needed."""
    name = element.name
    if name in ("html", "head", "body"):
        return name

    parent = element.parent
    if not isinstance(parent, Tag):
        return name

    index = _position_of(element, parent, name, positions)
    if index is None:
        return name
    return f"{name}:nth-of-type({index})"


def _position_of(
    element: Tag,
    parent: Tag,
    name: str,
    positions: dict[tuple[int, str], dict[int, int]],
) -> int | None:
    """This element's nth-of-type position, or None to omit the suffix.

    The whole group of same-name children is indexed on first use and the
    result cached against ``(id(parent), name)``, so a parent holding N of
    them is walked once rather than once per child.
    """
    key = (id(parent), name)
    index = positions.get(key)
    if index is None:
        index = _index_siblings(parent, name)
        positions[key] = index
    return index.get(id(element))


def _index_siblings(parent: Tag, name: str) -> dict[int, int]:
    """Map each same-name child of ``parent`` to its nth-of-type position.

    An empty map means there is at most one such child, so the bare element
    name identifies it and no suffix is added.

    Positions follow CSS ``:nth-of-type()``: a child's position is one plus
    the number of preceding element siblings with the same name, counted in
    document order. The map is keyed by **object identity** (``id``), never
    by markup. BeautifulSoup's ``Tag.__eq__`` is structural, so locating a
    child with ``list.index`` -- as this code once did -- returns the first
    sibling *equal* to it, and a row of identical siblings all reported
    ``:nth-of-type(1)``. Enumerating the group once and recording each
    child's own position cannot conflate two tags, however alike they are.
    """
    siblings = [
        child
        for child in parent.children
        if isinstance(child, Tag) and child.name == name
    ]
    if len(siblings) <= 1:
        return {}
    return {
        id(child): position
        for position, child in enumerate(siblings, start=1)
    }
