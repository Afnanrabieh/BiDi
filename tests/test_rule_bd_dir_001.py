"""BD-DIR-001 -- missing ``dir`` on ``<html>`` with RTL content.

Rule specification: docs/DETECTION_RULES.md, anchor bd-dir-001.
Test matrix: docs/TEST_PLAN.md section 5.

These tests assert the *documented* behaviour: the thresholds the
specification names, the conditions it says must all hold, and each
limitation it claims. A limitation without a test is a claim, not a property
(TEST_PLAN section 5).
"""

from __future__ import annotations

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from conftest import ARABIC, HEBREW

RULE_ID = "BD-DIR-001"

# Three strong RTL characters exactly: the documented threshold N.
THREE_RTL = "\u05e9\u05dc\u05d5"  # Hebrew shin, lamed, vav
TWO_RTL = "\u05e9\u05dc"


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, path: str = "page.html"):
    """Only this rule's findings, so another rule firing cannot mask it."""
    return tuple(f for f in findings_for(source, path) if f.rule_id == RULE_ID)


def only_finding(source: str, path: str = "page.html"):
    found = rule_findings_for(source, path)
    assert len(found) == 1, f"expected exactly one finding, got {found}"
    return found[0]


def document(body: str, html_attrs: str = ' lang="ar"') -> str:
    """A minimal well-formed document; <html> opens on line 2.

    Deliberately without a <title>: the title *is* page content for this rule
    (see the dedicated test), so a Latin one would quietly add strong LTR
    characters to every count asserted below.
    """
    return (
        "<!DOCTYPE html>\n"
        f"<html{html_attrs}>\n"
        '<head><meta charset="UTF-8"></head>\n'
        "<body>\n"
        f"{body}\n"
        "</body>\n"
        "</html>\n"
    )


# ========================================================= positive, Arabic


def test_arabic_page_without_dir_is_reported(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    report = analyze([path])
    assert len(report.findings) == 1

    finding = report.findings[0]
    assert finding.rule_id == RULE_ID
    assert finding.severity is Severity.ERROR


def test_arabic_fixture_location_is_the_html_tag(fixtures_dir):
    """T3: the finding points at <html lang="ar"> on line 2, columns 1-16."""
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    location = analyze([path]).findings[0].location

    assert location.file.endswith("BD-DIR-001_missing_dir_ar.html")
    assert (location.line, location.column) == (2, 1)
    assert location.end_column == 16  # len('<html lang="ar">')
    assert location.end_line is None  # single line, so omitted


def test_arabic_fixture_snippet_underlines_the_whole_tag(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    snippet = analyze([path]).findings[0].snippet
    assert snippet is not None

    source_line, caret_line = snippet.split("\n")
    assert source_line == '<html lang="ar">'
    assert caret_line == "^" * 16


# ========================================================= positive, Hebrew


def test_hebrew_page_without_dir_is_reported(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_he.html"
    report = analyze([path])
    assert [f.rule_id for f in report.findings] == [RULE_ID]
    assert report.findings[0].location.line == 2
    assert report.findings[0].evidence["rootLang"] == "he"


def test_hebrew_class_r_counts_as_strongly_right_to_left():
    """Hebrew is bidi class R, Arabic is AL; both must count."""
    finding = only_finding(document(f"<p>{HEBREW}</p>"))
    assert finding.evidence["strongRtlCount"] == len(HEBREW)


# ======================================= positive, mixed Arabic and Hebrew


def test_two_rtl_scripts_in_one_page_are_reported_once(fixtures_dir):
    """The tool must not assume a single RTL script per document."""
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar_he.html"
    report = analyze([path])
    assert [f.rule_id for f in report.findings] == [RULE_ID]


def test_arabic_and_hebrew_counts_are_summed():
    source = document(f"<p>{ARABIC}</p>\n<p>{HEBREW}</p>")
    finding = only_finding(source)
    expected = sum(1 for c in ARABIC + HEBREW if not c.isspace())
    assert finding.evidence["strongRtlCount"] == expected


def test_a_document_with_no_lang_at_all_is_still_reported():
    """The rule reads content, not lang.

    BD-DIR-005 is the rule that reports the missing lang.
    """
    finding = only_finding(document(f"<p>{ARABIC}</p>", html_attrs=""))
    assert "rootLang" not in finding.evidence


# ============================================================ the finding


def test_message_names_the_defect():
    finding = only_finding(document(f"<p>{ARABIC}</p>"))
    assert finding.message == (
        "Document contains right-to-left text but the <html> element has "
        "no dir attribute."
    )


def test_explanation_gives_the_counts_and_the_consequence():
    finding = only_finding(document(f"<p>{ARABIC}</p>"))
    explanation = finding.explanation or ""
    assert "right-to-left" in explanation
    assert "base direction defaults to left-to-right" in explanation
    assert str(finding.evidence["strongRtlCount"]) in explanation


def test_suggestion_is_actionable_and_names_the_alternative():
    finding = only_finding(document(f"<p>{ARABIC}</p>"))
    assert finding.suggestion == (
        'Add dir="rtl" to the <html> element. If the document is not '
        "mainly right-to-left, declare dir on the element that wraps the "
        "right-to-left content instead."
    )


def test_metadata_matches_the_specification():
    finding = only_finding(document(f"<p>{ARABIC}</p>"))
    assert finding.category is Category.DIRECTION_DECLARATION
    assert finding.severity is Severity.ERROR
    assert finding.confidence == 0.9
    assert finding.false_positive_risk is FalsePositiveRisk.LOW
    assert finding.docs_anchor == "DETECTION_RULES.md#bd-dir-001"


def test_element_reference_names_the_root_and_no_attribute():
    """The defect is an absent attribute, so there is none to point at."""
    element = only_finding(document(f"<p>{ARABIC}</p>")).element
    assert element is not None
    assert element.tag == "html"
    assert element.selector == "html"
    assert element.attribute is None


def test_evidence_shows_the_counts_and_the_thresholds():
    evidence = only_finding(document(f"<p>{ARABIC} abc</p>")).evidence
    assert evidence["strongRtlCount"] == 7  # ARABIC without its space
    assert evidence["strongLtrCount"] == 3
    assert evidence["rtlShare"] == round(7 / 10, 3)
    assert evidence["minimumStrongRtl"] == 3
    assert evidence["minimumRtlShare"] == 0.5
    assert evidence["rootLang"] == "ar"


def test_related_locations_point_at_lang_and_at_the_rtl_text():
    finding = only_finding(document(f"<p>{ARABIC}</p>"))
    assert len(finding.related_locations) == 2

    lang, content = finding.related_locations
    assert (lang.location.line, lang.location.column) == (2, 7)
    assert 'lang="ar"' in lang.message
    assert (content.location.line, content.location.column) == (5, 1)
    assert content.message == "Right-to-left text appears here."


def test_related_location_for_lang_is_omitted_when_lang_is_absent():
    finding = only_finding(document(f"<p>{ARABIC}</p>", html_attrs=""))
    assert len(finding.related_locations) == 1
    assert finding.related_locations[0].message.startswith("Right-to-left")


# ============================================================== thresholds


def test_three_strong_rtl_characters_reach_the_threshold():
    assert len(rule_findings_for(document(f"<p>{THREE_RTL}</p>"))) == 1


def test_two_strong_rtl_characters_do_not():
    """N defaults to 3, so two is below the documented threshold."""
    assert rule_findings_for(document(f"<p>{TWO_RTL}</p>")) == ()


def test_a_bare_majority_of_strong_characters_fires():
    source = document(f"<p>{THREE_RTL}ab</p>")  # 3 rtl, 2 ltr -> 0.6
    assert len(rule_findings_for(source)) == 1


def test_an_even_split_does_not_fire():
    """Documented: the share must *exceed* 0.5, so 50/50 stays silent."""
    source = document(f"<p>{THREE_RTL}abc</p>")  # 3 rtl, 3 ltr -> 0.5
    assert rule_findings_for(source) == ()


def test_a_minority_of_rtl_characters_does_not_fire():
    source = document(f"<p>Book an appointment: {ARABIC}</p>")
    assert rule_findings_for(source) == ()


def test_an_english_page_quoting_arabic_is_not_reported(fixtures_dir):
    """The documented false positive this rule must not produce."""
    path = fixtures_dir / "clean" / "clean_en_quoting_arabic.html"
    assert analyze([path]).findings == ()


def test_an_arabic_page_full_of_latin_brand_names_is_missed():
    """A **known false negative**, pinned so it cannot change unnoticed.

    This page needs dir="rtl" and does not get a finding. Latin brand names
    are longer in characters than the Arabic around them, so the share falls
    to 0.41 and the rule stays silent. Counting characters under-weights
    Arabic, whose words are shorter than their English glosses.

    The threshold is not loosened to fix it: NFR-01 says a rule reporting
    Error must be trustworthy when it speaks, and this project states that a
    missed detection is the better failure. Documented under BD-DIR-001 in
    docs/DETECTION_RULES.md as the rule's main false negative.
    """
    source = document(
        f"<h1>{ARABIC}</h1>\n"
        f"<p>{ARABIC} {ARABIC} Google Maps, WhatsApp, iPhone 15 Pro Max</p>"
    )
    finding_free = rule_findings_for(source)
    assert finding_free == (), (
        "the false negative has changed; update the documentation with it"
    )


# ====================================================== dir already present


@pytest.mark.parametrize("value", ["rtl", "ltr", "auto", "RTL", "Auto"])
def test_no_finding_when_html_carries_a_valid_dir(value):
    attrs = f' lang="ar" dir="{value}"'
    assert rule_findings_for(document(f"<p>{ARABIC}</p>", attrs)) == ()


@pytest.mark.parametrize("value", ["", "right", "rtl-ish"])
def test_an_invalid_dir_on_html_is_bd_dir_003s_defect_not_this_rules(value):
    """Present-but-wrong is reported once, by the rule that owns it."""
    attrs = f' lang="ar" dir="{value}"'
    source = document(f"<p>{ARABIC}</p>", attrs)
    assert rule_findings_for(source) == ()
    assert [f.rule_id for f in findings_for(source)] == ["BD-DIR-003"]


def test_a_valueless_dir_on_html_also_stops_this_rule():
    source = document(f"<p>{ARABIC}</p>", html_attrs=" lang=\"ar\" dir")
    assert rule_findings_for(source) == ()


def test_clean_dir_uppercase_fixture_produces_nothing(fixtures_dir):
    """DC-09 at the pipeline level."""
    path = fixtures_dir / "clean" / "clean_dir_uppercase.html"
    assert analyze([path]).findings == ()


# =============================== direction declared below the root element


def test_dir_on_body_stops_the_rule():
    """BD-DIR-004's defect: a Warning there, never an Error here."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        f'<body dir="rtl"><h1>{ARABIC}</h1></body>\n'
        "</html>\n"
    )
    assert rule_findings_for(source) == ()


def test_dir_on_a_wrapper_holding_all_the_rtl_text_stops_the_rule():
    source = document(f'<div dir="rtl"><p>{ARABIC}</p></div>')
    assert rule_findings_for(source) == ()


def test_dir_auto_on_the_wrapper_also_stops_the_rule():
    """auto resolves from the content, so the run is directed."""
    source = document(f'<div dir="auto"><p>{ARABIC}</p></div>')
    assert rule_findings_for(source) == ()


def test_an_invalid_dir_on_the_wrapper_does_not_stop_the_rule():
    """A browser ignores the value, so the text really is undirected."""
    source = document(f'<div dir="right"><p>{ARABIC}</p></div>')
    assert len(rule_findings_for(source)) == 1


def test_undirected_rtl_outside_a_directed_wrapper_is_still_counted():
    source = document(
        f'<div dir="rtl"><p>{ARABIC}</p></div>\n<p>{HEBREW}</p>'
    )
    finding = only_finding(source)
    assert finding.evidence["strongRtlCount"] == len(HEBREW)


# =================================================== CSS declares it instead


def test_css_direction_on_root_stops_the_rule(fixtures_dir):
    """TEST_PLAN: 0 BD-DIR-001; BD-INH-002 is the rule for this markup."""
    path = fixtures_dir / "clean" / "clean_css_direction_root.html"
    assert analyze([path]).findings == ()


def test_css_direction_on_body_stops_the_rule(fixtures_dir):
    """0 BD-DIR-001: the base direction is declared, just not on the root.

    Narrowed from a whole-report assertion to this rule, which is what the
    test's name always claimed, now that BD-DIR-004 exists and reports the
    hand-off below. This is the same correction TEST_PLAN.md records for the
    two whole-report assertions in the BD-DIR-002 module.
    """
    path = fixtures_dir / "clean" / "clean_css_direction_body.html"
    findings = analyze([path]).findings
    assert [f for f in findings if f.rule_id == RULE_ID] == []


def test_css_direction_on_body_hands_off_to_bd_dir_004(fixtures_dir):
    """The other half: direction on body is below the root, so 004 reports.

    Asserting the hand-off rather than silence is what keeps the pair honest
    -- this markup has a real defect and some rule must name it.
    """
    path = fixtures_dir / "clean" / "clean_css_direction_body.html"
    findings = analyze([path]).findings
    handed_off = [f for f in findings if f.rule_id == "BD-DIR-004"]
    assert len(handed_off) == 1
    assert handed_off[0].severity is Severity.WARNING
    assert handed_off[0].evidence["declaredVia"] == "css"


@pytest.mark.parametrize("selector", ["html", ":root", "body", "html body"])
def test_css_direction_on_each_root_selector_stops_the_rule(selector):
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        f"<head><style>{selector} {{ direction: rtl; }}</style></head>\n"
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert rule_findings_for(source) == ()


def test_css_direction_inside_a_media_query_stops_the_rule():
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        "<head><style>@media screen { body { direction: rtl; } }"
        "</style></head>\n"
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert rule_findings_for(source) == ()


def test_a_style_attribute_on_html_stops_the_rule():
    source = document(
        f"<p>{ARABIC}</p>",
        html_attrs=' lang="ar" style="direction: rtl"',
    )
    assert rule_findings_for(source) == ()


def test_css_direction_on_an_unrelated_selector_does_not_stop_the_rule():
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        "<head><style>.card { direction: rtl; }</style></head>\n"
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


def test_a_class_named_like_the_root_does_not_stop_the_rule():
    """`.body-text` is not `body`."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        "<head><style>.body-text { direction: rtl; }</style></head>\n"
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


def test_css_on_the_root_without_direction_does_not_stop_the_rule():
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        "<head><style>body { text-align: right; }</style></head>\n"
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


def test_a_direction_declaration_inside_a_css_comment_is_not_a_declaration():
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        "<head><style>body { /* direction: rtl; */ color: red; }"
        "</style></head>\n"
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


def test_an_external_stylesheet_is_not_loaded_so_the_rule_still_fires():
    """Documented limitation: the cascade is not resolved (FR-08, no I/O)."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        '<head><link rel="stylesheet" href="rtl.css"></head>\n'
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


# ======================================================== invisible marks


def test_an_rlm_alone_is_not_rtl_content(fixtures_dir):
    """UC-09: U+200F is bidi class R but must not count."""
    path = fixtures_dir / "clean" / "clean_rlm_only_no_root_dir.html"
    assert analyze([path]).findings == ()


@pytest.mark.parametrize(
    "mark",
    [
        "\u200f",  # RIGHT-TO-LEFT MARK, class R
        "\u061c",  # ARABIC LETTER MARK, class AL
        "\u202b",  # RIGHT-TO-LEFT EMBEDDING
        "\u202e",  # RIGHT-TO-LEFT OVERRIDE
        "\u2067",  # RIGHT-TO-LEFT ISOLATE
    ],
)
def test_no_count_of_directional_marks_reaches_the_threshold(mark):
    """UC-09 to UC-12: however many, invisible marks are not RTL content."""
    source = document(f"<p>{mark * 40}</p>")
    assert rule_findings_for(source) == ()


def test_the_clean_invisible_marks_fixture_is_still_clean(fixtures_dir):
    path = fixtures_dir / "clean" / "clean_invisible_marks_only.html"
    assert analyze([path]).findings == ()


# ============================================ weak classes are not strong


def test_arabic_indic_digits_alone_do_not_fire():
    """TR-06: U+0660.. is class AN, a weak class, not strong RTL."""
    source = document("<p>\u0660\u0661\u0662\u0663\u0664</p>")
    assert rule_findings_for(source) == ()


def test_digits_inside_arabic_text_do_not_change_the_decision():
    """TR-05: European digits in Arabic are normal, and weak."""
    finding = only_finding(document(f"<p>{ARABIC} 100 2026</p>"))
    assert finding.evidence["strongLtrCount"] == 0


def test_punctuation_alone_does_not_fire():
    assert rule_findings_for(document("<p>... --- @@@</p>")) == ()


# ============================================ text that is not page content


def test_arabic_only_inside_script_and_style_is_not_page_content(
    fixtures_dir,
):
    """EC-11."""
    path = fixtures_dir / "clean" / "clean_ar_script_literals.html"
    assert analyze([path]).findings == ()


def test_arabic_in_a_comment_is_not_page_content():
    source = document(f"<!-- {ARABIC} {ARABIC} -->")
    assert rule_findings_for(source) == ()


def test_arabic_only_in_attribute_values_is_not_page_content():
    source = document(
        f'<img src="a.png" alt="{ARABIC}" title="{ARABIC}">'
    )
    assert rule_findings_for(source) == ()


def test_the_title_element_counts_as_page_content():
    """<title> is shown to the user, so it is text the rule reads."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        f"<head><title>{ARABIC}</title></head>\n"
        "<body></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


# =================================================== fragments and edge cases


def test_a_fragment_with_no_html_element_is_not_reported():
    """No root to carry dir, and a fragment is embedded in one that has."""
    assert rule_findings_for(f"<p>{ARABIC}</p>") == ()
    assert rule_findings_for(f"<div><h1>{ARABIC}</h1></div>") == ()


def test_an_empty_document_produces_nothing():
    assert findings_for("") == ()


def test_a_document_with_no_text_produces_nothing():
    assert findings_for("<html></html>") == ()


def test_malformed_markup_still_produces_the_finding():
    source = f'<html lang="ar">\n<body><div><p>{ARABIC}</div>\n</html>'
    finding = only_finding(source)
    assert finding.location.line == 1


def test_an_uppercase_root_tag_is_matched():
    source = f'<!DOCTYPE html>\n<HTML LANG="ar">\n<P>{ARABIC}</P>\n</HTML>\n'
    finding = only_finding(source)
    assert finding.location.line == 2
    assert finding.element.tag == "html"


def test_a_multi_line_root_tag_is_located_across_its_lines():
    source = (
        "<!DOCTYPE html>\n"
        "<html\n"
        '  lang="ar"\n'
        "  class="
        '"page">\n'
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    finding = only_finding(source)
    assert finding.location.line == 2
    assert finding.location.end_line == 4


def test_rtl_text_survives_the_pipeline_uncorrupted():
    """T7, at the rule level."""
    finding = only_finding(document(f"<p>{ARABIC}</p>"))
    assert "\ufffd" not in (finding.snippet or "")
    assert "\ufffd" not in (finding.explanation or "")


# =============================================== configuration and suppression


def test_the_rule_can_be_disabled(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    options = AnalysisOptions(disabled_rules=frozenset({RULE_ID}))
    assert analyze([path], options).findings == ()


def test_the_severity_can_be_overridden(fixtures_dir):
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    options = AnalysisOptions(severity_overrides={RULE_ID: Severity.WARNING})
    assert analyze([path], options).findings[0].severity is Severity.WARNING


def test_a_suppression_comment_silences_the_finding():
    """FR-32, on the line the finding is reported at."""
    source = (
        "<!DOCTYPE html>\n"
        f"<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        '<html lang="ar">\n'
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert rule_findings_for(source) == ()


def test_a_suppression_naming_another_rule_does_not_silence_this_one():
    source = (
        "<!DOCTYPE html>\n"
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        '<html lang="ar">\n'
        f"<body><p>{ARABIC}</p></body>\n"
        "</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


# ================================================================ corpora


def test_the_clean_corpus_produces_no_errors(clean_corpus):
    """NFR-02, the precision guarantee."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_the_existing_acceptance_pages_are_unaffected(repo_root):
    """Both test_pages set dir on <html>, so this rule must stay silent."""
    for name in ("correct.html", "incorrect.html"):
        path = repo_root / "test_pages" / name
        found = [
            f for f in analyze([path]).findings if f.rule_id == RULE_ID
        ]
        assert found == [], name


def test_findings_are_deduplicated(fixtures_dir):
    """FR-17: one finding per rule per place, even analysed twice."""
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    assert len(analyze([path, path]).findings) == 1


def test_the_finding_id_is_stable_across_runs(fixtures_dir):
    """NFR-05."""
    path = fixtures_dir / "positive" / "BD-DIR-001_missing_dir_ar.html"
    first = analyze([path]).findings[0]
    second = analyze([path]).findings[0]
    assert first.id == second.id
