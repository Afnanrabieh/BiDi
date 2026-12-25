"""Structural direction helpers: ``context/direction.py``.

Infrastructure behind BD-DIR-004. Tested on its own because the rule's two
hardest judgements are delegated here -- which declaration is the outermost
one, and how much of the page a subtree holds -- and a wrong answer in either
is a wrong finding or a missed one.

This module is *not* the full direction-chain resolver that test plan §3.2
specifies (cases DC-01 to DC-10). It answers structural questions only; what
counts as a declaration is passed in as a predicate by the caller.
"""

from __future__ import annotations

import pytest

from bidi_checker.context.analysis import AnalysisContext
from bidi_checker.context.direction import (
    declaring_ancestor,
    document_strong_counts,
    is_within,
    outermost_declarations,
    strong_counts_within,
    subtree_share,
)
from conftest import ARABIC, HEBREW

EN = "Choose the appointment time"


def context_for(source: str) -> AnalysisContext:
    return AnalysisContext.from_source("page.html", source)


def has_dir(element) -> bool:
    """A deliberately simple declaration test, for structure only."""
    return isinstance(element.get("dir"), str)


def find(context: AnalysisContext, name: str, index: int = 0):
    return context.soup.find_all(name)[index]


# ============================================================== is_within


def test_an_element_is_within_itself():
    context = context_for("<div><p>x</p></div>")
    div = find(context, "div")
    assert is_within(div, div) is True


def test_a_child_is_within_its_parent():
    context = context_for("<div><p>x</p></div>")
    assert is_within(find(context, "p"), find(context, "div")) is True


def test_a_deep_descendant_is_within_its_ancestor():
    context = context_for(
        "<div><section><p><span>x</span></p></section></div>"
    )
    assert is_within(find(context, "span"), find(context, "div")) is True


def test_a_sibling_is_not_within_its_sibling():
    context = context_for("<div><p>a</p><section>b</section></div>")
    assert is_within(find(context, "p"), find(context, "section")) is False


def test_a_parent_is_not_within_its_child():
    context = context_for("<div><p>x</p></div>")
    assert is_within(find(context, "div"), find(context, "p")) is False


def test_none_is_within_nothing():
    context = context_for("<div>x</div>")
    assert is_within(None, find(context, "div")) is False


def test_identical_siblings_are_distinguished_by_identity():
    """Two elements with the same markup are equal to BeautifulSoup.

    Comparing by equality rather than identity would attribute the second
    div's text to the first, and so inflate every share.
    """
    context = context_for("<body><div>x</div><div>x</div></body>")
    first, second = context.soup.find_all("div")
    assert first == second          # the trap
    assert is_within(second, first) is False
    assert is_within(first, first) is True


# ====================================================== declaring_ancestor


def test_the_nearest_declaring_ancestor_is_found():
    context = context_for('<body dir="rtl"><div><p>x</p></div></body>')
    assert declaring_ancestor(find(context, "p"), has_dir) is find(
        context, "body"
    )


def test_the_nearest_of_several_declaring_ancestors_wins():
    context = context_for(
        '<body dir="rtl"><div dir="ltr"><p>x</p></div></body>'
    )
    assert declaring_ancestor(find(context, "p"), has_dir) is find(
        context, "div"
    )


def test_an_element_is_not_its_own_declaring_ancestor():
    """Strict ancestors only, or every declaration would exclude itself."""
    context = context_for('<body><div dir="rtl"><p>x</p></div></body>')
    assert declaring_ancestor(find(context, "div"), has_dir) is None


def test_no_declaring_ancestor_returns_none():
    context = context_for("<body><div><p>x</p></div></body>")
    assert declaring_ancestor(find(context, "p"), has_dir) is None


# =================================================== outermost_declarations


def test_a_single_declaration_is_returned():
    context = context_for('<html><body dir="rtl"><p>x</p></body></html>')
    found = outermost_declarations(context, has_dir)
    assert [e.name for e in found] == ["body"]


def test_a_nested_declaration_is_excluded():
    context = context_for(
        '<html><body dir="rtl"><div dir="rtl"><p dir="rtl">x</p>'
        "</div></body></html>"
    )
    found = outermost_declarations(context, has_dir)
    assert [e.name for e in found] == ["body"]


def test_sibling_declarations_are_both_returned():
    context = context_for(
        '<html><body><div dir="rtl">a</div><div dir="rtl">b</div>'
        "</body></html>"
    )
    assert len(outermost_declarations(context, has_dir)) == 2


def test_declarations_come_back_in_document_order():
    context = context_for(
        '<html><body><p dir="rtl">a</p><section dir="rtl">b</section>'
        "</body></html>"
    )
    found = outermost_declarations(context, has_dir)
    assert [e.name for e in found] == ["p", "section"]


def test_the_html_element_is_skipped_by_default():
    """A declaration on the root is not below the root."""
    context = context_for('<html dir="rtl"><body><p>x</p></body></html>')
    assert outermost_declarations(context, has_dir) == ()


def test_a_declaration_under_a_declaring_root_is_still_excluded():
    """html is skipped as a candidate but still counts as an ancestor."""
    context = context_for(
        '<html dir="rtl"><body dir="rtl"><p>x</p></body></html>'
    )
    assert outermost_declarations(context, has_dir) == ()


def test_skip_can_be_widened():
    context = context_for('<html><body dir="rtl"><p>x</p></body></html>')
    found = outermost_declarations(
        context, has_dir, skip=frozenset({"html", "body"})
    )
    assert found == ()


def test_a_document_with_no_declarations_returns_empty():
    context = context_for("<html><body><p>x</p></body></html>")
    assert outermost_declarations(context, has_dir) == ()


# ======================================================== counting helpers


def test_subtree_counts_only_the_subtree():
    context = context_for(
        f"<html><body><div>{ARABIC}</div><p>{EN}</p></body></html>"
    )
    counts = strong_counts_within(context, find(context, "div"))
    assert counts.rtl == len(ARABIC.replace(" ", ""))
    assert counts.ltr == 0


def test_subtree_counts_include_nested_elements():
    context = context_for(
        f"<html><body><div><p><span>{ARABIC}</span></p></div></body></html>"
    )
    counts = strong_counts_within(context, find(context, "div"))
    assert counts.rtl == len(ARABIC.replace(" ", ""))


def test_a_nested_override_still_counts_toward_the_outer_subtree():
    """The question is what the outer declaration is the *base* direction
    for, and a nested override does not remove text from the subtree."""
    context = context_for(
        f'<html><body><div dir="rtl">{ARABIC}'
        f'<span dir="ltr">{EN}</span></div></body></html>'
    )
    counts = strong_counts_within(context, find(context, "div"))
    assert counts.rtl > 0
    assert counts.ltr > 0


def test_document_counts_cover_the_whole_document():
    context = context_for(
        f"<html><body><div>{ARABIC}</div><p>{EN}</p></body></html>"
    )
    counts = document_strong_counts(context)
    assert counts.rtl == len(ARABIC.replace(" ", ""))
    assert counts.ltr == len(EN.replace(" ", ""))


def test_document_counts_do_not_exclude_self_directed_text():
    """Unlike BD-DIR-001's count: this is the share's denominator.

    Excluding the text a candidate governs would make every share zero.
    """
    context = context_for(
        f'<html><body dir="rtl"><p>{ARABIC}</p></body></html>'
    )
    assert document_strong_counts(context).rtl > 0


@pytest.mark.parametrize("element", ["script", "style"])
def test_code_is_not_counted(element):
    """Test plan EC-11, inherited from AnalysisContext.text_nodes."""
    context = context_for(
        f"<html><body><{element}>{ARABIC}</{element}></body></html>"
    )
    assert document_strong_counts(context).rtl == 0


def test_weak_characters_are_counted_in_neither_direction():
    context = context_for("<html><body><p>12345 67890</p></body></html>")
    counts = document_strong_counts(context)
    assert (counts.rtl, counts.ltr) == (0, 0)


# =========================================================== subtree_share


def test_a_subtree_holding_everything_has_a_share_of_one():
    context = context_for(
        f'<html><body dir="rtl"><p>{ARABIC}</p></body></html>'
    )
    share = subtree_share(context, (find(context, "body"),))
    assert share == pytest.approx(1.0)


def test_a_subtree_holding_half_has_a_share_of_one_half():
    context = context_for(
        f'<html><body><div dir="rtl">{ARABIC}</div>'
        f"<p>{ARABIC}</p></body></html>"
    )
    share = subtree_share(context, (find(context, "div"),))
    assert share == pytest.approx(0.5)


def test_sibling_subtrees_are_summed():
    context = context_for(
        f'<html><body><div dir="rtl">{ARABIC}</div>'
        f'<div dir="rtl">{HEBREW}</div></body></html>'
    )
    divs = tuple(context.soup.find_all("div"))
    assert subtree_share(context, divs) == pytest.approx(1.0)


def test_overlapping_subtrees_count_their_text_once():
    """Nested ancestors must not double-count the text they share."""
    context = context_for(
        f'<html><body dir="rtl"><div dir="rtl">{ARABIC}</div>'
        "</body></html>"
    )
    both = (find(context, "body"), find(context, "div"))
    assert subtree_share(context, both) == pytest.approx(1.0)


def test_an_empty_candidate_list_has_a_share_of_zero():
    context = context_for(f"<html><body><p>{ARABIC}</p></body></html>")
    assert subtree_share(context, ()) == 0.0


def test_a_document_with_no_strong_text_has_a_share_of_zero():
    """Guards the division: an empty denominator must not raise."""
    context = context_for("<html><body><p>12345</p></body></html>")
    assert subtree_share(context, (find(context, "body"),)) == 0.0


def test_an_empty_document_has_a_share_of_zero():
    context = context_for("")
    assert document_strong_counts(context).total == 0
