"""The prepared, read-only context every rule reads.

Parsing and position lookup happen once per file here, so rules never touch a
parser or re-implement direction resolution (architecture goal G2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from bs4 import BeautifulSoup
from bs4.element import Tag

from ..sourcemap import SourceMap

__all__ = ["DEFAULT_BACKEND", "AnalysisContext"]

# html.parser is the verified default: it reports reliable line numbers, is
# unaffected by a UTF-8 BOM, and needs no third-party dependency.
# See docs/SPIKE_RESULTS.md section 2.
DEFAULT_BACKEND = "html.parser"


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

    # -------------------------------------------------------------- helpers

    def attribute_value(self, element: Tag, name: str) -> str | None:
        """An attribute's value as text, or None when absent or empty."""
        return _attribute_text(element, name)

    def selector_for(self, element: Tag) -> str:
        """A readable CSS path, such as ``body > p:nth-of-type(2)``.

        Good enough to identify the element in a report; not guaranteed to be
        a uniquely matching selector in a malformed document.
        """
        parts: list[str] = []
        current: Tag | None = element
        while isinstance(current, Tag) and current.name != "[document]":
            parts.append(_selector_step(current))
            parent = current.parent
            current = parent if isinstance(parent, Tag) else None
        return " > ".join(reversed(parts))


def _attribute_text(element: Tag, name: str) -> str | None:
    """Read an attribute as a string, flattening the multi-valued case.

    BeautifulSoup returns a list for attributes such as ``class``. Direction
    attributes are never multi-valued, but the helper stays total.
    """
    raw = element.get(name)
    if raw is None:
        return None
    value = " ".join(raw) if isinstance(raw, list) else str(raw)
    return value if value.strip() else None


def _selector_step(element: Tag) -> str:
    """One segment of a CSS path, disambiguated by position when needed."""
    name = element.name
    if name in ("html", "head", "body"):
        return name

    parent = element.parent
    if not isinstance(parent, Tag):
        return name

    siblings = [
        child
        for child in parent.find_all(name, recursive=False)
        if isinstance(child, Tag)
    ]
    if len(siblings) <= 1:
        return name
    index = siblings.index(element) + 1
    return f"{name}:nth-of-type({index})"
