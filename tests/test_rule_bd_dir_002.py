"""BD-DIR-002 -- dir contradicts lang.

The acceptance case is the conflict on line 3 of test_pages/incorrect.html.
Rule specification: docs/DETECTION_RULES.md, anchor bd-dir-002.
"""

from __future__ import annotations

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity

RULE_ID = "BD-DIR-002"


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, rule_id: str = RULE_ID):
    """Only one rule's findings.

    Needed where a fixture deliberately triggers a *different* rule, so the
    whole-report assertion would say nothing about this one. Used by the
    hand-off tests below, where BD-DIR-003 is expected to speak instead.
    """
    return tuple(
        f for f in findings_for(source) if f.rule_id == rule_id
    )


def only_finding(source: str, path: str = "page.html"):
    found = findings_for(source, path)
    assert len(found) == 1, f"expected exactly one finding, got {found}"
    return found[0]


# ====================================================== the acceptance case


def test_acceptance_case_reports_the_conflict_on_line_3(incorrect_html_path):
    """Acceptance criterion 1."""
    report = analyze([incorrect_html_path])
    assert len(report.findings) == 1

    finding = report.findings[0]
    assert finding.rule_id == RULE_ID
    assert finding.severity is Severity.ERROR
    assert finding.location.line == 3


def test_acceptance_case_location_is_exact(incorrect_html_path):
    """Acceptance criterion 2: <html lang="ar" dir="ltr"> -- dir at 17-25."""
    finding = analyze([incorrect_html_path]).findings[0]
    location = finding.location
    assert (location.line, location.column, location.end_column) == (3, 17, 25)
    assert location.end_line is None  # single line, so omitted


def test_acceptance_case_points_at_the_lang_attribute_as_related(
    incorrect_html_path,
):
    """Acceptance criterion 2: the other half of the contradiction."""
    finding = analyze([incorrect_html_path]).findings[0]
    assert len(finding.related_locations) == 1

    related = finding.related_locations[0]
    assert (related.location.line, related.location.column) == (3, 7)
    assert related.location.end_column == 15
    assert 'lang="ar"' in related.message


def test_acceptance_case_carries_an_actionable_message(incorrect_html_path):
    finding = analyze([incorrect_html_path]).findings[0]
    assert 'lang="ar"' in finding.message
    assert 'dir="ltr"' in finding.message
    assert finding.explanation and "Arabic" in finding.explanation
    assert finding.suggestion == (
        'Change dir="ltr" to dir="rtl" on the <html> element.'
    )
    assert finding.docs_anchor == "DETECTION_RULES.md#bd-dir-002"


def test_acceptance_case_metadata_matches_the_specification(
    incorrect_html_path,
):
    finding = analyze([incorrect_html_path]).findings[0]
    assert finding.category is Category.DIRECTION_DECLARATION
    assert finding.severity is Severity.ERROR
    assert finding.confidence == 0.95
    assert finding.false_positive_risk is FalsePositiveRisk.LOW


def test_acceptance_case_evidence_shows_the_reasoning(incorrect_html_path):
    evidence = analyze([incorrect_html_path]).findings[0].evidence
    assert evidence["langSubtag"] == "ar"
    assert evidence["langScriptDirection"] == "rtl"
    assert evidence["declaredDir"] == "ltr"
    assert evidence["resolvedVia"] == "language-table"


def test_acceptance_case_snippet_marks_the_attribute(incorrect_html_path):
    snippet = analyze([incorrect_html_path]).findings[0].snippet
    assert snippet is not None
    source_line, caret_line = snippet.split("\n")
    assert source_line == '<html lang="ar" dir="ltr">'
    assert caret_line == " " * 16 + "^" * 9


def test_acceptance_case_element_reference(incorrect_html_path):
    element = analyze([incorrect_html_path]).findings[0].element
    assert element is not None
    assert element.tag == "html"
    assert element.selector == "html"
    assert element.attribute == "dir"


# =============================================================== correct HTML


def test_correct_html_produces_no_findings(repo_root):
    """Acceptance criterion 3."""
    report = analyze([repo_root / "test_pages" / "correct.html"])
    assert report.findings == ()
    assert report.count(Severity.ERROR) == 0


def test_clean_corpus_has_no_errors(clean_corpus):
    """NFR-02: the precision guarantee, over the whole clean corpus."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_agreeing_attributes_do_not_fire():
    assert findings_for('<html lang="ar" dir="rtl"></html>') == ()
    assert findings_for('<html lang="he" dir="rtl"></html>') == ()
    assert findings_for('<html lang="en" dir="ltr"></html>') == ()


# ========================================================= missing attributes


def test_no_finding_when_dir_is_absent():
    """BD-DIR-001's concern, not this rule's."""
    assert findings_for('<html lang="ar"><p>x</p></html>') == ()


def test_no_finding_when_lang_is_absent():
    """BD-DIR-005's concern, not this rule's."""
    assert findings_for('<html dir="ltr"><p>x</p></html>') == ()


def test_no_finding_when_both_are_absent():
    assert findings_for("<html><p>x</p></html>") == ()


def test_no_finding_for_an_empty_attribute_value():
    assert findings_for('<html lang="" dir="ltr"></html>') == ()
    # dir="" is invalid, so BD-DIR-003 reports it; this rule must not, as an
    # empty value makes no directional claim for lang to contradict.
    assert rule_findings_for('<html lang="ar" dir=""></html>') == ()
    assert [
        f.rule_id for f in findings_for('<html lang="ar" dir=""></html>')
    ] == ["BD-DIR-003"]


def test_attributes_on_different_elements_do_not_combine():
    """The documented logic requires both attributes on the same element."""
    source = '<html lang="ar"><body><div dir="ltr">x</div></body></html>'
    assert findings_for(source) == ()


# ================================================================ dir values


def test_dir_auto_is_not_a_contradiction():
    """auto defers to the content, so it makes no contradictory claim."""
    assert findings_for('<html lang="ar" dir="auto"></html>') == ()
    assert findings_for('<html lang="en" dir="auto"></html>') == ()


def test_invalid_dir_values_are_left_to_bd_dir_003():
    """An invalid value is not a contradiction; it is BD-DIR-003's defect.

    Now that BD-DIR-003 is implemented the hand-off is observable: this rule
    stays silent and that one speaks.
    """
    for value in ("right", "left", "RTL-ish", "1"):
        source = f'<html lang="ar" dir="{value}"></html>'
        assert rule_findings_for(source) == (), value
        assert [f.rule_id for f in findings_for(source)] == [
            "BD-DIR-003"
        ], value


def test_dir_value_is_matched_case_insensitively():
    finding = only_finding('<html lang="ar" dir="LTR"></html>')
    assert finding.rule_id == RULE_ID
    assert finding.evidence["declaredDir"] == "ltr"


# ============================================================ both directions


def test_rtl_language_declared_ltr(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-002_he_lang_dir_conflict.html"
    finding = analyze([path]).findings[0]
    assert finding.location.line == 2
    assert finding.evidence["langSubtag"] == "he"
    assert finding.evidence["langScriptDirection"] == "rtl"
    assert "Hebrew" in (finding.explanation or "")


def test_ltr_language_declared_rtl(fixtures_dir):
    """The reverse contradiction, which the rule must also catch."""
    path = fixtures_dir / "positive" / "BD-DIR-002_en_declared_rtl.html"
    finding = analyze([path]).findings[0]
    assert finding.evidence["langSubtag"] == "en"
    assert finding.evidence["langScriptDirection"] == "ltr"
    assert finding.evidence["declaredDir"] == "rtl"
    assert finding.suggestion == (
        'Change dir="rtl" to dir="ltr" on the <html> element.'
    )


# ============================================== scope beyond the root element


def test_the_rule_applies_to_any_element_not_only_html(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-002_nested_element.html"
    report = analyze([path])
    assert len(report.findings) == 1

    finding = report.findings[0]
    assert finding.element.tag == "span"
    assert finding.location.line == 6
    assert "<span> element" in (finding.suggestion or "")


def test_several_conflicts_in_one_document_are_all_reported():
    source = (
        '<html lang="ar" dir="ltr">\n'
        '<body>\n'
        '<p lang="he" dir="ltr">x</p>\n'
        '<p lang="en" dir="rtl">y</p>\n'
        "</body>\n"
        "</html>\n"
    )
    found = findings_for(source)
    assert [f.location.line for f in found] == [1, 3, 4]


# ====================================================== mixed-script content


def test_mixed_arabic_hebrew_and_english_with_correct_declarations(
    fixtures_dir,
):
    """Three scripts, each region declared correctly: nothing to report."""
    path = fixtures_dir / "clean" / "clean_mixed_ar_he_en.html"
    assert analyze([path]).findings == ()


def test_transliteration_does_not_fire(fixtures_dir):
    """lang="ar-Latn" dir="ltr" is correct; the script subtag decides."""
    path = fixtures_dir / "clean" / "clean_ar_latn_transliteration.html"
    assert analyze([path]).findings == ()


def test_ambiguous_language_without_a_script_subtag_does_not_fire():
    """Documented limitation: az may be Latin or Arabic script."""
    assert findings_for('<span lang="az" dir="ltr">x</span>') == ()
    assert findings_for('<span lang="az" dir="rtl">x</span>') == ()


def test_ambiguous_language_with_a_script_subtag_does_fire():
    finding = only_finding('<span lang="az-Arab" dir="ltr">x</span>')
    assert finding.evidence["scriptSubtag"] == "arab"
    assert finding.evidence["resolvedVia"] == "script-subtag"


# ======================================================== invisible marks


def test_invisible_directional_marks_do_not_create_findings(fixtures_dir):
    """UC-09/UC-10 at the pipeline level, not just in the classifier."""
    path = fixtures_dir / "clean" / "clean_invisible_marks_only.html"
    assert analyze([path]).findings == ()


def test_an_rlm_in_the_content_does_not_change_the_rule_decision():
    """The rule reads attributes, and marks in text must not perturb it."""
    rlm = "\u200f"
    agreeing = f'<html lang="en" dir="ltr"><p>a{rlm}b</p></html>'
    assert findings_for(agreeing) == ()
    finding = only_finding(
        f'<html lang="en" dir="rtl"><p>a{rlm}b</p></html>'
    )
    assert finding.rule_id == RULE_ID


# ============================================================= robustness


def test_rtl_text_in_the_document_is_not_corrupted(incorrect_html):
    arabic = "\u062d\u062c\u0632 \u0645\u0648\u0639\u062f"
    report = analyze_source(incorrect_html, "test_pages/incorrect.html")
    assert report.findings[0].snippet is not None
    assert arabic in incorrect_html
    assert "\ufffd" not in incorrect_html


def test_malformed_markup_still_produces_the_finding():
    source = '<html lang="ar" dir="ltr">\n<body><div><p>x</div>\n</html>'
    finding = only_finding(source)
    assert finding.location.line == 1


def test_empty_document_produces_nothing():
    assert findings_for("") == ()


def test_rule_can_be_disabled(incorrect_html_path):
    options = AnalysisOptions(disabled_rules=frozenset({RULE_ID}))
    assert analyze([incorrect_html_path], options).findings == ()


def test_severity_can_be_overridden(incorrect_html_path):
    options = AnalysisOptions(
        severity_overrides={RULE_ID: Severity.WARNING}
    )
    finding = analyze([incorrect_html_path], options).findings[0]
    assert finding.severity is Severity.WARNING


def test_findings_are_deduplicated_and_ordered(incorrect_html_path):
    report = analyze([incorrect_html_path, incorrect_html_path])
    assert len(report.findings) == 1, "FR-17: one finding per rule per place"


def test_finding_id_is_stable_across_runs(incorrect_html_path):
    """NFR-05: a report can be diffed between runs."""
    first = analyze([incorrect_html_path]).findings[0]
    second = analyze([incorrect_html_path]).findings[0]
    assert first.id == second.id
    assert len(first.id) == 8


@pytest.mark.parametrize("path_name", ["correct.html", "incorrect.html"])
def test_original_fixtures_are_not_modified_by_analysis(repo_root, path_name):
    """The tool must never write to its input."""
    path = repo_root / "test_pages" / path_name
    before = path.read_bytes()
    analyze([path])
    assert path.read_bytes() == before


# ============================================ Phase 5: unresolvable languages
#
# The rule must not claim a conflict when the language's direction cannot be
# established. Before Phase 5 an unlisted language resolved to "ltr", so a
# genuinely RTL language the table did not know was reported as a conflict --
# and the message asserted it was "a left-to-right language".


@pytest.mark.parametrize("lang", ["zz", "qqq", "xyz"])
@pytest.mark.parametrize("declared", ["rtl", "ltr"])
def test_unknown_language_never_fires(lang, declared):
    source = f'<html lang="{lang}" dir="{declared}"><p>x</p></html>'
    assert findings_for(source) == ()


@pytest.mark.parametrize(
    "lang", ["syc", "heb", "ara", "urd", "pus", "uig", "div", "azb"]
)
def test_rtl_languages_given_by_three_letter_code_do_not_fire_on_rtl(lang):
    """Each of these was a false positive before Phase 5."""
    source = f'<html lang="{lang}" dir="rtl"><p>x</p></html>'
    assert findings_for(source) == ()


@pytest.mark.parametrize("lang", ["syc", "heb", "urd"])
def test_rtl_languages_given_by_three_letter_code_still_fire_on_ltr(lang):
    """Recognising them is what lets the rule report the real conflict."""
    finding = only_finding(f'<html lang="{lang}" dir="ltr"><p>x</p></html>')
    assert finding.rule_id == RULE_ID
    assert finding.evidence["langScriptDirection"] == "rtl"


def test_the_message_never_calls_an_unknown_language_left_to_right():
    """The old defect produced a finding whose text was simply false."""
    for source in [
        '<html lang="syc" dir="rtl"><p>x</p></html>',
        '<html lang="zz" dir="rtl"><p>x</p></html>',
    ]:
        for finding in findings_for(source):
            assert "a left-to-right language" not in finding.message


# ================================================ Phase 5: direction overrides
#
# "Do not introduce assumptions that all direction differences are errors."


def test_bdo_is_not_reported_because_overriding_is_its_purpose():
    source = '<p lang="ar" dir="rtl">x <bdo lang="ar" dir="ltr">y</bdo></p>'
    assert findings_for(source) == ()


def test_bdo_is_excluded_whichever_direction_it_declares():
    assert findings_for('<bdo lang="ar" dir="ltr">x</bdo>') == ()
    assert findings_for('<bdo lang="en" dir="rtl">x</bdo>') == ()


def test_bdi_is_still_reported_because_it_isolates_rather_than_overrides():
    """<bdi dir> declares a base direction, so it can still contradict."""
    finding = only_finding('<bdi lang="ar" dir="ltr">x</bdi>')
    assert finding.element.tag == "bdi"
    assert finding.severity is Severity.ERROR


def test_an_enclosing_bdo_does_not_suppress_a_conflict_on_a_child():
    """Only the element carrying the override is out of scope."""
    source = (
        '<bdo dir="ltr"><span lang="ar" dir="ltr">x</span></bdo>'
    )
    finding = only_finding(source)
    assert finding.element.tag == "span"


def test_a_bdo_without_lang_is_not_reported_either():
    assert findings_for('<bdo dir="rtl">abc</bdo>') == ()
