"""The shared bidirectional-control scanner.

Infrastructure behind BD-UNI-001 and BD-UNI-002: docs/DETECTION_RULES.md
anchors bd-uni-001 and bd-uni-002. Tested on its own because both rules
depend on it answering one question correctly -- "what kind of markup is this
offset inside?" -- and a wrong answer there is a wrong finding in both rules.
"""

from __future__ import annotations

import pytest

from bidi_checker.context.control_scan import (
    LEGACY_CONTROLS,
    OVERRIDE_CONTROLS,
    ControlForm,
    RegionKind,
    control_abbreviation,
    control_name,
    has_balanced_controls,
    regions_of,
    scan_controls,
)
from bidi_checker.sourcemap import SourceMap

LRE = "\u202a"
RLE = "\u202b"
PDF = "\u202c"
LRO = "\u202d"
RLO = "\u202e"
LRI = "\u2066"
RLI = "\u2067"
FSI = "\u2068"
PDI = "\u2069"
RLM = "\u200f"

ALL_TARGETS = LEGACY_CONTROLS | OVERRIDE_CONTROLS


def scan(source: str, wanted=ALL_TARGETS, escaped: bool = False):
    return scan_controls(
        source, wanted, SourceMap(source), include_escaped=escaped
    )


def kinds_at(source: str, offset: int) -> RegionKind:
    for region in regions_of(source):
        if region.contains(offset):
            return region.kind
    return RegionKind.TEXT


# ==================================================== character vocabulary


def test_legacy_controls_are_exactly_the_five_specified_codepoints():
    assert LEGACY_CONTROLS == frozenset({LRE, RLE, PDF, LRO, RLO})


def test_override_controls_are_only_the_two_overrides():
    """An embedding nests a run; only an override can spoof order."""
    assert OVERRIDE_CONTROLS == frozenset({LRO, RLO})


@pytest.mark.parametrize(
    "char,name",
    [
        (LRE, "LEFT-TO-RIGHT EMBEDDING"),
        (RLE, "RIGHT-TO-LEFT EMBEDDING"),
        (PDF, "POP DIRECTIONAL FORMATTING"),
        (LRO, "LEFT-TO-RIGHT OVERRIDE"),
        (RLO, "RIGHT-TO-LEFT OVERRIDE"),
    ],
)
def test_control_names_come_from_the_unicode_database(char, name):
    assert control_name(char) == name


@pytest.mark.parametrize(
    "char,abbreviation",
    [
        (LRE, "LRE"),
        (RLE, "RLE"),
        (PDF, "PDF"),
        (LRO, "LRO"),
        (RLO, "RLO"),
    ],
)
def test_abbreviations_come_from_the_bidi_class(char, abbreviation):
    """For U+202A-U+202E the bidi class is the conventional abbreviation."""
    assert control_abbreviation(char) == abbreviation


# ================================================================= lexing


def test_plain_text_is_one_text_region():
    regions = regions_of("hello world")
    assert [r.kind for r in regions] == [RegionKind.TEXT]


def test_an_empty_document_still_yields_one_region():
    """NFR-03: no input may crash the analyser, not even an empty file."""
    regions = regions_of("")
    assert len(regions) == 1
    assert regions[0].kind is RegionKind.TEXT
    assert (regions[0].start, regions[0].end) == (0, 0)


def test_an_empty_document_yields_no_occurrences():
    assert scan("") == ()
    assert has_balanced_controls("") is False


def test_a_comment_is_its_own_region():
    source = "<p>a</p><!-- note -->"
    assert kinds_at(source, source.index("note")) is RegionKind.COMMENT


def test_an_attribute_value_is_its_own_region():
    source = '<a href="/x">text</a>'
    assert kinds_at(source, source.index("/x")) is RegionKind.ATTRIBUTE_VALUE


def test_an_attribute_region_records_its_name_and_element():
    source = '<img src="pic.png" alt="a">'
    regions = [
        r for r in regions_of(source)
        if r.kind is RegionKind.ATTRIBUTE_VALUE
    ]
    assert [(r.element, r.attribute) for r in regions] == [
        ("img", "src"),
        ("img", "alt"),
    ]


def test_attribute_quotes_are_outside_the_value_region():
    source = '<a href="x">t</a>'
    region = next(
        r for r in regions_of(source)
        if r.kind is RegionKind.ATTRIBUTE_VALUE
    )
    assert source[region.start:region.end] == "x"


def test_single_quoted_attribute_values_are_recognised():
    source = "<a href='/y'>t</a>"
    assert kinds_at(source, source.index("/y")) is RegionKind.ATTRIBUTE_VALUE


def test_text_inside_an_anchor_knows_the_anchor_is_open():
    source = "<p><a href='/x'>label</a></p>"
    region = next(
        r for r in regions_of(source)
        if r.contains(source.index("label"))
    )
    assert region.kind is RegionKind.TEXT
    assert region.is_inside("a")


def test_text_outside_an_anchor_does_not_claim_one_is_open():
    source = "<p><a href='/x'>label</a>after</p>"
    region = next(
        r for r in regions_of(source)
        if r.contains(source.index("after"))
    )
    assert not region.is_inside("a")


def test_a_script_body_is_raw_text_and_its_angle_brackets_are_not_tags():
    """A comparison inside a script must not be lexed as markup."""
    source = '<script>if (a < b) { t = "<p>"; }</script><p>x</p>'
    assert kinds_at(source, source.index("a < b")) is RegionKind.RAW_TEXT
    # The real <p> after the script is still a tag.
    assert kinds_at(source, source.rindex("<p>")) is RegionKind.TAG


def test_a_style_body_is_raw_text():
    source = "<style>.a { color: red; }</style>"
    assert kinds_at(source, source.index("color")) is RegionKind.RAW_TEXT


def test_a_doctype_is_not_text():
    source = "<!DOCTYPE html>\n<p>x</p>"
    assert kinds_at(source, source.index("DOCTYPE")) is RegionKind.DOCTYPE


def test_void_elements_do_not_stay_open():
    source = "<p><br>text</p>"
    region = next(
        r for r in regions_of(source) if r.contains(source.index("text"))
    )
    assert "br" not in region.open_elements


def test_a_self_closing_tag_does_not_stay_open():
    source = "<div><span/>text</div>"
    region = next(
        r for r in regions_of(source) if r.contains(source.index("text"))
    )
    assert "span" not in region.open_elements


def test_the_lex_cache_does_not_confuse_two_documents():
    """regions_of is memoised on its input; the key must be the whole text."""
    a = "<!-- x -->"
    b = '<a href="x">y</a>'
    first = regions_of(a)
    second = regions_of(b)
    assert first[0].kind is RegionKind.COMMENT
    assert any(r.kind is RegionKind.ATTRIBUTE_VALUE for r in second)
    # And re-asking for the first still gives the first.
    assert regions_of(a) == first


def test_the_lex_cache_returns_equal_results_on_repeat():
    source = '<p class="a">t<!--c--></p>'
    assert regions_of(source) == regions_of(source)


def test_regions_tile_the_whole_document_without_gaps():
    source = '<!DOCTYPE html><p class="a">t<!--c--></p><script>x</script>'
    regions = regions_of(source)
    assert regions[0].start == 0
    assert regions[-1].end == len(source)
    for earlier, later in zip(regions, regions[1:]):
        assert earlier.end == later.start


# ------------------------------------------------------- malformed input


@pytest.mark.parametrize(
    "source",
    [
        "<!-- unterminated comment",
        "<a href='unterminated",
        "<p>text",
        "<<<>>>",
        "<",
        "</>",
        "<script>never closed",
        "a < b and c > d",
    ],
)
def test_malformed_markup_lexes_without_raising(source):
    """NFR-03. The lexer degrades; it never raises."""
    regions = regions_of(source)
    assert regions[-1].end == len(source)


def test_an_unterminated_comment_runs_to_end_of_file():
    source = "<p>a</p><!-- note " + RLO
    assert kinds_at(source, len(source) - 1) is RegionKind.COMMENT


# =============================================================== scanning


def test_a_control_in_plain_text_is_found():
    found = scan(f"<p>a{RLO}b</p>")
    assert [o.char for o in found] == [RLO]


def test_every_legacy_control_is_found():
    source = LRE + RLE + PDF + LRO + RLO
    assert len(scan(source)) == 5


def test_isolate_controls_are_not_scanned_as_legacy_controls():
    source = LRI + RLI + FSI + PDI
    assert scan(source) == ()


def test_directional_marks_are_not_scanned_as_legacy_controls():
    assert scan(f"price 100{RLM} USD") == ()


def test_occurrences_are_returned_in_document_order():
    source = f"a{RLO}b{LRE}c{PDF}"
    columns = [o.span.column for o in scan(source)]
    assert columns == sorted(columns)


def test_a_control_at_offset_zero_is_found_at_column_one():
    found = scan(RLO + "text")
    assert (found[0].span.line, found[0].span.column) == (1, 1)


def test_a_control_at_end_of_file_is_found():
    source = "text" + RLO
    found = scan(source)
    assert found[0].span.column == 5


def test_two_controls_on_one_line_get_distinct_columns():
    source = f"<p>{RLE}a{PDF}</p>"
    columns = [o.span.column for o in scan(source)]
    assert columns == [4, 6]
    assert len(set(columns)) == 2


def test_columns_are_character_based_not_byte_based():
    """Arabic is multi-byte in UTF-8; columns count characters."""
    arabic = "\u0627\u0644\u0646\u0635"
    found = scan(f"<p>{arabic}{RLO}</p>")
    assert found[0].span.column == 4 + len(arabic)


def test_line_numbers_are_one_based_and_count_newlines():
    source = f"line1\nline2\n<p>{RLO}</p>"
    found = scan(source)
    assert (found[0].span.line, found[0].span.column) == (3, 4)


def test_the_span_text_is_the_character_itself():
    found = scan(f"a{RLO}b")
    assert found[0].span.text == RLO


def test_wanted_restricts_the_scan():
    source = LRE + RLO
    assert [o.char for o in scan(source, OVERRIDE_CONTROLS)] == [RLO]


# -------------------------------------------------------- region linkage


def test_an_occurrence_in_an_attribute_reports_the_attribute():
    found = scan(f'<a href="/x{RLO}y">t</a>')
    region = found[0].region
    assert region.kind is RegionKind.ATTRIBUTE_VALUE
    assert (region.element, region.attribute) == ("a", "href")


def test_an_occurrence_in_a_comment_reports_the_comment():
    found = scan(f"<!-- {RLO} -->")
    assert found[0].region.kind is RegionKind.COMMENT


def test_an_occurrence_in_a_script_body_is_still_found():
    """Test plan EC-11: script bodies are scanned by the control rules."""
    found = scan(f'<script>var s = "{RLO}";</script>')
    assert len(found) == 1
    assert found[0].region.kind is RegionKind.RAW_TEXT


# ------------------------------------------------------------- escaping


def test_escaped_forms_are_ignored_by_default():
    assert scan("&#x202E;") == ()


@pytest.mark.parametrize(
    "entity", ["&#x202E;", "&#X202E;", "&#8238;"]
)
def test_html_entities_are_found_when_requested(entity):
    found = scan(f"<p>{entity}</p>", OVERRIDE_CONTROLS, escaped=True)
    assert [o.char for o in found] == [RLO]
    assert found[0].form is ControlForm.HTML_ENTITY


def test_an_entity_span_covers_the_whole_escape():
    source = "<p>&#x202E;</p>"
    found = scan(source, OVERRIDE_CONTROLS, escaped=True)
    assert found[0].span.text == "&#x202E;"
    assert found[0].span.column == 4


def test_the_decimal_entity_for_lro_is_decoded():
    found = scan("&#8237;", OVERRIDE_CONTROLS, escaped=True)
    assert [o.char for o in found] == [LRO]


def test_an_unrelated_entity_is_not_reported():
    found = scan("&#x200F;&amp;&#65;", ALL_TARGETS, escaped=True)
    assert found == ()


def test_an_out_of_range_numeric_entity_does_not_raise():
    assert scan("&#x110000;&#99999999;", ALL_TARGETS, escaped=True) == ()


def test_a_css_escape_inside_a_style_element_is_found():
    source = '<style>.a::after { content: "\\202e"; }</style>'
    found = scan(source, OVERRIDE_CONTROLS, escaped=True)
    assert [o.form for o in found] == [ControlForm.CSS_ESCAPE]


def test_a_css_escape_inside_a_style_attribute_is_found():
    source = '<p style="content: \'\\202e\'">x</p>'
    found = scan(source, OVERRIDE_CONTROLS, escaped=True)
    assert [o.form for o in found] == [ControlForm.CSS_ESCAPE]


def test_a_backslash_sequence_in_ordinary_text_is_not_a_css_escape():
    """Outside CSS a backslash is a literal character, not an escape."""
    found = scan("<p>path\\202e</p>", OVERRIDE_CONTROLS, escaped=True)
    assert found == ()


def test_a_backslash_sequence_in_a_non_style_attribute_is_not_an_escape():
    found = scan('<a href="\\202e">t</a>', OVERRIDE_CONTROLS, escaped=True)
    assert found == ()


def test_a_backslash_sequence_in_a_script_body_is_not_a_css_escape():
    source = '<script>var s = "\\202e";</script>'
    assert scan(source, OVERRIDE_CONTROLS, escaped=True) == ()


def test_literal_and_escaped_occurrences_are_merged_in_document_order():
    source = f"<p>&#x202E;{RLO}</p>"
    found = scan(source, OVERRIDE_CONTROLS, escaped=True)
    assert [o.form for o in found] == [
        ControlForm.HTML_ENTITY,
        ControlForm.LITERAL,
    ]


def test_is_escaped_distinguishes_the_forms():
    source = f"<p>&#x202E;{RLO}</p>"
    found = scan(source, OVERRIDE_CONTROLS, escaped=True)
    assert [o.is_escaped for o in found] == [True, False]


def test_codepoint_is_rendered_in_the_u_plus_form():
    found = scan(RLO)
    assert found[0].codepoint == "U+202E"


# ================================================================ balance


def test_a_file_with_no_controls_is_not_balanced():
    """"Balanced" requires at least one matched pair, not merely no error."""
    assert has_balanced_controls("plain text") is False


@pytest.mark.parametrize(
    "source",
    [
        f"a{RLO}b{PDF}c",
        f"a{LRO}b{PDF}c",
        f"a{LRE}b{PDF}c",
        f"a{RLE}b{PDF}c",
        f"a{LRI}b{PDI}c",
        f"a{RLI}b{PDI}c",
        f"a{FSI}b{PDI}c",
        f"{RLE}{LRE}x{PDF}{PDF}",
        f"{RLI}a{RLO}b{PDF}c{PDI}",
    ],
)
def test_balanced_control_usage_is_recognised(source):
    assert has_balanced_controls(source) is True


@pytest.mark.parametrize(
    "source",
    [
        f"a{RLO}b",
        f"a{PDF}b",
        f"a{LRI}b",
        f"a{PDI}b",
        f"{RLE}{LRE}x{PDF}",
        f"{RLO}a{PDF}b{RLO}",
    ],
)
def test_unbalanced_control_usage_is_rejected(source):
    assert has_balanced_controls(source) is False


def test_isolates_and_embeddings_are_counted_separately():
    """A PDI must not close an embedding, nor a PDF an isolate."""
    assert has_balanced_controls(RLO + PDI) is False
    assert has_balanced_controls(RLI + PDF) is False
