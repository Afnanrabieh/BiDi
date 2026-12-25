"""Tests for the SourceMap prototype, including the spike's acceptance case.

The acceptance case is the BD-DIR-002 problem on line 3 of
test_pages/incorrect.html: lang="ar" declared together with dir="ltr".
"""

from __future__ import annotations

import pytest
from bs4 import BeautifulSoup

from bidi_checker import SourceMap
from conftest import ARABIC, HEBREW

# --------------------------------------------------- the acceptance case


def test_locates_the_dir_attribute_on_line_3_of_incorrect_html(incorrect_html):
    smap = SourceMap(incorrect_html, filename="test_pages/incorrect.html")
    attr = smap.find_attribute("html", "dir")

    assert attr is not None
    assert attr.name == "dir"
    # <html lang="ar" dir="ltr">  -- dir starts at character 17 (1-based)
    full = (attr.full.line, attr.full.column, attr.full.end_column)
    assert full == (3, 17, 25)
    assert attr.full.text == 'dir="ltr"'
    assert attr.value is not None
    value = (attr.value.line, attr.value.column, attr.value.end_column)
    assert value == (3, 22, 24)
    assert attr.value.text == "ltr"


def test_locates_the_conflicting_lang_attribute(incorrect_html):
    """BD-DIR-002 reports both halves of the conflict."""
    smap = SourceMap(incorrect_html)
    lang = smap.find_attribute("html", "lang")
    assert lang is not None
    assert lang.value.text == "ar"
    assert (lang.full.line, lang.full.column) == (3, 7)


def test_acceptance_case_via_beautifulsoup_tag(incorrect_html):
    """The integration path: bs4 finds the element, SourceMap the attribute."""
    soup = BeautifulSoup(incorrect_html, "html.parser")
    tag = soup.find("html")
    smap = SourceMap(incorrect_html)

    attr = smap.attribute_of(tag, "dir")
    assert attr is not None
    assert attr.full.line == tag.sourceline == 3
    assert attr.value.text == "ltr"
    assert tag.get("lang") == "ar"  # the conflicting pair BD-DIR-002 compares


def test_snippet_marks_the_offending_attribute(incorrect_html):
    smap = SourceMap(incorrect_html)
    attr = smap.find_attribute("html", "dir")
    expected = '<html lang="ar" dir="ltr">\n' + " " * 16 + "^" * 9
    assert smap.snippet(attr.full) == expected


def test_correct_html_has_dir_rtl(correct_html):
    """The negative half of the acceptance case."""
    attr = SourceMap(correct_html).find_attribute("html", "dir")
    assert attr is not None
    assert attr.value.text == "rtl"


# --------------------------------------------------------- position basics


def test_line_and_column_round_trip():
    smap = SourceMap("abc\ndefg\nhi")
    assert smap.position_of(0) == (1, 1)
    assert smap.position_of(4) == (2, 1)
    assert smap.position_of(7) == (2, 4)
    assert smap.position_of(9) == (3, 1)
    for line, column in [(1, 1), (2, 1), (2, 4), (3, 1)]:
        assert smap.position_of(smap.offset_of(line, column)) == (line, column)


def test_line_text_strips_newline_and_cr():
    smap = SourceMap("one\r\ntwo\r\n")
    assert smap.line_text(1) == "one"
    assert smap.line_text(2) == "two"


def test_line_text_rejects_out_of_range():
    smap = SourceMap("only one line")
    with pytest.raises(IndexError):
        smap.line_text(2)


def test_line_count_matches_newlines():
    assert SourceMap("a\nb\nc").line_count == 3
    assert SourceMap("").line_count == 1


# --------------------------------------------------------- tag location


def test_find_tag_covers_the_whole_opening_tag():
    smap = SourceMap('<div class="a" id="b">text</div>')
    span = smap.find_tag("div")
    assert span.text == '<div class="a" id="b">'


def test_find_tag_does_not_match_a_longer_tag_name():
    """Searching for <p> must not match <picture>."""
    smap = SourceMap("<picture></picture>\n<p>x</p>")
    assert smap.find_tag("p").line == 2


def test_find_tag_honours_from_line():
    smap = SourceMap("<p>first</p>\n<p>second</p>\n<p>third</p>")
    assert smap.find_tag("p", from_line=2).line == 2
    assert smap.find_tag("p", from_line=3).line == 3


def test_find_tag_returns_none_when_absent():
    assert SourceMap("<p>x</p>").find_tag("table") is None


def test_tag_spanning_multiple_lines():
    source = '<html\n  lang="ar"\n  dir="ltr">\n<body></body>'
    attr = SourceMap(source).find_attribute("html", "dir")
    assert (attr.full.line, attr.full.column) == (3, 3)
    assert attr.value.text == "ltr"


def test_angle_bracket_inside_an_attribute_value_does_not_end_the_tag():
    smap = SourceMap('<div title="a > b" dir="rtl">x</div>')
    attr = smap.find_attribute("div", "dir")
    assert attr is not None
    assert attr.value.text == "rtl"


# --------------------------------------------------- attribute parsing


def test_attribute_name_inside_another_attributes_value_is_not_matched():
    """A naive str.find for 'dir=' would match the decoy inside the title."""
    source = '<p title=\'dir="rtl"\' dir="ltr">x</p>'
    attr = SourceMap(source).find_attribute("p", "dir")

    decoy_column = source.index("dir") + 1  # inside title="...", column 11
    real_column = source.rindex('dir="ltr"') + 1  # the real one, col 22

    assert attr.value.text == "ltr"
    assert attr.full.column == real_column
    assert attr.full.column != decoy_column


def test_single_quoted_values():
    attr = SourceMap("<p dir='rtl'>x</p>").find_attribute("p", "dir")
    assert attr.value.text == "rtl"
    assert attr.full.text == "dir='rtl'"


def test_unquoted_values():
    attr = SourceMap("<p dir=rtl>x</p>").find_attribute("p", "dir")
    assert attr.value.text == "rtl"


def test_valueless_attribute_has_no_value_span():
    smap = SourceMap("<input disabled dir='rtl'>")
    attrs = {a.name: a for a in smap.attributes(smap.find_tag("input"))}
    assert attrs["disabled"].value is None
    assert attrs["dir"].value.text == "rtl"


def test_attribute_names_are_matched_case_insensitively():
    smap = SourceMap('<HTML LANG="ar" DIR="RTL">')
    attr = smap.find_attribute("html", "dir")
    assert attr is not None
    assert attr.value.text == "RTL"  # value case kept; DC-09 in the plan


def test_whitespace_around_equals_sign():
    attr = SourceMap('<p dir = "rtl">x</p>').find_attribute("p", "dir")
    assert attr.value.text == "rtl"


def test_missing_attribute_returns_none():
    assert SourceMap('<p class="x">y</p>').find_attribute("p", "dir") is None


def test_all_attributes_are_enumerated_in_order():
    smap = SourceMap('<html lang="ar" dir="ltr" class="x">')
    names = [a.name for a in smap.attributes(smap.find_tag("html"))]
    assert names == ["lang", "dir", "class"]


def test_unterminated_tag_does_not_hang_or_raise():
    smap = SourceMap('<html lang="ar" dir="ltr"')
    attr = smap.find_attribute("html", "dir")
    assert attr is not None and attr.value.text == "ltr"


def test_unterminated_quote_does_not_hang_or_raise():
    smap = SourceMap('<html dir="rtl>\n<body>')
    assert smap.find_tag("html") is not None


# ------------------------------------------------- unicode column counting


def test_columns_count_characters_not_bytes_arabic():
    source = f'<p title="{ARABIC}" dir="ltr">x</p>'
    attr = SourceMap(source).find_attribute("p", "dir")
    assert attr.full.column == source.index('dir="ltr"') + 1
    assert attr.value.text == "ltr"


def test_columns_count_characters_not_bytes_hebrew():
    source = f'<p title="{HEBREW}" dir="ltr">x</p>'
    attr = SourceMap(source).find_attribute("p", "dir")
    assert attr.full.column == source.index('dir="ltr"') + 1


def test_rtl_attribute_value_is_returned_intact():
    source = f'<p title="{ARABIC}">x</p>'
    attr = SourceMap(source).find_attribute("p", "title")
    assert attr.value.text == ARABIC
    assert "\ufffd" not in attr.value.text


def test_crlf_source_reports_the_same_columns_as_lf(incorrect_html):
    lf = SourceMap(incorrect_html).find_attribute("html", "dir")
    crlf = SourceMap(
        incorrect_html.replace("\n", "\r\n")
    ).find_attribute("html", "dir")
    assert (lf.full.line, lf.full.column) == (crlf.full.line, crlf.full.column)


# ------------------------------------------------------------- find_text


def test_find_text_locates_a_literal_string():
    source = "<p>Hello {{ userName }}</p>"
    span = SourceMap(source).find_text("{{ userName }}")
    assert (span.line, span.column) == (1, source.index("{{") + 1)
    assert span.text == "{{ userName }}"


def test_find_text_returns_none_when_absent():
    assert SourceMap("<p>Hello</p>").find_text("{{ x }}") is None


def test_find_text_returns_none_for_an_empty_needle():
    assert SourceMap("<p>Hello</p>").find_text("") is None


def test_find_text_starts_at_the_given_offset():
    source = "<p>{{ x }}</p>\n<p>{{ x }}</p>\n"
    source_map = SourceMap(source)
    first = source_map.find_text("{{ x }}")
    assert first.line == 1
    offset = source_map.offset_of(first.line, first.column)
    second = source_map.find_text("{{ x }}", from_offset=offset + 1)
    assert second.line == 2


def test_find_text_spans_the_whole_needle_inclusively():
    source = "<p>{{ x }}</p>"
    span = SourceMap(source).find_text("{{ x }}")
    assert span.end_column - span.column + 1 == len("{{ x }}")
    assert span.is_single_line


def test_find_text_counts_columns_in_characters_on_an_arabic_line():
    source = f"<p>{ARABIC} {{{{ userName }}}}</p>"
    span = SourceMap(source).find_text("{{ userName }}")
    assert span.column == source.index("{{") + 1


def test_find_text_does_not_filter_by_markup_region():
    """The method is deliberately markup-blind; callers filter."""
    source = "<!-- {{ x }} --><p>{{ x }}</p>"
    span = SourceMap(source).find_text("{{ x }}")
    assert span.column == source.index("{{") + 1
