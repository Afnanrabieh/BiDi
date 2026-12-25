"""BD-UNI-001 -- deprecated embedding/override control characters.

Rule specification: docs/DETECTION_RULES.md, anchor bd-uni-001.

Two properties of the specification drive most of these tests:

* "Scan the whole file including attribute values and comments" -- so the
  rule must see places the parse tree discards, and must *not* be limited to
  element text the way the content rules are.
* The five codepoints are named explicitly, so the isolate controls and the
  invisible directional marks must stay out of this rule's scope. They are
  BD-UNI-003's and BD-UNI-004's.
"""

from __future__ import annotations

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from conftest import ARABIC, HEBREW, read_fixture

RULE_ID = "BD-UNI-001"

LRE = "\u202a"
RLE = "\u202b"
PDF = "\u202c"
LRO = "\u202d"
RLO = "\u202e"
LRI = "\u2066"
RLI = "\u2067"
FSI = "\u2068"
PDI = "\u2069"
LRM = "\u200e"
RLM = "\u200f"
ALM = "\u061c"

FIVE_CONTROLS = [LRE, RLE, PDF, LRO, RLO]


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, path: str = "page.html"):
    """Only this rule's findings, so another rule firing cannot mask it."""
    return tuple(f for f in findings_for(source, path) if f.rule_id == RULE_ID)


def only_finding(source: str, path: str = "page.html"):
    found = rule_findings_for(source, path)
    assert len(found) == 1, f"expected exactly one finding, got {found}"
    return found[0]


def positions(source: str):
    return [(f.location.line, f.location.column) for f in
            rule_findings_for(source)]


# ========================================================== positive cases


def test_the_specifications_incorrect_example_is_reported():
    """<p>النص\u202Breversed text\u202C</p> -- two controls, two findings."""
    source = f"<p>{ARABIC}{RLE}reversed text{PDF}</p>"
    assert len(rule_findings_for(source)) == 2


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
def test_each_of_the_five_codepoints_is_reported(char, abbreviation):
    finding = only_finding(f"<p>a{char}b</p>")
    assert finding.evidence["abbreviation"] == abbreviation
    assert finding.evidence["codepoint"] == f"U+{ord(char):04X}"


@pytest.mark.parametrize("char", FIVE_CONTROLS)
def test_each_codepoint_is_named_from_the_unicode_database(char):
    import unicodedata

    finding = only_finding(f"<p>a{char}b</p>")
    assert finding.evidence["characterName"] == unicodedata.name(char)


def test_all_five_controls_in_one_document_give_five_findings():
    body = "".join(f"<p>{char}</p>" for char in FIVE_CONTROLS)
    assert len(rule_findings_for(body)) == 5


def test_repeated_occurrences_are_each_reported():
    """Three distinct positions, so FR-17 dedupe must not collapse them."""
    source = f"<p>{RLE}a{RLE}b{RLE}</p>"
    assert len(rule_findings_for(source)) == 3


# ------------------------------------------------------- source contexts


def test_a_control_in_an_attribute_value_is_reported():
    """The specification says to scan attribute values."""
    finding = only_finding(f'<a href="/x{RLO}y">link</a>')
    assert finding.evidence["context"] == "attribute-value"
    assert finding.evidence["attribute"] == "href"


def test_a_control_in_a_comment_is_reported():
    """The specification says to scan comments."""
    finding = only_finding(f"<p>ok</p><!-- note {RLE} here -->")
    assert finding.evidence["context"] == "comment"


def test_a_control_in_a_script_body_is_reported():
    """Test plan EC-11: script bodies are page code, still scanned here."""
    finding = only_finding(f'<script>var s = "{RLE}";</script>')
    assert finding.evidence["context"] == "raw-text"


def test_a_control_in_a_style_body_is_reported():
    finding = only_finding(f'<style>.a {{ content: "{RLE}"; }}</style>')
    assert finding.evidence["context"] == "raw-text"


def test_a_control_in_a_title_attribute_is_reported():
    finding = only_finding(f'<p title="hint{RLE}">text</p>')
    assert finding.evidence["attribute"] == "title"


def test_a_control_in_the_head_is_reported():
    source = f"<html><head><title>t{RLE}</title></head><body>b</body></html>"
    assert len(rule_findings_for(source)) == 1


def test_the_element_reference_names_the_containing_element():
    finding = only_finding(f'<a href="/x{RLO}">link</a>')
    assert finding.element is not None
    assert finding.element.tag == "a"
    assert finding.element.attribute == "href"


# ========================================================== negative cases


@pytest.mark.parametrize("char", [LRI, RLI, FSI, PDI])
def test_isolate_controls_are_not_reported(char):
    """The modern controls are the recommended fix, and BD-UNI-003's scope."""
    assert rule_findings_for(f"<p>a{char}b</p>") == ()


def test_a_balanced_isolate_pair_is_not_reported():
    assert rule_findings_for(f"<p>{ARABIC} {LRI}John{PDI}</p>") == ()


@pytest.mark.parametrize("char", [LRM, RLM, ALM])
def test_invisible_directional_marks_are_not_reported(char):
    """These are BD-UNI-004's scope, not this rule's (UC-09, UC-10)."""
    assert rule_findings_for(f"<p>price 100{char} USD</p>") == ()


def test_a_document_with_no_controls_produces_nothing():
    assert rule_findings_for(f"<p>{ARABIC}</p><p>English</p>") == ()


def test_an_empty_document_produces_nothing():
    assert rule_findings_for("") == ()


@pytest.mark.parametrize(
    "entity", ["&#x202E;", "&#X202E;", "&#8238;", "&#x202B;"]
)
def test_escaped_forms_are_not_reported_by_this_rule(entity):
    """BD-UNI-001 is specified against decoded codepoints.

    The escaped forms belong to BD-UNI-002, whose limitations require them
    and which test plan EC-10 names as the entity-decoding rule.
    """
    assert rule_findings_for(f"<p>{entity}</p>") == ()


def test_a_css_escape_is_not_reported_by_this_rule():
    source = '<style>.a::after { content: "\\202e"; }</style>'
    assert rule_findings_for(source) == ()


def test_the_word_rlo_in_prose_is_not_reported():
    """Documentation about the attack must not trip the rule."""
    source = "<p>U+202E RLO reverses display order. Avoid LRE and RLE.</p>"
    assert rule_findings_for(source) == ()


# ========================================================== boundary cases


def test_a_control_as_the_entire_document_is_reported_at_line_one_column_one():
    finding = only_finding(RLO)
    assert (finding.location.line, finding.location.column) == (1, 1)


def test_a_control_at_the_very_start_of_the_file_is_reported():
    finding = only_finding(f"{RLE}<p>text</p>")
    assert (finding.location.line, finding.location.column) == (1, 1)


def test_a_control_at_the_very_end_of_the_file_is_reported():
    source = f"<p>text</p>{RLE}"
    finding = only_finding(source)
    assert finding.location.column == len("<p>text</p>") + 1


def test_a_control_inside_an_unterminated_comment_is_reported():
    """NFR-03: malformed markup still yields findings, never an exception."""
    finding = only_finding(f"<p>ok</p><!-- note {RLE}")
    assert finding.evidence["context"] == "comment"


def test_a_control_inside_an_unterminated_tag_is_reported():
    assert len(rule_findings_for(f'<a href="/x{RLO}')) == 1


def test_a_control_in_malformed_markup_does_not_crash():
    report = analyze_source(f"<<>{RLO}</></p", "page.html")
    assert [d for d in report.diagnostics if d.level == "error"] == []
    assert len(
        [f for f in report.findings if f.rule_id == RULE_ID]
    ) == 1


# ---------------------------------------------------------- positioning


def test_two_controls_on_one_line_are_reported_at_distinct_columns():
    source = f"<p>{RLE}{HEBREW}{PDF}</p>"
    assert positions(source) == [(1, 4), (1, 4 + 1 + len(HEBREW))]


def test_three_controls_on_one_line_keep_ascending_columns():
    source = f"<p>{LRE}a{PDF}b{RLE}</p>"
    columns = [column for _, column in positions(source)]
    assert columns == sorted(columns) == [4, 6, 8]


def test_controls_on_separate_lines_report_separate_lines():
    source = f"<p>{RLE}</p>\n<p>{LRE}</p>\n<p>{PDF}</p>"
    assert positions(source) == [(1, 4), (2, 4), (3, 4)]


def test_the_column_counts_characters_not_bytes():
    """Arabic is multi-byte in UTF-8 but one column per character."""
    source = f"<p>{ARABIC}{RLE}</p>"
    finding = only_finding(source)
    assert finding.location.column == 4 + len(ARABIC)


def test_a_control_after_a_multi_line_tag_is_located_correctly():
    source = '<a\n  href="/x"\n  title="t">link' + RLE + "</a>"
    finding = only_finding(source)
    assert finding.location.line == 3


def test_the_snippet_marks_the_control_position():
    source = f"<p>{RLE}text</p>"
    finding = only_finding(source)
    assert finding.snippet is not None
    marker_line = finding.snippet.splitlines()[1]
    assert marker_line.index("^") == finding.location.column - 1


# ======================================================== finding metadata


def test_the_severity_is_warning():
    """NFR-01: a legitimate control in supplied data keeps this below Error."""
    assert only_finding(f"<p>{RLE}x</p>").severity is Severity.WARNING


def test_the_category_is_unicode_controls():
    finding = only_finding(f"<p>{RLE}x</p>")
    assert finding.category is Category.UNICODE_CONTROLS


def test_the_false_positive_risk_is_low():
    finding = only_finding(f"<p>{RLE}x</p>")
    assert finding.false_positive_risk is FalsePositiveRisk.LOW


def test_the_confidence_is_high():
    assert only_finding(f"<p>{RLE}x</p>").confidence >= 0.9


def test_the_finding_links_to_its_documentation():
    finding = only_finding(f"<p>{RLE}x</p>")
    assert finding.docs_anchor == "DETECTION_RULES.md#bd-uni-001"


def test_the_message_names_the_codepoint_and_abbreviation():
    finding = only_finding(f"<p>{RLO}x</p>")
    assert "U+202E" in finding.message
    assert "RLO" in finding.message


def test_the_explanation_points_at_the_isolate_controls():
    finding = only_finding(f"<p>{RLE}x</p>")
    assert finding.explanation is not None
    assert "isolate" in finding.explanation.lower()


def test_the_suggestion_names_a_concrete_replacement():
    finding = only_finding(f"<p>{RLE}x</p>")
    assert finding.suggestion is not None
    assert "bdi" in finding.suggestion.lower()


def test_the_finding_is_serialisable():
    finding = only_finding(f"<p>{RLE}x</p>")
    data = finding.to_json()
    assert data["ruleId"] == RULE_ID
    assert data["evidence"]["codepoint"] == "U+202B"


# ============================================ interaction with BD-UNI-002


def test_a_dangerous_override_is_reported_by_both_rules():
    """Different rule ids at one location are not duplicates (FR-17).

    BD-UNI-001 reports the occurrence; BD-UNI-002 escalates the position.
    """
    source = f'<a href="/f/invoice{RLO}fdp.exe">label</a>'
    rule_ids = sorted({f.rule_id for f in findings_for(source)})
    assert rule_ids == ["BD-UNI-001", "BD-UNI-002"]


def test_the_escalation_is_recorded_in_the_evidence():
    source = f'<a href="/f{RLO}x">label</a>'
    assert only_finding(source).evidence["escalatedByBdUni002"] is True


def test_a_safe_occurrence_is_not_marked_as_escalated():
    """Balanced controls in plain text: BD-UNI-002 must stay out."""
    source = f"<p>{RLO}text{PDF} and {LRE}more{PDF}</p>"
    escalated = [
        f.evidence["escalatedByBdUni002"] for f in rule_findings_for(source)
    ]
    assert escalated == [False, False, False, False]


def test_an_embedding_is_never_marked_as_escalated():
    """Only overrides can spoof, so an embedding is never BD-UNI-002's."""
    source = f'<a href="/x{RLE}y">label</a>'
    assert only_finding(source).evidence["escalatedByBdUni002"] is False


def test_this_rule_still_fires_when_bd_uni_002_is_disabled():
    """FR-31. The Warning must not depend on the Error being enabled."""
    source = f'<a href="/f/invoice{RLO}fdp.exe">label</a>'
    options = AnalysisOptions(disabled_rules=("BD-UNI-002",))
    report = analyze_source(source, "page.html", options=options)
    rule_ids = {f.rule_id for f in report.findings}
    assert RULE_ID in rule_ids
    assert "BD-UNI-002" not in rule_ids


# ============================================================== fixtures


def test_the_legacy_embedding_fixture_reports_both_controls():
    source = read_fixture("positive/BD-UNI-001_legacy_embedding.html")
    findings = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(findings) == 2
    assert {f.evidence["abbreviation"] for f in findings} == {"RLE", "PDF"}


def test_the_all_five_controls_fixture_reports_eight_occurrences():
    """Four balanced pairs: LRE, RLE, LRO, RLO, each closed by a PDF."""
    source = read_fixture("positive/BD-UNI-001_all_five_controls.html")
    findings = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(findings) == 8
    assert {f.evidence["abbreviation"] for f in findings} == {
        "LRE", "RLE", "LRO", "RLO", "PDF",
    }


def test_the_all_five_controls_fixture_raises_no_error_severity_finding():
    """Balanced, and in plain text, so BD-UNI-002 must stay silent."""
    source = read_fixture("positive/BD-UNI-001_all_five_controls.html")
    errors = [
        f for f in findings_for(source) if f.severity is Severity.ERROR
    ]
    assert errors == []


def test_the_same_line_fixture_reports_four_distinct_columns():
    source = read_fixture("positive/BD-UNI-001_same_line_controls.html")
    found = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    columns = [f.location.column for f in found]
    assert len(found) == 4
    assert len(set(columns)) == 4
    assert all(f.location.line == 5 for f in found)


# ================================================================ corpora


def test_the_clean_corpus_produces_no_errors(clean_corpus):
    """NFR-02, the precision guarantee."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_the_clean_corpus_produces_no_findings_from_this_rule(clean_corpus):
    report = analyze(clean_corpus)
    found = [f for f in report.findings if f.rule_id == RULE_ID]
    assert found == [], f"clean corpus produced {RULE_ID}: {found}"


def test_the_isolate_fixture_is_silent_for_this_rule():
    source = read_fixture("clean/clean_isolate_controls.html")
    assert [f for f in findings_for(source) if f.rule_id == RULE_ID] == []


def test_the_existing_acceptance_pages_are_unaffected(repo_root):
    """Neither test page holds a control character, so this rule is silent."""
    import io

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
        f"<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        f"<p>{RLE}text{PDF}</p>"
    )
    assert rule_findings_for(source) == ()
