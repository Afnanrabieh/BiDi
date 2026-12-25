"""The placeholder locator behind BD-MIX-002.

``context/interpolation.py`` solves three problems the rule itself should not
have to: a text node has no source position, the same placeholder text turns
up in positions the rule excludes, and the shared interpolation patterns
overlap each other. Each is tested here in isolation, so a rule-level failure
is never ambiguous about which layer broke.

The patterns themselves live in ``context/templating.py`` and are **not**
re-tested here -- BD-DIR-003 owns that vocabulary and
``tests/test_rule_bd_dir_003.py`` pins it.
"""

from __future__ import annotations

import pytest

from bidi_checker.context.analysis import AnalysisContext
from bidi_checker.context.interpolation import (
    NEUTRAL_IDENTIFIER_WORDS,
    identifier_words,
    is_neutral_identifier,
    merged_spans,
    placeholders_in,
    without_placeholders,
)
from conftest import ARABIC


def placeholders(source: str, path: str = "page.html"):
    return tuple(placeholders_in(AnalysisContext.from_source(path, source)))


# ======================================================== overlap merging


@pytest.mark.parametrize(
    "text, expected",
    [
        ("{{ userName }}", ["{{ userName }}"]),
        ("${ user }", ["${ user }"]),
        ("{% if x %}", ["{% if x %}"]),
        ("<%= user %>", ["<%= user %>"]),
        ("{ user }", ["{ user }"]),
        ("%s", ["%s"]),
        ("%(name)s", ["%(name)s"]),
    ],
)
def test_each_syntax_yields_exactly_one_span(text, expected):
    """The generous ``{ … }`` form matches inside the others; it must not
    produce a second span for one placeholder."""
    assert [text[s:e] for s, e in merged_spans(text)] == expected


def test_two_placeholders_yield_two_spans():
    text = "Hello {{ a }} and {{ b }}"
    assert [text[s:e] for s, e in merged_spans(text)] == [
        "{{ a }}",
        "{{ b }}",
    ]


def test_spans_are_returned_in_document_order():
    text = "${ a } then {{ b }} then %s"
    spans = merged_spans(text)
    assert [s for s, _ in spans] == sorted(s for s, _ in spans)


def test_a_contained_match_is_discarded_not_the_container():
    text = "{{ userName }}"
    (start, end), = merged_spans(text)
    assert (start, end) == (0, len(text))


def test_an_exact_duplicate_span_is_collapsed():
    """``{% … %}`` matches both the Jinja pattern and the brace pattern."""
    assert len(merged_spans("{% if x %}")) == 1


def test_a_partial_overlap_is_kept():
    """Containment is the relationship merging removes, not overlap."""
    spans = merged_spans("{ a } b }")
    assert len(spans) >= 1


def test_text_without_placeholders_yields_no_spans():
    assert merged_spans("ordinary prose, 50% done") == ()


def test_empty_text_yields_no_spans():
    assert merged_spans("") == ()


# ================================================ placeholder stripping


def test_without_placeholders_removes_every_span():
    assert without_placeholders("Hi {{ a }} and {{ b }}!") == "Hi  and !"


def test_without_placeholders_keeps_text_with_no_placeholder():
    assert without_placeholders("Hi there") == "Hi there"


def test_without_placeholders_keeps_surrounding_rtl_text():
    text = f"{ARABIC} {{{{ userName }}}} {ARABIC}"
    assert ARABIC in without_placeholders(text)
    assert "{{" not in without_placeholders(text)


# ================================================== identifier normalisation


@pytest.mark.parametrize(
    "text, expected",
    [
        ("{{ userName }}", ("user", "name")),
        ("{{ account_id }}", ("account", "id")),
        ("{{ itemCount }}", ("item", "count")),
        ("{{ userID }}", ("user", "id")),
        ("{{ idiom }}", ("idiom",)),
        ("{{ total }}", ("total",)),
        ("{{ user.name }}", ("user", "name")),
        ("{{ items|length }}", ("items", "length")),
        ("${ orderTitle }", ("order", "title")),
        ("%(personName)s", ("person", "name", "s")),
        ("{{ HTMLParser }}", ("html", "parser")),
    ],
)
def test_identifier_words_normalisation(text, expected):
    """The documented tokenisation: identifier runs, underscores, camel case,
    lower-cased."""
    assert identifier_words(text) == expected


def test_identifier_words_of_a_positional_printf_placeholder():
    assert identifier_words("%s") == ("s",)


@pytest.mark.parametrize(
    "text",
    [
        "{{ id }}",
        "{{ account_id }}",
        "{{ itemCount }}",
        "{{ total }}",
        "{{ num }}",
        "{{ qty }}",
        "{{ index }}",
        "{{ userID }}",
        "{{ order_total }}",
        "${ cartQty }",
    ],
)
def test_neutral_identifiers_are_recognised(text):
    assert is_neutral_identifier(text)


@pytest.mark.parametrize(
    "text",
    [
        "{{ idiom }}",
        "{{ userName }}",
        "{{ city }}",
        "{{ productTitle }}",
        "{{ identity }}",
        "{{ subtotal }}",
        "{{ numbat }}",
        "%s",
        "<%= visitorName %>",
    ],
)
def test_unrelated_identifiers_are_not_neutral(text):
    """Word matching, not substring matching: ``idiom`` is not ``id``."""
    assert not is_neutral_identifier(text)


def test_the_neutral_word_list_is_the_documented_one():
    assert NEUTRAL_IDENTIFIER_WORDS == frozenset(
        {"count", "total", "num", "qty", "index", "id"}
    )


# ============================================================== locating


def test_a_placeholder_is_located_in_the_raw_source():
    source = "<p>Hello {{ userName }}</p>"
    (found,) = placeholders(source)
    assert found.text == "{{ userName }}"
    assert found.span.line == 1
    assert found.span.column == source.index("{{") + 1
    assert found.parent.name == "p"


def test_two_identical_placeholders_on_one_line_get_distinct_columns():
    source = "<p>{{ x }} and {{ x }}</p>"
    first, second = placeholders(source)
    assert first.span.column == source.index("{{") + 1
    assert second.span.column == source.rindex("{{") + 1
    assert first.span.column != second.span.column


def test_identical_placeholders_in_sibling_elements_get_distinct_columns():
    source = "<p>{{ x }}</p>\n<p>{{ x }}</p>\n"
    first, second = placeholders(source)
    assert (first.span.line, second.span.line) == (1, 2)


def test_a_comment_decoy_does_not_capture_the_location():
    """The excluded occurrence must not be the one reported."""
    source = "<!-- {{ userName }} --> <p>{{ userName }}</p>"
    (found,) = placeholders(source)
    assert found.span.column == source.rindex("{{") + 1


def test_an_attribute_decoy_does_not_capture_the_location():
    source = '<p title="{{ userName }}">{{ userName }}</p>'
    (found,) = placeholders(source)
    assert found.span.column == source.rindex("{{") + 1


def test_a_script_decoy_does_not_capture_the_location():
    source = (
        '<script>var a = "{{ userName }}";</script>\n'
        "<p>{{ userName }}</p>"
    )
    (found,) = placeholders(source)
    assert found.span.line == 2


def test_a_placeholder_only_in_a_comment_is_not_yielded():
    assert placeholders("<!-- {{ userName }} --><p>plain</p>") == ()


def test_a_placeholder_only_in_an_attribute_is_not_yielded():
    assert placeholders('<p title="{{ userName }}">plain</p>') == ()


def test_a_placeholder_only_in_a_script_is_not_yielded():
    assert placeholders('<script>var a = "{{ x }}";</script>') == ()


def test_a_placeholder_only_in_a_style_is_not_yielded():
    assert placeholders("<style>.a { color: red }</style>") == ()


def test_an_entity_decoded_placeholder_is_skipped_silently():
    """``{{ a &amp; b }}`` in the file is ``{{ a & b }}`` in the tree, so no
    literal search can place it. Skipped, not reported without a position."""
    assert placeholders("<p>{{ a &amp; b }}</p>") == ()


def test_an_unlocatable_placeholder_does_not_disturb_the_cursor():
    source = "<p>{{ a &amp; b }}</p>\n<p>{{ userName }}</p>\n"
    (found,) = placeholders(source)
    assert found.text == "{{ userName }}"
    assert found.span.line == 2


def test_the_cursor_only_moves_forward():
    source = "<p>{{ a }}</p>\n<p>{{ b }}</p>\n<p>{{ c }}</p>\n"
    found = placeholders(source)
    lines = [p.span.line for p in found]
    assert lines == [1, 2, 3]


def test_an_erb_placeholder_starting_with_a_bare_angle_bracket_is_located():
    source = "<p>Hello <%= userName %></p>"
    (found,) = placeholders(source)
    assert found.text == "<%= userName %>"
    assert found.span.column == source.index("<%=") + 1


def test_a_placeholder_in_a_title_is_located():
    source = "<html><head><title>Inbox {{ userName }}</title></head></html>"
    (found,) = placeholders(source)
    assert found.parent.name == "title"


def test_node_text_and_offsets_index_the_whole_text_node():
    source = "<p>Hello {{ userName }}!</p>"
    (found,) = placeholders(source)
    assert found.node_text == "Hello {{ userName }}!"
    assert found.node_text[found.start:found.end] == found.text


def test_an_arabic_line_reports_character_columns():
    source = f"<p>{ARABIC} {{{{ userName }}}}</p>"
    (found,) = placeholders(source)
    assert found.span.column == source.index("{{") + 1


def test_an_empty_document_yields_nothing():
    assert placeholders("") == ()


def test_malformed_markup_does_not_raise():
    assert isinstance(placeholders("<p><div>{{ x }}</p>"), tuple)
