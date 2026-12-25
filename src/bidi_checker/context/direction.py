"""Where a direction declaration sits, and how much text it governs.

BD-DIR-004 asks two structural questions that no existing helper answers:

1. **Which declarations are the outermost ones?** A `dir` on a `<div>` inside
   a `dir`-carrying `<body>` is not a misplaced root declaration -- it is a
   nested override, and BD-INH-003's concern. Only a declaration with no
   declaring ancestor is a candidate for hoisting to `<html>`.
2. **How much of the document's text does a subtree hold?** This is the
   discriminator the rule's specification names: "distinguish the two by
   checking whether the directed subtree holds most of the document's strong
   text". Without it the rule cannot tell a misplaced base direction from a
   correctly marked RTL region inside an LTR page.

Both are structural, so they live here rather than in the rule. What counts
as a *declaration* is not structural -- it is the `dir` attribute vocabulary,
which ``rules/direction.py`` already owns -- so every function here takes
that test as a predicate instead of re-deriving it. That keeps the dependency
pointing one way: ``rules`` knows about ``context``, never the reverse.

Counting reuses :meth:`AnalysisContext.text_nodes`, so the exclusions that
method already applies hold here too: comments and the doctype are excluded
by type, and `<script>` and `<style>` bodies are excluded as code rather than
page content (test plan EC-11). Using one source for both the numerator and
the denominator is what makes the share meaningful.
"""

from __future__ import annotations

from typing import Callable, Iterator

from bs4.element import Tag

from .analysis import AnalysisContext
from .unicode_bidi import StrongCounts, count_strong

__all__ = [
    "DeclarationTest",
    "declaring_ancestor",
    "document_strong_counts",
    "is_within",
    "outermost_declarations",
    "strong_counts_within",
    "subtree_share",
]

# "Does this element declare a base direction?" -- supplied by the caller,
# because the answer is a question about the dir vocabulary, not structure.
DeclarationTest = Callable[[Tag], bool]


def is_within(node: Tag | None, ancestor: Tag) -> bool:
    """True when ``node`` is ``ancestor`` or sits inside it.

    Identity is compared by object, not by equality: two distinct elements
    with identical markup are equal to BeautifulSoup but are different
    positions in the document, and conflating them would mis-attribute text.
    """
    if node is None:
        return False
    if node is ancestor:
        return True
    return any(parent is ancestor for parent in node.parents)


def declaring_ancestor(
    element: Tag, declares: DeclarationTest
) -> Tag | None:
    """The nearest strict ancestor of ``element`` that declares a direction."""
    for parent in element.parents:
        if isinstance(parent, Tag) and declares(parent):
            return parent
    return None


def outermost_declarations(
    context: AnalysisContext,
    declares: DeclarationTest,
    *,
    skip: frozenset[str] = frozenset({"html"}),
) -> tuple[Tag, ...]:
    """Declaring elements that have no declaring ancestor, in document order.

    ``skip`` names elements that are never candidates. ``<html>`` is skipped
    by default because a declaration there is not below the root -- it *is*
    the root, and BD-DIR-001 and BD-DIR-002 own that case.

    An element whose ancestor already declares a direction is excluded, so a
    `dir` sprayed onto every node yields one candidate, not many.
    """
    found: list[Tag] = []
    for element in context.elements():
        if element.name in skip:
            continue
        if not declares(element):
            continue
        if declaring_ancestor(element, declares) is not None:
            continue
        found.append(element)
    return tuple(found)


def _text_within(
    context: AnalysisContext, ancestor: Tag
) -> Iterator[str]:
    for parent, text in context.text_nodes():
        if is_within(parent, ancestor):
            yield text


def strong_counts_within(
    context: AnalysisContext, ancestor: Tag
) -> StrongCounts:
    """Strong characters in ``ancestor``'s subtree, by direction.

    The whole subtree counts, including a nested run that overrides the
    direction locally: the question is how much text this declaration is the
    *base* direction for, and a nested override does not remove its subject
    from the outer element's subtree.
    """
    rtl = ltr = 0
    for text in _text_within(context, ancestor):
        counts = count_strong(text)
        rtl += counts.rtl
        ltr += counts.ltr
    return StrongCounts(rtl=rtl, ltr=ltr)


def document_strong_counts(context: AnalysisContext) -> StrongCounts:
    """Strong characters in the whole document, by direction.

    The denominator for :func:`subtree_share`. Unlike BD-DIR-001's own count,
    this does *not* exclude text that declares its own direction: the share
    asks how much of the page a subtree covers, and excluding the very text
    the candidate governs would make every candidate's share zero.
    """
    rtl = ltr = 0
    for _parent, text in context.text_nodes():
        counts = count_strong(text)
        rtl += counts.rtl
        ltr += counts.ltr
    return StrongCounts(rtl=rtl, ltr=ltr)


def subtree_share(
    context: AnalysisContext,
    ancestors: tuple[Tag, ...],
    document: StrongCounts | None = None,
) -> float:
    """Fraction of the document's strong text held by ``ancestors``, 0.0--1.0.

    Several ancestors are summed, and text under more than one of them is
    counted once. Summing matters because the defect the rule reports is that
    *the root* carries no declaration: two sibling wrappers that between them
    cover the page are the same mistake as one wrapper that covers it, and
    neither sibling holds a majority alone.
    """
    if not ancestors:
        return 0.0
    total = (document or document_strong_counts(context)).total
    if not total:
        return 0.0

    covered = 0
    for parent, text in context.text_nodes():
        if any(is_within(parent, ancestor) for ancestor in ancestors):
            covered += count_strong(text).total
    return covered / total
