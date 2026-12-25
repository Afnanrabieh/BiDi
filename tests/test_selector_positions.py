"""``AnalysisContext.selector_for`` -- correct positions and sibling indexing.

``selector_for`` names the element a finding points at (FR-14). Two things
about it are pinned here.

**It is correct.** Every step follows CSS ``:nth-of-type()``: a child's
position is one plus the number of preceding element siblings with the same
name. Positions were once found with ``list.index``, which compares tags by
BeautifulSoup's *structural* ``==``, so a row of identical siblings all
reported ``:nth-of-type(1)`` and the selector named the shape of an element
rather than the element. Positions are now keyed by object identity. Two
independent oracles check this, and neither shares code with the index:

* `reference_selector_for` follows the CSS definition literally, counting
  preceding same-name siblings on every call. It is slow on purpose and is a
  test fixture, not a second production path.
* `assert_selects_exactly` round-trips each selector through soupsieve,
  BeautifulSoup's own CSS engine, and requires that it select exactly the
  element it was produced for, by identity. That is the property a finding's
  location actually depends on.

**It is fast.** Positions are indexed once per ``(parent, tag name)`` and
cached on the context, because recomputing them per call made naming N
findings in a parent of N same-name children cost O(N^2): measured on a
4,700-row list, naming the elements was 35 of the run's 37 seconds.
"""

from __future__ import annotations

import time

import pytest
from bs4.element import Tag

from bidi_checker.context.analysis import AnalysisContext
from conftest import ARABIC


def reference_selector_for(element: Tag) -> str:
    """The intended behaviour, written straight from the CSS definition."""
    parts: list[str] = []
    current: Tag | None = element
    while isinstance(current, Tag) and current.name != "[document]":
        parts.append(_reference_step(current))
        parent = current.parent
        current = parent if isinstance(parent, Tag) else None
    return " > ".join(reversed(parts))


def _reference_step(element: Tag) -> str:
    name = element.name
    if name in ("html", "head", "body"):
        return name

    parent = element.parent
    if not isinstance(parent, Tag):
        return name

    same_name = [
        child
        for child in parent.children
        if isinstance(child, Tag) and child.name == name
    ]
    if len(same_name) <= 1:
        return name
    preceding = sum(
        1
        for sibling in element.previous_siblings
        if isinstance(sibling, Tag) and sibling.name == name
    )
    return f"{name}:nth-of-type({preceding + 1})"


def context_for(source: str) -> AnalysisContext:
    return AnalysisContext.from_source("page.html", source)


def assert_selects_exactly(context: AnalysisContext, element: Tag) -> None:
    """The selector, run through a real CSS engine, finds this element only."""
    selector = context.selector_for(element)
    matched = context.soup.select(selector)
    assert len(matched) == 1 and matched[0] is element, (
        f"<{element.name}>: {selector!r} selected {len(matched)} element(s)"
        f"{'' if any(m is element for m in matched) else ', not this one'}"
    )


def assert_correct(source: str, round_trip: bool = True) -> list[str]:
    """Every element's selector matches the reference, and selects it."""
    context = context_for(source)
    produced = []
    for element in context.elements():
        actual = context.selector_for(element)
        expected = reference_selector_for(element)
        assert actual == expected, (
            f"<{element.name}>: produced {actual!r} != "
            f"reference {expected!r}"
        )
        if round_trip:
            assert_selects_exactly(context, element)
        produced.append(actual)
    return produced


# ================================================= agreement with the oracles

DOCUMENTS = {
    "unique siblings": (
        "<html><body><div><p>one</p><span>two</span><em>three</em>"
        "</div></body></html>"
    ),
    "many same-tag siblings": (
        "<html><body><ul>"
        + "".join(f"<li>item {n}</li>" for n in range(12))
        + "</ul></body></html>"
    ),
    "identical same-tag siblings": (
        "<html><body><ul>" + "<li>same</li>" * 8 + "</ul></body></html>"
    ),
    "identical attributes with nested structure": (
        "<html><body>"
        + '<div class="card" data-k="v"><h3>t</h3><p><b>x</b>y</p></div>' * 4
        + "</body></html>"
    ),
    "mixed sibling tag names": (
        "<html><body><div>"
        "<p>a</p><span>b</span><p>c</p><span>d</span><p>e</p>"
        "</div></body></html>"
    ),
    "nested repeated structures": (
        "<html><body>"
        + "".join(
            f"<section><h2>h{n}</h2><p>a{n}</p><p>b{n}</p></section>"
            for n in range(6)
        )
        + "</body></html>"
    ),
    "nested identical lists": (
        "<html><body>"
        + ("<ul>" + "<li><ul><li>x</li><li>x</li></ul></li>" * 3 + "</ul>")
        * 2
        + "</body></html>"
    ),
    "deeply nested": (
        "<html><body>" + "<div>" * 40 + "<p>deep</p>" + "</div>" * 40
        + "</body></html>"
    ),
    "deeply nested with identical siblings at every level": (
        "<html><body>"
        + "<div><span>s</span><span>s</span>" * 25
        + "</div>" * 25
        + "</body></html>"
    ),
    "elements with ids": (
        "<html><body><div id='a'>one</div><div id='b'>two</div>"
        "<div id='c'>three</div></body></html>"
    ),
    "elements with multiple classes": (
        "<html><body><p class='x y z'>one</p><p class='x y z'>two</p>"
        "<p class='x y'>three</p></body></html>"
    ),
    "identical classes and attributes": (
        "<html><body>"
        + '<p class="row" data-k="v">cell</p>' * 5
        + "</body></html>"
    ),
    "no identifying attributes": (
        "<html><body><div><div><div>x</div></div></div></body></html>"
    ),
    "same attributes in different order": (
        "<html><body><div><p a='1' b='2'>same</p>"
        "<p b='2' a='1'>same</p></div></body></html>"
    ),
    "same flat text different structure": (
        "<html><body><div><p><b>a</b>b</p><p>a<b>b</b></p>"
        "</div></body></html>"
    ),
    "void and self-closing siblings": (
        "<html><body><div><br><br><img src='a.png'><hr></div></body></html>"
    ),
    "arabic text siblings": (
        "<html><body><ul>"
        + "".join(f"<li>{ARABIC} {n}</li>" for n in range(5))
        + "</ul></body></html>"
    ),
    "identical templated placeholders": (
        '<html lang="ar" dir="rtl"><body>'
        + f"<p>{ARABIC} {{{{ name }}}}</p>" * 6
        + "</body></html>"
    ),
    "text and comments between siblings": (
        "<html><body><div>text<p>a</p><!-- c -->text<p>b</p>tail"
        "</div></body></html>"
    ),
    "single child of its kind": (
        "<html><body><div><p>only</p><span>other</span></div></body></html>"
    ),
    "fragment with no html element": "<div><p>a</p><p>b</p></div>",
    "empty document": "",
}

# Malformed input is checked against the reference only: the selector still
# reports correct positions, but html.parser's recovery can produce a tree in
# which a correct path is not unique, so a round trip proves nothing there.
MALFORMED_DOCUMENTS = {
    "malformed nesting": "<html><body><div><p>a<div>b</p></div></body></html>",
}


@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_selector_output_matches_the_reference_and_selects_the_element(name):
    assert_correct(DOCUMENTS[name])


@pytest.mark.parametrize("name", sorted(MALFORMED_DOCUMENTS))
def test_malformed_selector_output_matches_the_reference(name):
    assert_correct(MALFORMED_DOCUMENTS[name], round_trip=False)


def test_every_document_shape_is_covered_by_the_sweep():
    """Guards the parametrisation itself against silent shrinkage."""
    assert len(DOCUMENTS) == 22
    assert len(MALFORMED_DOCUMENTS) == 1


@pytest.mark.parametrize("count", [2, 3, 10, 50, 200])
def test_correctness_holds_as_the_sibling_count_grows(count):
    source = (
        "<html><body><ul>"
        + "".join(f"<li>row {n}</li>" for n in range(count))
        + "</ul></body></html>"
    )
    assert_correct(source)


@pytest.mark.parametrize("count", [2, 3, 10, 50, 200])
def test_correctness_holds_for_identical_siblings_as_the_count_grows(count):
    source = (
        "<html><body><ul>" + "<li>same</li>" * count + "</ul></body></html>"
    )
    assert_correct(source)


# ========================================================= sibling positions


def selectors_of(source: str, tag: str) -> list[str]:
    context = context_for(source)
    return [
        context.selector_for(element)
        for element in context.soup.find_all(tag)
    ]


def numbered(prefix: str, tag: str, count: int) -> list[str]:
    return [f"{prefix}{tag}:nth-of-type({n})" for n in range(1, count + 1)]


def test_distinct_siblings_are_numbered_in_document_order():
    source = (
        "<html><body><ul><li>a</li><li>b</li><li>c</li></ul></body></html>"
    )
    assert selectors_of(source, "li") == numbered(
        "html > body > ul > ", "li", 3
    )


def test_four_identical_siblings_each_get_their_own_position():
    """The regression for the equality-based defect.

    ``list.index`` found the first sibling *equal* to each ``<li>``, so all
    four reported ``li:nth-of-type(1)``.
    """
    source = "<html><body><ul>" + "<li>same</li>" * 4 + "</ul></body></html>"
    assert selectors_of(source, "li") == [
        "html > body > ul > li:nth-of-type(1)",
        "html > body > ul > li:nth-of-type(2)",
        "html > body > ul > li:nth-of-type(3)",
        "html > body > ul > li:nth-of-type(4)",
    ]


@pytest.mark.parametrize("count", [2, 4, 7, 100])
@pytest.mark.parametrize(
    "row",
    [
        "<li>same</li>",
        '<li class="r" data-k="v">same</li>',
        "<li><span><b>x</b></span>y</li>",
        "<li></li>",
    ],
)
def test_every_same_tag_sibling_in_a_parent_gets_its_own_position(row, count):
    """No two same-name children of one parent ever share a position."""
    context = context_for(
        "<html><body><ul>" + row * count + "</ul></body></html>"
    )
    items = context.soup.ul.find_all("li", recursive=False)
    selectors = [context.selector_for(item) for item in items]
    assert selectors == numbered("html > body > ul > ", "li", count)
    assert len(set(selectors)) == count
    for item in items:
        assert_selects_exactly(context, item)


def test_identical_markup_with_different_text_is_numbered_in_order():
    source = (
        "<html><body><div>"
        + "".join(
            f'<p class="msg" data-role="row">{text}</p>'
            for text in ("alpha", "beta", "gamma", "delta")
        )
        + "</div></body></html>"
    )
    assert selectors_of(source, "p") == numbered(
        "html > body > div > ", "p", 4
    )


def test_identical_attributes_and_nested_structure_are_numbered_in_order():
    card = '<div class="card" data-k="v"><h3>t</h3><p><b>x</b>y</p></div>'
    context = context_for("<html><body>" + card * 3 + "</body></html>")
    bolds = context.soup.find_all("b")
    assert [context.selector_for(b) for b in bolds] == [
        f"html > body > div:nth-of-type({n}) > p > b" for n in (1, 2, 3)
    ]
    for b in bolds:
        assert_selects_exactly(context, b)


def test_first_middle_and_last_siblings_have_correct_positions():
    context = context_for(
        "<html><body><ol>" + "<li>row</li>" * 9 + "</ol></body></html>"
    )
    items = context.soup.find_all("li")
    prefix = "html > body > ol > li:nth-of-type"
    assert context.selector_for(items[0]) == f"{prefix}(1)"
    assert context.selector_for(items[4]) == f"{prefix}(5)"
    assert context.selector_for(items[-1]) == f"{prefix}(9)"


def test_a_repeated_group_among_distinct_siblings_is_numbered_correctly():
    source = (
        "<html><body><ul>"
        "<li>a</li><li>dup</li><li>b</li><li>dup</li><li>c</li>"
        "</ul></body></html>"
    )
    assert selectors_of(source, "li") == numbered(
        "html > body > ul > ", "li", 5
    )


def test_a_lone_child_of_its_kind_gets_no_suffix():
    source = "<html><body><div><p>only</p></div></body></html>"
    assert selectors_of(source, "p") == ["html > body > div > p"]


def test_mixed_tag_names_are_numbered_within_their_own_name():
    """Only preceding siblings of the same name count, as in CSS."""
    source = (
        "<html><body><div>"
        "<p>a</p><span>b</span><p>a</p><span>b</span><p>a</p><em>c</em>"
        "</div></body></html>"
    )
    assert selectors_of(source, "p") == numbered(
        "html > body > div > ", "p", 3
    )
    assert selectors_of(source, "span") == numbered(
        "html > body > div > ", "span", 2
    )
    assert selectors_of(source, "em") == ["html > body > div > em"]


def test_root_elements_are_never_numbered():
    source = "<html><body><p>a</p></body></html>"
    context = context_for(source)
    for name in ("html", "body"):
        assert context.selector_for(context.soup.find(name)) == (
            "html" if name == "html" else "html > body"
        )


def test_positions_are_scoped_to_their_own_parent():
    """Two lists each number their own children from one."""
    source = (
        "<html><body>"
        "<ul><li>a</li><li>a</li></ul>"
        "<ol><li>a</li><li>a</li></ol>"
        "</body></html>"
    )
    assert selectors_of(source, "li") == [
        "html > body > ul > li:nth-of-type(1)",
        "html > body > ul > li:nth-of-type(2)",
        "html > body > ol > li:nth-of-type(1)",
        "html > body > ol > li:nth-of-type(2)",
    ]


def test_nested_repeated_structures_number_at_every_level():
    source = (
        "<html><body>"
        "<section><p>a</p><p>a</p></section>"
        "<section><p>a</p><p>a</p></section>"
        "</body></html>"
    )
    assert selectors_of(source, "p") == [
        "html > body > section:nth-of-type(1) > p:nth-of-type(1)",
        "html > body > section:nth-of-type(1) > p:nth-of-type(2)",
        "html > body > section:nth-of-type(2) > p:nth-of-type(1)",
        "html > body > section:nth-of-type(2) > p:nth-of-type(2)",
    ]


def test_nested_identical_lists_number_every_level():
    inner = "<li><ul><li>x</li><li>x</li></ul></li>"
    context = context_for(
        "<html><body><ul>" + inner * 2 + "</ul></body></html>"
    )
    leaves = [li for li in context.soup.find_all("li") if li.ul is None]
    base = "html > body > ul > li:nth-of-type"
    assert [context.selector_for(li) for li in leaves] == [
        f"{base}(1) > ul > li:nth-of-type(1)",
        f"{base}(1) > ul > li:nth-of-type(2)",
        f"{base}(2) > ul > li:nth-of-type(1)",
        f"{base}(2) > ul > li:nth-of-type(2)",
    ]


def test_deeply_nested_identical_siblings_are_numbered_at_depth():
    depth = 30
    context = context_for(
        "<html><body>"
        + "<div><i>x</i><i>x</i>" * depth
        + "</div>" * depth
        + "</body></html>"
    )
    deepest = context.soup.find_all("i")[-1]
    expected = " > ".join(
        ["html", "body"] + ["div"] * depth + ["i:nth-of-type(2)"]
    )
    assert context.selector_for(deepest) == expected
    assert_selects_exactly(context, deepest)


def test_ids_and_classes_do_not_change_the_selector_format():
    """The format stays tag names and positions: no ``#id`` or ``.class``."""
    source = (
        "<html><body>"
        "<div id='a' class='x y'>one</div>"
        "<div id='b' class='x y'>two</div>"
        "<p id='solo' class='z'>three</p>"
        "</body></html>"
    )
    assert selectors_of(source, "div") == numbered("html > body > ", "div", 2)
    assert selectors_of(source, "p") == ["html > body > p"]


def test_text_and_comments_between_siblings_do_not_shift_positions():
    source = (
        "<html><body><div>lead<p>a</p><!-- gap -->mid<p>a</p>tail"
        "</div></body></html>"
    )
    assert selectors_of(source, "p") == numbered(
        "html > body > div > ", "p", 2
    )


def test_attribute_order_does_not_merge_or_split_siblings():
    """Both are distinct elements, whatever their attributes."""
    source = (
        "<html><body><div><p a='1' b='2'>same</p>"
        "<p b='2' a='1'>same</p></div></body></html>"
    )
    assert selectors_of(source, "p") == numbered(
        "html > body > div > ", "p", 2
    )


# ============================================================ cache behaviour


def test_repeated_calls_on_the_same_element_are_stable():
    source = (
        "<html><body><ul><li>a</li><li>a</li><li>a</li></ul></body></html>"
    )
    context = context_for(source)
    element = context.soup.find_all("li")[2]
    first = context.selector_for(element)
    assert first == "html > body > ul > li:nth-of-type(3)"
    assert [context.selector_for(element) for _ in range(5)] == [first] * 5


def test_repeated_calls_across_a_document_are_stable():
    source = (
        "<html><body>"
        + "<section><p>a</p><p>a</p></section>" * 4
        + "</body></html>"
    )
    context = context_for(source)
    first = [context.selector_for(e) for e in context.elements()]
    second = [context.selector_for(e) for e in context.elements()]
    assert first == second
    assert len(set(first)) == len(first)


def test_two_contexts_over_the_same_source_agree():
    """The cache is per context and must not leak between them."""
    source = (
        "<html><body><ul><li>a</li><li>a</li></ul></body></html>"
    )
    first = context_for(source)
    second = context_for(source)
    assert [first.selector_for(e) for e in first.elements()] == [
        second.selector_for(e) for e in second.elements()
    ]


def test_contexts_over_different_documents_keep_their_own_positions():
    """Interleaved lookups on two documents never cross-contaminate."""
    three = context_for(
        "<html><body><ul>" + "<li>a</li>" * 3 + "</ul></body></html>"
    )
    five = context_for(
        "<html><body><ul>" + "<li>a</li>" * 5 + "</ul></body></html>"
    )
    three_items = three.soup.find_all("li")
    five_items = five.soup.find_all("li")
    produced_three, produced_five = [], []
    for n in range(5):
        if n < 3:
            produced_three.append(three.selector_for(three_items[n]))
        produced_five.append(five.selector_for(five_items[n]))
    prefix = "html > body > ul > "
    assert produced_three == numbered(prefix, "li", 3)
    assert produced_five == numbered(prefix, "li", 5)


def test_the_cache_is_populated_per_parent_and_tag_name():
    source = (
        "<html><body>"
        "<ul><li>a</li><li>b</li></ul>"
        "<ol><li>c</li><li>d</li></ol>"
        "</body></html>"
    )
    context = context_for(source)
    for element in context.soup.find_all("li"):
        context.selector_for(element)
    keys = {name for _parent_id, name in context._sibling_positions}
    assert keys == {"li", "ul", "ol"}
    # Two <li> parents, plus the <ul> and <ol> groups under <body>.
    assert len(context._sibling_positions) == 4


def test_the_cache_does_not_change_the_answer_when_warm():
    """Cold and warm lookups must agree, element for element."""
    source = (
        "<html><body><ul>" + "<li>row</li>" * 20 + "</ul></body></html>"
    )
    cold = context_for(source)
    warm = context_for(source)
    for element in warm.soup.find_all("li"):
        warm.selector_for(element)
    assert [cold.selector_for(e) for e in cold.soup.find_all("li")] == [
        warm.selector_for(e) for e in warm.soup.find_all("li")
    ]


# ================================================================ performance


@pytest.mark.parametrize(
    "row", ["<li>row {n}</li>", "<li>same</li>"], ids=["distinct", "identical"]
)
def test_naming_many_siblings_is_not_quadratic(row):
    """The regression guard.

    Ten times the rows must not cost anywhere near a hundred times the time.
    The bound is deliberately loose -- this asserts the complexity class, not
    a wall-clock budget, so it does not become a flaky timing test. Identical
    rows are timed too: they are the shape the identity-based index changed.
    """

    def name_all(rows: int) -> float:
        source = (
            "<html><body><ul>"
            + "".join(row.format(n=n) for n in range(rows))
            + "</ul></body></html>"
        )
        context = context_for(source)
        elements = context.soup.find_all("li")
        start = time.perf_counter()
        for element in elements:
            context.selector_for(element)
        return time.perf_counter() - start

    small = max(name_all(200), 1e-4)
    large = name_all(2000)
    assert large < small * 25, (
        f"naming 2000 siblings took {large:.4f}s against {small:.4f}s for "
        f"200 -- a ratio of {large / small:.1f}x, which suggests the "
        f"per-parent index is not being reused"
    )
