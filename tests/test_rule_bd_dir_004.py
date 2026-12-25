"""BD-DIR-004 -- direction declared below ``<html>`` only.

Rule specification: docs/DETECTION_RULES.md, anchor bd-dir-004.

This rule closes the gap BD-DIR-001 deliberately left, so the hand-off
between the two is as much the subject of these tests as the rule itself: for
every shape of markup, exactly one of them should speak, and the tests below
assert which.

Two decisions taken before implementation are pinned here by name, because
the specification does not state them and a future reader would otherwise
have to guess:

* ``dir="auto"`` below the root does **not** fire the rule -- see
  :func:`test_dir_auto_on_body_is_not_reported`.
* A CSS ``direction`` on ``body`` **does** fire it, which is the other half
  of the written detection logic -- see
  :func:`test_css_direction_on_body_is_reported`.

The helper deliberately omits a ``<title>``: BD-DIR-001 counts title text as
page content (its own dedicated test says so), so an Arabic title would add
undirected RTL text outside the directed subtree and make that rule fire too.
That interaction is real and is tested on purpose under "interaction with
BD-DIR-001" rather than left to perturb every other assertion.
"""

from __future__ import annotations

import io

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from conftest import ARABIC, HEBREW, read_fixture

RULE_ID = "BD-DIR-004"

# Enough strong RTL text to clear BD-DIR-001's absolute threshold several
# times over, so a test never fails for want of characters.
AR = f"{ARABIC} {ARABIC}"
HE = f"{HEBREW} {HEBREW} {HEBREW}"
EN = "Choose the appointment time that suits you best today"


def document(
    body: str,
    html_attrs: str = ' lang="ar"',
    head: str = "",
) -> str:
    """A minimal document; ``<html>`` opens on line 2, ``<body>`` on line 4.

    No ``<title>``: see the module docstring.
    """
    return (
        "<!DOCTYPE html>\n"
        f"<html{html_attrs}>\n"
        f'<head><meta charset="UTF-8">{head}</head>\n'
        f"<body{body}\n"
        "</html>\n"
    )


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, path: str = "page.html"):
    """Only this rule's findings, so another rule firing cannot mask it."""
    return tuple(f for f in findings_for(source, path) if f.rule_id == RULE_ID)


def only_finding(source: str, path: str = "page.html"):
    found = rule_findings_for(source, path)
    assert len(found) == 1, f"expected exactly one finding, got {found}"
    return found[0]


def rule_ids_for(source: str) -> list[str]:
    return sorted({f.rule_id for f in findings_for(source)})


# =========================================================== positive cases
#
# Expected: the rule fires once. Why: the root carries no declaration, the
# page is predominantly right-to-left, and a declaration below the root
# governs most of the document's strong text -- all three conditions of the
# detection logic.


def test_the_specifications_incorrect_example_is_reported():
    """<html lang="ar"><body dir="rtl"> -- the example in the document."""
    finding = only_finding(document(f' dir="rtl">\n  <p>{AR}</p></body>'))
    assert finding.severity is Severity.WARNING
    assert finding.evidence["declaredOn"] == "body"


def test_a_hebrew_page_with_dir_on_body_is_reported():
    """Hebrew is bidi class R where Arabic is AL; both must be counted."""
    source = document(
        f' dir="rtl">\n  <p>{HE}</p></body>', html_attrs=' lang="he"'
    )
    assert len(rule_findings_for(source)) == 1


def test_a_wrapper_div_holding_the_page_is_reported():
    """The description names "a wrapper <div>" alongside <body>."""
    source = document(f'>\n  <div dir="rtl"><p>{AR}</p></div></body>')
    finding = only_finding(source)
    assert finding.evidence["declaredOn"] == "div"


def test_a_page_mixing_arabic_and_hebrew_is_reported():
    source = document(f' dir="rtl">\n  <p>{AR}</p><p>{HE}</p></body>')
    assert len(rule_findings_for(source)) == 1


def test_a_predominantly_rtl_page_with_some_latin_is_reported():
    """A minority of LTR text does not stop the page being RTL-based."""
    source = document(f' dir="rtl">\n  <p>{AR} {AR}</p><p>ok</p></body>')
    assert len(rule_findings_for(source)) == 1


# ---------------------------------------------- multiple declarations
#
# Expected: one finding, naming the outermost declaration. Why: the rule
# reports a document-level mistake -- the root carries nothing -- and the
# specification says "emit a finding" and "suggest hoisting it", singular.


def test_nested_declarations_report_only_the_outermost():
    source = document(
        f' dir="rtl">\n  <div dir="rtl"><p dir="rtl">{AR}</p></div></body>'
    )
    finding = only_finding(source)
    assert finding.evidence["declaredOn"] == "body"
    assert finding.evidence["declarationCount"] == 1


def test_dir_sprayed_onto_every_element_still_gives_one_finding():
    """The pattern the BD-INH-003 specification calls AI-generated spray."""
    source = document(
        f' dir="rtl">\n  <div dir="rtl"><section dir="rtl">'
        f'<p dir="rtl"><span dir="rtl">{AR}</span></p>'
        f"</section></div></body>"
    )
    assert len(rule_findings_for(source)) == 1


def test_sibling_wrappers_are_summed_and_reported_once():
    """Neither sibling holds a majority alone; together they are the page.

    Expected: one finding at the first wrapper, with declarationCount 2.
    Why: the defect is that *the root* declares nothing. Two wrappers that
    between them cover the page are the same mistake as one that covers it,
    so their subtrees are summed -- a documented generalisation of "a
    descendant that contains the majority".
    """
    source = document(
        f'>\n  <div dir="rtl">{AR}</div><div dir="rtl">{HE}</div></body>'
    )
    finding = only_finding(source)
    assert finding.evidence["declarationCount"] == 2
    assert finding.evidence["subtreeShare"] > 0.5
    assert finding.element is not None
    assert finding.element.tag == "div"


def test_the_further_declarations_are_listed_as_related_locations():
    source = document(
        f'>\n  <div dir="rtl">{AR}</div><div dir="rtl">{HE}</div></body>'
    )
    finding = only_finding(source)
    messages = [r.message for r in finding.related_locations]
    assert any("also declares the base direction" in m for m in messages)


# ------------------------------------------------------------ CSS cases
#
# Expected: fires. Why: the detection logic says "a dir attribute **or a CSS
# direction declaration** exists on body". Approved before implementation.


def test_css_direction_on_body_is_reported():
    source = document(
        f">\n  <p>{AR}</p></body>",
        head="<style>body { direction: rtl; }</style>",
    )
    finding = only_finding(source)
    assert finding.evidence["declaredVia"] == "css"
    assert finding.evidence["declaredOn"] == "body"


def test_a_style_attribute_on_body_is_reported():
    source = document(f' style="direction: rtl">\n  <p>{AR}</p></body>')
    assert only_finding(source).evidence["declaredVia"] == "css"


def test_css_direction_on_body_inside_a_media_query_is_reported():
    source = document(
        f">\n  <p>{AR}</p></body>",
        head="<style>@media screen { body { direction: rtl; } }</style>",
    )
    assert len(rule_findings_for(source)) == 1


def test_a_dir_attribute_is_preferred_over_css_in_the_evidence():
    """With both, the attribute is the thing to move, so it is reported."""
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        head="<style>body { direction: rtl; }</style>",
    )
    assert only_finding(source).evidence["declaredVia"] == "dir-attribute"


# ========================================================== negative cases


# -------------------------------------------- the root already declares it
#
# Expected: silent. Why: condition one of the detection logic is "<html> has
# no dir and no CSS direction on html/:root". BD-DIR-001, 002 and 003 own
# every case where the root does carry a declaration.


@pytest.mark.parametrize("value", ["rtl", "ltr", "auto", "RTL", "Auto"])
def test_a_dir_on_the_root_stops_the_rule(value):
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        html_attrs=f' lang="ar" dir="{value}"',
    )
    assert rule_findings_for(source) == ()


def test_a_templated_dir_on_the_root_stops_the_rule():
    """The tool cannot see the substituted value, so it assumes declared."""
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        html_attrs=' lang="ar" dir="{{ direction }}"',
    )
    assert rule_findings_for(source) == ()


@pytest.mark.parametrize("selector", ["html", ":root", "html body"])
def test_css_direction_at_the_root_stops_the_rule(selector):
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        head=f"<style>{selector} {{ direction: rtl; }}</style>",
    )
    assert rule_findings_for(source) == ()


def test_a_style_attribute_on_the_root_stops_the_rule():
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        html_attrs=' lang="ar" style="direction: rtl"',
    )
    assert rule_findings_for(source) == ()


# ------------------------------------------- the page is not RTL-dominant
#
# Expected: silent. Why: the limitations say a deliberately LTR page marking
# one RTL region is correct and "this rule must not fire". The share test is
# the discriminator the specification names.


def test_an_ltr_page_marking_one_rtl_region_is_not_reported():
    """The limitations case, stated in the specification itself."""
    source = document(
        f'>\n  <p>{EN} {EN} <span dir="rtl">{ARABIC}</span></p></body>',
        html_attrs=' lang="en"',
    )
    assert rule_findings_for(source) == ()


def test_a_wrapper_holding_a_minority_of_the_text_is_not_reported():
    source = document(
        f'>\n  <p>{AR} {AR} {AR}</p><div dir="rtl">{ARABIC}</div></body>'
    )
    assert rule_findings_for(source) == ()


def test_an_even_split_is_not_reported():
    """The share must *exceed* one half, matching BD-DIR-001's threshold."""
    source = document(
        f'>\n  <p>{ARABIC}</p><div dir="rtl">{ARABIC}</div></body>'
    )
    assert rule_findings_for(source) == ()


@pytest.mark.parametrize("rtl_text", ["", "\u0627", "\u0627\u0644"])
def test_too_little_rtl_text_is_not_reported(rtl_text):
    """Below BD-DIR-001's absolute threshold of three strong characters."""
    source = document(
        f' dir="rtl">\n  <p>{EN} {rtl_text}</p></body>',
        html_attrs=' lang="en"',
    )
    assert rule_findings_for(source) == ()


def test_an_ltr_page_with_dir_on_body_is_not_reported():
    """Correctly configured LTR pages must stay silent."""
    source = document(
        f' dir="ltr">\n  <p>{EN}</p></body>', html_attrs=' lang="en"'
    )
    assert rule_findings_for(source) == ()


def test_dir_ltr_below_the_root_on_an_rtl_page_is_not_reported():
    """dir="ltr" makes no claim that the root should have been rtl."""
    source = document(f' dir="ltr">\n  <p>{AR}</p></body>')
    assert rule_findings_for(source) == ()


# ------------------------------------------------- values that do not count
#
# Expected: silent, and BD-DIR-001/003 speak instead. Why: a value the
# browser ignores is not a declaration, so the text really is undirected.


@pytest.mark.parametrize("value", ["right", "", "rtl ltr", "1"])
def test_an_invalid_dir_below_the_root_is_not_a_declaration(value):
    source = document(f' dir="{value}">\n  <p>{AR}</p></body>')
    assert rule_findings_for(source) == ()


def test_an_invalid_dir_below_the_root_hands_off_to_the_other_rules():
    source = document(f' dir="right">\n  <p>{AR}</p></body>')
    assert rule_ids_for(source) == ["BD-DIR-001", "BD-DIR-003"]


def test_dir_auto_on_body_is_not_reported():
    """Approved before implementation: auto is out of this rule's scope.

    Expected: silent. Why: auto makes no directional claim of its own --
    BD-DIR-002 skips it for the same reason -- and it is chosen deliberately
    for content whose direction the author cannot know. Recorded in
    DETECTION_RULES.md as a documented false negative: the root-level defect
    is real here and goes unreported.
    """
    source = document(f' dir="auto">\n  <p>{AR}</p></body>')
    assert rule_findings_for(source) == ()


def test_dir_auto_below_the_root_is_silent_across_every_rule():
    """The known gap, asserted whole so it cannot close by accident."""
    source = document(f' dir="auto">\n  <p>{AR}</p></body>')
    assert rule_ids_for(source) == []


def test_a_css_declaration_whose_subject_is_not_body_is_not_reported():
    """`body > div` styles a div. A wrong match here invents a finding."""
    source = document(
        f">\n  <div><p>{AR}</p></div></body>",
        head="<style>body > div { direction: rtl; }</style>",
    )
    assert rule_findings_for(source) == ()


def test_a_css_declaration_without_direction_is_not_reported():
    source = document(
        f">\n  <p>{AR}</p></body>",
        head="<style>body { text-align: right; }</style>",
    )
    assert rule_findings_for(source) == ()


# ========================================================== boundary cases


def test_a_fragment_with_no_html_element_is_not_reported():
    """There is no root to hoist a declaration to."""
    assert rule_findings_for(f'<div dir="rtl"><p>{AR}</p></div>') == ()


def test_an_empty_document_is_not_reported():
    assert rule_findings_for("") == ()


def test_a_document_with_no_text_is_not_reported():
    assert rule_findings_for(document(' dir="rtl"></body>')) == ()


def test_a_document_with_no_body_is_not_reported():
    source = f'<!DOCTYPE html>\n<html lang="ar">\n<p>{AR}</p>\n</html>\n'
    # The parser supplies no <body>, so only an attribute candidate could
    # fire, and there is none.
    assert rule_findings_for(source) == ()


def test_malformed_markup_does_not_crash_the_rule():
    """NFR-03."""
    report = analyze_source(
        f'<html lang="ar"><body dir="rtl"><p>{AR}</div></span>', "p.html"
    )
    assert [d for d in report.diagnostics if d.level == "error"] == []


def test_rtl_text_only_in_an_attribute_is_not_counted():
    """Attribute text is not a text node, so it is not page content here."""
    source = document(
        f' dir="rtl">\n  <img src="a.png" alt="{AR}"></body>',
        html_attrs=' lang="en"',
    )
    assert rule_findings_for(source) == ()


def test_rtl_text_only_in_script_is_not_counted():
    """Test plan EC-11: script bodies are code, not page content."""
    source = document(
        f' dir="rtl">\n  <script>var s = "{AR}";</script></body>',
        html_attrs=' lang="en"',
    )
    assert rule_findings_for(source) == ()


# ------------------------------------------------------------ positioning


def test_the_finding_points_at_the_misplaced_dir_attribute():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    finding = only_finding(source)
    assert finding.location.line == 4
    assert finding.location.column == len("<body ") + 1


def test_the_finding_points_at_the_body_tag_for_a_css_declaration():
    """There is no attribute to point at, so the element is the location."""
    source = document(
        f">\n  <p>{AR}</p></body>",
        head="<style>body { direction: rtl; }</style>",
    )
    finding = only_finding(source)
    assert finding.location.line == 4
    assert finding.location.column == 1


def test_a_related_location_points_at_the_root_element():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    finding = only_finding(source)
    roots = [
        r for r in finding.related_locations
        if "where it belongs" in r.message
    ]
    assert len(roots) == 1
    assert roots[0].location.line == 2


def test_a_multi_line_opening_tag_is_located_correctly():
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        '<head><meta charset="UTF-8"></head>\n'
        "<body\n"
        '  class="page"\n'
        '  dir="rtl">\n'
        f"  <p>{AR}</p>\n"
        "</body>\n"
        "</html>\n"
    )
    finding = only_finding(source)
    assert finding.location.line == 6
    assert finding.location.column == 3


def test_same_line_markup_is_located_correctly():
    source = (
        "<!DOCTYPE html>\n"
        f'<html lang="ar"><head></head><body dir="rtl"><p>{AR}</p>'
        "</body></html>\n"
    )
    finding = only_finding(source)
    assert finding.location.line == 2
    assert finding.location.column == source.splitlines()[1].index(
        'dir="rtl"'
    ) + 1


def test_the_snippet_marks_the_declaration():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    finding = only_finding(source)
    assert finding.snippet is not None
    assert "^" in finding.snippet.splitlines()[1]


def test_the_selector_names_the_declaring_element():
    source = document(f'>\n  <div dir="rtl"><p>{AR}</p></div></body>')
    finding = only_finding(source)
    assert finding.element is not None
    assert finding.element.selector is not None
    assert finding.element.selector.endswith("div")


# ======================================================== finding metadata


def test_the_severity_is_warning():
    """The share test is a heuristic, so NFR-01 forbids Error here."""
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    assert only_finding(source).severity is Severity.WARNING


def test_the_category_is_direction_declaration():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    assert only_finding(source).category is Category.DIRECTION_DECLARATION


def test_the_false_positive_risk_is_medium():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    assert only_finding(source).false_positive_risk is (
        FalsePositiveRisk.MEDIUM
    )


def test_the_confidence_is_medium():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    assert 0.4 <= only_finding(source).confidence < 0.9


def test_the_finding_links_to_its_documentation():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    assert only_finding(source).docs_anchor == (
        "DETECTION_RULES.md#bd-dir-004"
    )


def test_the_message_names_the_element_and_the_root():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    message = only_finding(source).message
    assert "<body>" in message
    assert "<html>" in message


def test_the_explanation_names_what_the_root_governs():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    explanation = only_finding(source).explanation
    assert explanation is not None
    assert "scrollbar" in explanation


def test_the_suggestion_carries_the_lang_attribute_through():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    suggestion = only_finding(source).suggestion
    assert suggestion is not None
    assert '<html lang="ar" dir="rtl">' in suggestion


def test_the_suggestion_omits_lang_when_the_root_has_none():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>', html_attrs="")
    suggestion = only_finding(source).suggestion
    assert suggestion is not None
    assert '<html dir="rtl">' in suggestion


def test_the_evidence_records_the_share_and_the_counts():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    evidence = only_finding(source).evidence
    assert evidence["subtreeShare"] > 0.5
    assert evidence["strongRtlCount"] > 0
    assert evidence["rtlShare"] > 0.5
    assert evidence["declaredVia"] == "dir-attribute"


def test_the_finding_is_serialisable():
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    data = only_finding(source).to_json()
    assert data["ruleId"] == RULE_ID
    assert data["severity"] == "warning"
    assert data["evidence"]["declaredOn"] == "body"


# ============================================ interaction with other rules


def test_bd_dir_001_stays_silent_when_this_rule_fires():
    """The hand-off the BD-DIR-001 specification promises.

    All of the page's RTL text is inside the directed subtree, so BD-DIR-001
    excludes it from its counts and says nothing. This is the gap the rule
    was written to close.
    """
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    assert rule_ids_for(source) == [RULE_ID]


def test_undirected_rtl_outside_the_subtree_still_reaches_bd_dir_001():
    """Both rules fire, and both findings are true.

    A <title> is page content for BD-DIR-001 and sits in <head>, outside the
    directed subtree, so that text really is undirected under an undeclared
    root -- an Error. The misplaced declaration is a separate Warning. This
    is not duplication: the two name different defects in one page, and the
    title is a concrete example of what the misplaced dir fails to govern.
    """
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        head=f"<title>{ARABIC}</title>",
    )
    assert rule_ids_for(source) == ["BD-DIR-001", RULE_ID]


def test_bd_dir_002_still_reports_a_contradicting_root():
    """A root dir that contradicts lang is 002's, and stops this rule."""
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        html_attrs=' lang="ar" dir="ltr"',
    )
    assert rule_ids_for(source) == ["BD-DIR-002"]


def test_this_rule_fires_when_bd_dir_001_is_disabled():
    """FR-31: the rules are independent."""
    source = document(
        f' dir="rtl">\n  <p>{AR}</p></body>',
        head=f"<title>{ARABIC}</title>",
    )
    options = AnalysisOptions(disabled_rules=("BD-DIR-001",))
    report = analyze_source(source, "page.html", options=options)
    assert [f.rule_id for f in report.findings] == [RULE_ID]


def test_disabling_this_rule_leaves_the_gap_open_again():
    """Removing it restores the documented silence it was written to fix."""
    source = document(f' dir="rtl">\n  <p>{AR}</p></body>')
    options = AnalysisOptions(disabled_rules=(RULE_ID,))
    report = analyze_source(source, "page.html", options=options)
    assert report.findings == ()


# ============================================================== fixtures


@pytest.mark.parametrize(
    "name,declared_on,via",
    [
        ("BD-DIR-004_dir_on_body_ar.html", "body", "dir-attribute"),
        ("BD-DIR-004_dir_on_body_he.html", "body", "dir-attribute"),
        ("BD-DIR-004_dir_on_wrapper.html", "div", "dir-attribute"),
        ("BD-DIR-004_split_wrappers.html", "div", "dir-attribute"),
        ("BD-DIR-004_css_on_body.html", "body", "css"),
    ],
)
def test_each_positive_fixture_reports_once(name, declared_on, via):
    source = read_fixture(f"positive/{name}")
    found = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(found) == 1
    assert found[0].evidence["declaredOn"] == declared_on
    assert found[0].evidence["declaredVia"] == via
    assert found[0].severity is Severity.WARNING


def test_the_positive_fixtures_isolate_this_rule():
    """Latin titles keep BD-DIR-001 out, so each fixture tests one thing."""
    for name in (
        "BD-DIR-004_dir_on_body_ar.html",
        "BD-DIR-004_dir_on_body_he.html",
        "BD-DIR-004_dir_on_wrapper.html",
        "BD-DIR-004_split_wrappers.html",
        "BD-DIR-004_css_on_body.html",
    ):
        source = read_fixture(f"positive/{name}")
        assert rule_ids_for(source) == [RULE_ID], name


def test_the_split_wrapper_fixture_counts_both_declarations():
    source = read_fixture("positive/BD-DIR-004_split_wrappers.html")
    finding = [f for f in findings_for(source) if f.rule_id == RULE_ID][0]
    assert finding.evidence["declarationCount"] == 2


def test_the_correct_fixture_is_silent():
    """The specification's Correct example: declaration on the root."""
    source = read_fixture("clean/clean_dir_on_root_ar.html")
    assert rule_findings_for(source) == ()


def test_the_ltr_page_with_an_rtl_region_fixture_is_silent():
    source = read_fixture("clean/clean_ltr_page_rtl_region.html")
    assert rule_findings_for(source) == ()


# ================================================================ corpora


def test_the_clean_corpus_produces_no_errors(clean_corpus):
    """NFR-02, the precision guarantee."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_the_clean_corpus_fires_this_rule_only_where_expected(clean_corpus):
    """One clean fixture declares direction on body in CSS, and so fires.

    clean_css_direction_body.html exists to prove BD-DIR-001 honours a
    CSS-declared base direction. That direction is genuinely below the root,
    so a Warning there is correct, not a precision failure -- NFR-02 forbids
    Errors on this corpus, which this is not.
    """
    report = analyze(clean_corpus)
    firing = {
        f.location.file.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
        for f in report.findings
        if f.rule_id == RULE_ID
    }
    assert firing == {"clean_css_direction_body.html"}


def test_the_existing_acceptance_pages_are_unaffected(repo_root):
    """Both test pages declare dir on <html>, so this rule stays silent."""
    for name in ("correct.html", "incorrect.html"):
        source = io.open(
            repo_root / "test_pages" / name, encoding="utf-8"
        ).read()
        found = [
            f for f in analyze_source(source, name).findings
            if f.rule_id == RULE_ID
        ]
        assert found == [], f"{name} produced {RULE_ID}: {found}"


# ============================================================ suppression


def test_a_suppression_comment_silences_the_rule():
    """FR-32, inherited from the shared mechanism."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar">\n'
        '<head><meta charset="UTF-8"></head>\n'
        f"<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        f'<body dir="rtl">\n  <p>{AR}</p>\n</body>\n'
        "</html>\n"
    )
    assert rule_findings_for(source) == ()
