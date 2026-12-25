"""BD-DIR-003 -- invalid ``dir`` value.

Rule specification: docs/DETECTION_RULES.md, anchor bd-dir-003.
Test plan case DC-09 (``dir="RTL"`` must *not* be reported) is the deliberate
trap for a naive implementation and is covered several times below.
"""

from __future__ import annotations

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from conftest import ARABIC, HEBREW

RULE_ID = "BD-DIR-003"


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, path: str = "page.html"):
    """Only this rule's findings, so another rule firing cannot mask it."""
    return tuple(f for f in findings_for(source, path) if f.rule_id == RULE_ID)


def only_finding(source: str, path: str = "page.html"):
    found = rule_findings_for(source, path)
    assert len(found) == 1, f"expected exactly one finding, got {found}"
    return found[0]


# ========================================================== positive cases


def test_an_obviously_wrong_value_is_reported():
    finding = only_finding(f'<div dir="right">{ARABIC}</div>')
    assert finding.rule_id == RULE_ID
    assert finding.severity is Severity.ERROR


@pytest.mark.parametrize(
    "value",
    [
        "right",
        "left",
        "rtl-ish",
        "1",
        "true",
        "yes",
        "rtl ltr",
        "ltr;",
        "rtl,",
        "direction: rtl",
        "\u0631\u062a\u0644",  # the Arabic letters "rtl" transliterated
    ],
)
def test_every_invalid_value_is_reported(value):
    assert len(rule_findings_for(f'<p dir="{value}">x</p>')) == 1


def test_an_empty_value_is_reported():
    """The specification names dir="" explicitly."""
    finding = only_finding(f'<div dir="">{ARABIC}</div>')
    assert finding.evidence["isEmpty"] is True
    assert finding.evidence["declaredDir"] == ""


def test_a_valueless_attribute_is_reported_as_empty():
    """<p dir> is dir="" in HTML, so it is the same defect."""
    finding = only_finding(f"<p dir>{ARABIC}</p>")
    assert finding.evidence["isEmpty"] is True


def test_the_rule_applies_to_any_element():
    for tag in ("div", "p", "span", "section", "td", "bdi", "bdo"):
        source = f'<{tag} dir="right">x</{tag}>'
        assert len(rule_findings_for(source)) == 1, tag


def test_bdo_is_not_exempt_because_an_invalid_value_overrides_nothing():
    """BD-DIR-002 excludes <bdo>; an invalid value is wrong there too."""
    finding = only_finding(f'<bdo dir="reverse">{HEBREW}</bdo>')
    assert finding.element.tag == "bdo"


def test_the_root_element_is_reported_like_any_other():
    source = f'<html lang="ar" dir="right"><p>{ARABIC}</p></html>'
    finding = only_finding(source)
    assert finding.element.tag == "html"


# =========================================================== the location


def test_location_points_at_the_dir_attribute():
    """T3. <div dir="right">: dir starts at column 6 and ends at 16."""
    source = '<div dir="right">x</div>'
    location = only_finding(source).location
    assert (location.line, location.column, location.end_column) == (1, 6, 16)
    assert location.end_line is None
    assert source[location.column - 1:location.end_column] == 'dir="right"'


def test_location_is_correct_in_a_fixture_file(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    report = analyze([path])
    assert [f.rule_id for f in report.findings] == [RULE_ID, RULE_ID]

    first, second = report.findings
    assert first.location.file.endswith("BD-DIR-003_invalid_values.html")
    assert (first.location.line, first.location.column) == (8, 9)
    assert (second.location.line, second.location.column) == (9, 8)


def test_the_valid_dir_values_in_that_fixture_are_not_reported(fixtures_dir):
    """dir="rtl" on <html> and dir="auto" on a paragraph are both correct."""
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    reported = {f.location.line for f in analyze([path]).findings}
    assert 2 not in reported  # <html lang="ar" dir="rtl">
    assert 10 not in reported  # <p dir="auto">


def test_snippet_underlines_the_attribute():
    snippet = only_finding('<div dir="right">x</div>').snippet
    assert snippet is not None
    source_line, caret_line = snippet.split("\n")
    assert source_line == '<div dir="right">x</div>'
    assert caret_line == " " * 5 + "^" * 11


def test_single_quoted_and_unquoted_values_are_located():
    assert only_finding("<p dir='right'>x</p>").location.column == 4
    assert only_finding("<p dir=right>x</p>").location.column == 4


def test_a_multi_line_tag_is_located():
    source = '<p\n  class="a"\n  dir="right">x</p>'
    location = only_finding(source).location
    assert (location.line, location.column) == (3, 3)


def test_a_decoy_inside_another_attribute_is_not_matched():
    """A naive str.find for 'dir=' would match the decoy in the title."""
    source = '<p title=\'dir="rtl"\' dir="right">x</p>'
    location = only_finding(source).location
    assert location.column == source.rindex('dir="right"') + 1


def test_arabic_earlier_on_the_line_does_not_shift_the_column():
    """EN-04: columns are counted in characters, not bytes."""
    source = f'<p title="{ARABIC}" dir="right">x</p>'
    expected = source.index('dir="right"') + 1
    assert only_finding(source).location.column == expected


# ================================================ several on the same line


def test_two_elements_of_one_name_on_one_line_are_located_separately():
    """The parser reports only a line, so same-line twins must be indexed."""
    source = '<p dir="rtl">a</p><p dir="right">b</p>'
    location = only_finding(source).location
    assert location.column == source.index('dir="right"') + 1


def test_identical_twins_on_one_line_each_get_their_own_finding():
    source = '<p dir="right">a</p><p dir="right">b</p>'
    found = rule_findings_for(source)
    assert len(found) == 2
    assert [f.location.column for f in found] == [
        source.index('dir="right"') + 1,
        source.rindex('dir="right"') + 1,
    ]


def test_several_invalid_values_across_lines_are_all_reported():
    source = (
        '<html lang="ar" dir="right">\n'
        "<body>\n"
        '<p dir="">x</p>\n'
        '<p dir="left">y</p>\n'
        "</body>\n"
        "</html>\n"
    )
    assert [f.location.line for f in rule_findings_for(source)] == [1, 3, 4]


# ======================================================== valid values only


@pytest.mark.parametrize("value", ["ltr", "rtl", "auto"])
def test_the_three_keywords_are_not_reported(value):
    assert rule_findings_for(f'<p dir="{value}">x</p>') == ()


@pytest.mark.parametrize(
    "value", ["RTL", "LTR", "AUTO", "Rtl", "lTr", "Auto", "aUtO"]
)
def test_the_match_is_ascii_case_insensitive(value):
    """DC-09: the deliberate trap for a naive string comparison."""
    assert rule_findings_for(f'<p dir="{value}">x</p>') == ()


def test_the_uppercase_fixture_produces_no_findings(fixtures_dir):
    path = fixtures_dir / "clean" / "clean_dir_uppercase.html"
    assert analyze([path]).findings == ()


def test_an_element_without_dir_is_not_examined():
    assert rule_findings_for(f'<p lang="ar">{ARABIC}</p>') == ()


def test_the_whole_clean_corpus_produces_no_errors(clean_corpus):
    """NFR-02."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_the_acceptance_pages_are_unaffected(repo_root):
    for name in ("correct.html", "incorrect.html"):
        path = repo_root / "test_pages" / name
        found = [f for f in analyze([path]).findings if f.rule_id == RULE_ID]
        assert found == [], name


# ============================================= template interpolation exempt


@pytest.mark.parametrize(
    "value",
    [
        "{{ direction }}",
        "{{direction}}",
        "{% if rtl %}rtl{% else %}ltr{% endif %}",
        "${dir}",
        "${ props.dir }",
        "<%= direction %>",
        "<% dir %>",
        "{ dir }",
        "{dir}",
        "%s",
        "%(direction)s",
    ],
)
def test_a_templated_value_is_exempt(value):
    """The browser never sees this string; the server substitutes it."""
    assert rule_findings_for(f'<p dir="{value}">x</p>') == ()


def test_a_partially_templated_value_is_exempt():
    assert rule_findings_for('<p dir="rtl-{{ suffix }}">x</p>') == ()


def test_the_templated_fixture_produces_no_findings(fixtures_dir):
    path = fixtures_dir / "clean" / "clean_dir_templated.html"
    assert analyze([path]).findings == ()


def test_a_literal_value_that_is_not_a_placeholder_is_still_reported():
    assert len(rule_findings_for('<p dir="rtl mode">x</p>')) == 1


# ========================================================== the correction


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("right", "rtl"),
        ("Right", "rtl"),
        ("right-to-left", "rtl"),
        ("righttoleft", "rtl"),
        ("rl", "rtl"),
        ("left", "ltr"),
        ("left-to-right", "ltr"),
        ("lefttoright", "ltr"),
        ("lr", "ltr"),
        ("automatic", "auto"),
    ],
)
def test_the_nearest_valid_value_is_suggested_when_the_intent_is_obvious(
    value, expected
):
    finding = only_finding(f'<p dir="{value}">x</p>')
    assert finding.evidence["nearestValidValue"] == expected
    assert finding.suggestion == f'Change dir="{value}" to dir="{expected}".'


@pytest.mark.parametrize("value", ["1", "true", "rtl-ish", "sideways"])
def test_no_guess_is_made_when_the_intent_is_not_obvious(value):
    """A wrong guess about intent is worse than listing the keywords."""
    finding = only_finding(f'<p dir="{value}">x</p>')
    assert "nearestValidValue" not in finding.evidence
    suggestion = finding.suggestion or ""
    assert 'dir="ltr"' in suggestion
    assert 'dir="rtl"' in suggestion
    assert 'dir="auto"' in suggestion


def test_the_empty_value_suggests_removing_or_filling_the_attribute():
    suggestion = only_finding('<p dir="">x</p>').suggestion or ""
    assert "remove the attribute" in suggestion
    assert '"rtl"' in suggestion


# ============================================================= whitespace


@pytest.mark.parametrize("value", [" rtl", "rtl ", " rtl ", "\trtl\n"])
def test_surrounding_whitespace_makes_the_value_invalid(value):
    """HTML matches enumerated keywords exactly apart from ASCII case."""
    finding = only_finding(f'<p dir="{value}">x</p>')
    assert finding.evidence["nearestValidValue"] == "rtl"
    assert "whitespace" in (finding.explanation or "")


def test_a_whitespace_only_value_is_reported_as_invalid():
    finding = only_finding('<p dir="   ">x</p>')
    assert finding.evidence["isEmpty"] is False
    assert "nearestValidValue" not in finding.evidence


# ======================================================= message and metadata


def test_the_message_quotes_the_offending_value_and_the_legal_ones():
    message = only_finding('<p dir="right">x</p>').message
    assert message == (
        'dir="right" is not a valid direction. The dir attribute accepts '
        "only ltr, rtl, or auto."
    )


def test_the_empty_value_gets_its_own_message():
    assert only_finding('<p dir="">x</p>').message == (
        "The dir attribute has no value, and an empty dir is not a valid "
        "direction."
    )


def test_the_explanation_says_the_browser_ignores_the_attribute():
    explanation = only_finding('<p dir="right">x</p>').explanation or ""
    assert "ignores the attribute" in explanation
    assert "inherits its base direction" in explanation


def test_metadata_matches_the_specification():
    finding = only_finding('<p dir="right">x</p>')
    assert finding.category is Category.DIRECTION_DECLARATION
    assert finding.severity is Severity.ERROR
    assert finding.confidence == 0.95
    assert finding.false_positive_risk is FalsePositiveRisk.LOW
    assert finding.docs_anchor == "DETECTION_RULES.md#bd-dir-003"


def test_evidence_records_the_value_and_the_legal_set():
    evidence = only_finding('<p dir="right">x</p>').evidence
    assert evidence["declaredDir"] == "right"
    assert evidence["validValues"] == ["auto", "ltr", "rtl"]
    assert evidence["isEmpty"] is False


def test_the_element_reference_names_the_attribute():
    element = only_finding('<div dir="right">x</div>').element
    assert element is not None
    assert element.tag == "div"
    assert element.attribute == "dir"
    assert element.selector == "div"


def test_there_are_no_related_locations():
    """Unlike BD-DIR-002, this defect has only one half."""
    assert only_finding('<p dir="right">x</p>').related_locations == ()


# ======================================================= RTL text handling


def test_an_arabic_fixture_reports_the_invalid_value(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    finding = analyze([path]).findings[0]
    assert finding.evidence["declaredDir"] == "right"
    assert finding.snippet is not None and ARABIC in finding.snippet


def test_a_hebrew_fixture_reports_the_invalid_value(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_value_he.html"
    report = analyze([path])
    assert [f.rule_id for f in report.findings] == [RULE_ID]

    finding = report.findings[0]
    assert finding.location.line == 8
    assert finding.evidence["declaredDir"] == "Right-To-Left"
    assert finding.evidence["nearestValidValue"] == "rtl"


def test_mixed_arabic_hebrew_and_english_on_one_line():
    source = (
        f'<p dir="rtl">{ARABIC} '
        f'<span dir="right">{HEBREW}</span> '
        f'<span dir="ltr">English</span></p>'
    )
    found = rule_findings_for(source)
    assert len(found) == 1
    assert found[0].element.tag == "span"
    assert found[0].location.column == source.index('dir="right"') + 1


def test_rtl_text_survives_the_pipeline_uncorrupted():
    """T7."""
    finding = only_finding(f'<p dir="right">{ARABIC}{HEBREW}</p>')
    assert ARABIC in (finding.snippet or "")
    assert "\ufffd" not in (finding.snippet or "")


def test_an_rtl_value_written_in_arabic_letters_is_reported():
    """Not a keyword, so the browser ignores it."""
    finding = only_finding('<p dir="\u064a\u0645\u064a\u0646">x</p>')
    assert "nearestValidValue" not in finding.evidence


# ====================================================== interaction, 001/002


def test_an_invalid_dir_on_html_does_not_also_raise_bd_dir_001():
    """Present-but-invalid is this rule's defect alone."""
    source = f'<html lang="ar" dir="right"><p>{ARABIC}</p></html>'
    assert [f.rule_id for f in findings_for(source)] == [RULE_ID]


def test_an_invalid_dir_does_not_also_raise_bd_dir_002():
    """An invalid value makes no directional claim for lang to contradict."""
    source = f'<p lang="ar" dir="left">{ARABIC}</p>'
    assert [f.rule_id for f in findings_for(source)] == [RULE_ID]


def test_a_valid_but_contradictory_dir_is_bd_dir_002s_defect():
    source = f'<p lang="ar" dir="ltr">{ARABIC}</p>'
    assert [f.rule_id for f in findings_for(source)] == ["BD-DIR-002"]


# ============================================= configuration and suppression


def test_the_rule_can_be_disabled(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    options = AnalysisOptions(disabled_rules=frozenset({RULE_ID}))
    assert analyze([path], options).findings == ()


def test_the_severity_can_be_overridden(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    options = AnalysisOptions(severity_overrides={RULE_ID: Severity.WARNING})
    report = analyze([path], options)
    assert all(f.severity is Severity.WARNING for f in report.findings)


def test_a_suppression_comment_silences_the_finding():
    source = (
        f"<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        f'<p dir="right">{ARABIC}</p>\n'
    )
    assert rule_findings_for(source) == ()


def test_a_suppression_comment_silences_only_its_own_line():
    source = (
        f"<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        f'<p dir="right">{ARABIC}</p>\n'
        f'<p dir="left">{ARABIC}</p>\n'
    )
    assert [f.location.line for f in rule_findings_for(source)] == [3]


# =============================================================== edge cases


def test_an_empty_document_produces_nothing():
    assert findings_for("") == ()


def test_malformed_markup_still_produces_the_finding():
    source = '<div dir="right"><p>x</div>'
    assert only_finding(source).location.line == 1


def test_an_uppercase_attribute_name_is_matched():
    """HTML attribute names are case-insensitive."""
    finding = only_finding('<p DIR="right">x</p>')
    assert finding.evidence["declaredDir"] == "right"
    assert finding.location.column == 4


def test_an_html_entity_in_the_value_is_decoded_before_comparison():
    """&#114;tl decodes to rtl, which a browser accepts."""
    assert rule_findings_for('<p dir="&#114;tl">x</p>') == ()


def test_a_very_long_value_is_reported_without_truncation():
    value = "x" * 500
    finding = only_finding(f'<p dir="{value}">x</p>')
    assert finding.evidence["declaredDir"] == value


def test_findings_are_deduplicated(fixtures_dir):
    """FR-17."""
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    assert len(analyze([path, path]).findings) == 2


def test_the_finding_id_is_stable_across_runs(fixtures_dir):
    """NFR-05."""
    path = fixtures_dir / "positive" / "BD-DIR-003_invalid_values.html"
    first = [f.id for f in analyze([path]).findings]
    second = [f.id for f in analyze([path]).findings]
    assert first == second
