"""BD-UNI-002 -- override controls spoofing display order.

Rule specification: docs/DETECTION_RULES.md, anchor bd-uni-002.

This rule is an Error, so the negative cases carry more weight than the
positive ones: NFR-01 permits Error severity only where the logic can tell a
defect from a deliberate choice, and NFR-02 requires the clean corpus to stay
free of Errors. The four reporting contexts of the detection logic --
attribute value, link label, comment, and the catch-all for a file with no
balanced controls of its own -- each get positive *and* negative coverage.

Following the specification's own warning that "false positives are
conceivable in documentation *about* this attack", every source here writes
the control either as a Python escape or as an HTML entity, never as a
literal character in the test file.
"""

from __future__ import annotations

import io

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from conftest import ARABIC, HEBREW, read_fixture

RULE_ID = "BD-UNI-002"

LRE = "\u202a"
RLE = "\u202b"
PDF = "\u202c"
LRO = "\u202d"
RLO = "\u202e"
LRI = "\u2066"
PDI = "\u2069"

OVERRIDES = [LRO, RLO]


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, path: str = "page.html"):
    """Only this rule's findings, so another rule firing cannot mask it."""
    return tuple(f for f in findings_for(source, path) if f.rule_id == RULE_ID)


def only_finding(source: str, path: str = "page.html"):
    found = rule_findings_for(source, path)
    assert len(found) == 1, f"expected exactly one finding, got {found}"
    return found[0]


def reason_of(source: str) -> str:
    return only_finding(source).evidence["reason"]


# ============================================= context 1: attribute values


def test_the_specifications_incorrect_example_is_reported():
    """<a href="/files/invoice\u202Efdp.exe">invoice\u202Efdp.exe</a>

    Two overrides: one in the href, one in the visible label.
    """
    source = f'<a href="/files/invoice{RLO}fdp.exe">invoice{RLO}fdp.exe</a>'
    found = rule_findings_for(source)
    assert len(found) == 2
    assert [f.evidence["reason"] for f in found] == [
        "attribute-value",
        "anchor-text",
    ]


@pytest.mark.parametrize("attribute", ["href", "src", "download"])
def test_the_attributes_the_description_names_are_reported(attribute):
    source = f'<a {attribute}="file{RLO}gnp.exe">label</a>'
    assert reason_of(source) == "attribute-value"


@pytest.mark.parametrize(
    "markup",
    [
        '<p title="hint{c}">text</p>',
        '<img alt="photo{c}gnp.jpg" src="/a.png">',
        '<div data-name="x{c}y">text</div>',
        "<p class='a{c}b'>text</p>",
        '<input value="x{c}y">',
    ],
)
def test_any_attribute_counts_not_only_href_src_and_download(markup):
    """The description says "such as"; the detection logic is unqualified."""
    source = markup.format(c=RLO)
    assert reason_of(source) == "attribute-value"


def test_the_attribute_name_is_recorded_in_the_evidence():
    source = f'<a href="/x{RLO}y">label</a>'
    finding = only_finding(source)
    assert finding.evidence["attribute"] == "href"
    assert finding.element is not None
    assert finding.element.attribute == "href"


def test_a_single_quoted_attribute_value_is_reported():
    source = f"<a href='/x{RLO}y'>label</a>"
    assert reason_of(source) == "attribute-value"


# ================================================ context 2: link labels


def test_an_override_in_a_link_label_is_reported():
    source = f"<p><a href='/safe'>invoice{RLO}fdp.exe</a></p>"
    assert reason_of(source) == "anchor-text"


def test_an_override_in_a_nested_element_inside_a_link_is_reported():
    """The <a> need not be the immediate parent of the text."""
    source = f"<a href='/safe'><span><b>x{RLO}y</b></span></a>"
    assert reason_of(source) == "anchor-text"


def test_an_override_after_a_closed_link_is_not_an_anchor_text_case():
    """Balanced controls, outside the link: nothing dangerous remains."""
    source = (
        f"<p><a href='/safe'>label</a>text{RLO}more{PDF}</p>"
        f"<p>{LRE}x{PDF}</p>"
    )
    assert rule_findings_for(source) == ()


# ==================================================== context 3: comments


def test_an_override_in_a_comment_is_reported():
    source = (
        f"<!-- reviewed: {RLO}safe, do not change{PDF} -->"
        f"<p>{RLE}{ARABIC}{PDF}</p>"
    )
    assert reason_of(source) == "comment"


def test_an_override_in_a_comment_is_reported_even_in_a_balanced_file():
    """The comment context stands on its own, not on the catch-all."""
    source = f"<p>{RLO}a{PDF}</p><!-- note {RLO}x{PDF} -->"
    found = rule_findings_for(source)
    assert len(found) == 1
    assert found[0].evidence["reason"] == "comment"
    assert found[0].evidence["fileHasBalancedControls"] is True


def test_an_override_in_an_unterminated_comment_is_reported():
    """The comment runs to end of file, and the override in it is reported.

    The file cannot also be balanced here -- this override is itself an
    unmatched initiator -- so the assertion is on the comment finding rather
    than on the total.
    """
    source = f"<p>{RLO}a{PDF}</p><!-- note {RLO}"
    reasons = [f.evidence["reason"] for f in rule_findings_for(source)]
    assert "comment" in reasons


# ========================================== context 4: the catch-all clause


def test_a_lone_override_in_body_text_is_reported():
    """"Anywhere in a file with no other balanced bidi controls"."""
    source = f"<p>Transfer complete{RLO} - reference 4815.</p>"
    assert reason_of(source) == "unbalanced-file"


def test_an_override_in_a_file_with_an_unterminated_embedding_is_reported():
    source = f"<p>{RLE}text</p><p>other{RLO}</p>"
    found = rule_findings_for(source)
    assert len(found) == 1
    assert found[0].evidence["reason"] == "unbalanced-file"


def test_a_balanced_override_in_plain_text_is_not_reported():
    """The key negative: deliberate, scoped use is not a defect.

    This is one of the two cases that discriminate between the two readings
    of "no **other** balanced bidi controls" — see
    :func:`test_an_unterminated_override_is_reported_despite_a_balanced_pair`
    for the other. Reading the clause as "excluding the override under
    judgement" would leave only a stray PDF here, call the file unbalanced
    and report this at **Error**. The approved reading computes balance over
    the whole file, including this override, so the pair balances and the
    rule stays silent. Reporting a correctly terminated override in body text
    at Error would contravene NFR-01: Error is permitted only where the logic
    can tell a defect from a deliberate choice, and this is the textbook
    deliberate choice.
    """
    source = f"<p>{RLO}reversed on purpose{PDF}</p>"
    assert rule_findings_for(source) == ()


def test_an_unterminated_override_is_reported_despite_a_balanced_pair():
    """An unrelated balanced isolate pair must not excuse an unclosed RLO.

    The second discriminating case for the reading of "other". The file holds
    a properly balanced RLI/PDI pair, so a reading that excluded the override
    under judgement would find "other balanced controls" and stay silent. The
    approved whole-file reading counts the unterminated RLO as an open
    initiator, so the file is not balanced and the override is reported
    wherever it sits — which is right, because its effect leaks to the end of
    the paragraph regardless of what any other control does.
    """
    source = f"<p>{ARABIC} {LRI}John{PDI}</p><p>total{RLO} due</p>"
    found = rule_findings_for(source)
    assert len(found) == 1
    assert found[0].evidence["reason"] == "unbalanced-file"
    assert found[0].evidence["fileHasBalancedControls"] is False


def test_a_balanced_isolate_pair_makes_the_file_balanced():
    """With every control terminated, position is the only test left."""
    source = f"<p>{ARABIC} {LRI}John{PDI}</p><p>x{RLO}y{PDF}</p>"
    assert rule_findings_for(source) == ()


def test_one_unbalanced_override_contaminates_a_balanced_one():
    """Balance is file-level, so a lone override taints the deliberate ones.

    A documented limitation, not an intended behaviour: the fallback clause
    is written file-scoped, so the terminated `RLO … PDF` pair in the first
    paragraph is reported too, purely because an unterminated RLO exists in
    the second. The finding on the first is a false positive and its
    suggested fix is the wrong one for it. Pinned here so the behaviour
    cannot change without the documented limitation changing with it.
    """
    source = f"<p>{RLO}deliberate{PDF}</p><p>total{RLO} due</p>"
    found = rule_findings_for(source)
    assert len(found) == 2
    assert [f.evidence["reason"] for f in found] == [
        "unbalanced-file",
        "unbalanced-file",
    ]


def test_the_balance_state_is_recorded_in_the_evidence():
    source = f"<p>text{RLO}</p>"
    assert only_finding(source).evidence["fileHasBalancedControls"] is False


def test_a_stray_terminator_leaves_the_file_unbalanced():
    source = f"<p>{PDF}a</p><p>b{RLO}c{PDF}</p>"
    assert len(rule_findings_for(source)) == 1


# ================================= reason precedence between the contexts


def test_an_attribute_case_is_reported_as_such_even_in_an_unbalanced_file():
    """The most specific reason wins, so the message names the real risk."""
    source = f'<a href="/x{RLO}y">label</a>'
    finding = only_finding(source)
    assert finding.evidence["reason"] == "attribute-value"
    assert finding.evidence["fileHasBalancedControls"] is False


def test_a_comment_case_outranks_the_catch_all():
    source = f"<!-- {RLO} -->"
    assert reason_of(source) == "comment"


def test_an_anchor_attribute_is_an_attribute_case_not_an_anchor_text_case():
    source = f'<a href="/x{RLO}">label</a>'
    assert reason_of(source) == "attribute-value"


# =========================================================== escaped forms


@pytest.mark.parametrize(
    "entity,char",
    [
        ("&#x202E;", RLO),
        ("&#X202E;", RLO),
        ("&#8238;", RLO),
        ("&#x202D;", LRO),
        ("&#8237;", LRO),
    ],
)
def test_html_entities_are_reported(entity, char):
    """The limitations require the escaped forms to be matched."""
    source = f'<a href="/x{entity}y">label</a>'
    finding = only_finding(source)
    assert finding.evidence["form"] == "html-entity"
    assert finding.evidence["codepoint"] == f"U+{ord(char):04X}"


def test_an_entity_in_a_comment_is_reported():
    source = "<!-- note &#x202E; -->"
    assert reason_of(source) == "comment"


def test_an_entity_location_points_at_the_whole_escape():
    source = '<a href="&#x202E;">label</a>'
    finding = only_finding(source)
    assert finding.location.column == source.index("&#x202E;") + 1


def test_a_css_escape_in_a_style_element_is_reported():
    source = '<style>.a::after { content: "\\202e"; }</style>'
    finding = only_finding(source)
    assert finding.evidence["form"] == "css-escape"


def test_a_css_escape_in_a_style_attribute_is_reported():
    source = "<p style=\"content: '\\202e'\">x</p>"
    assert only_finding(source).evidence["form"] == "css-escape"


def test_the_escaped_form_is_explained_as_equivalent():
    source = '<a href="&#x202E;x">label</a>'
    explanation = only_finding(source).explanation
    assert explanation is not None
    assert "not safer" in explanation


def test_a_backslash_sequence_in_ordinary_text_is_not_an_escape():
    """Outside CSS a backslash is a literal character."""
    source = f"<p>{RLO}a{PDF} path\\202e here</p>"
    assert rule_findings_for(source) == ()


def test_an_entity_is_not_also_reported_by_bd_uni_001():
    """BD-UNI-001 is specified against literal codepoints only."""
    source = '<a href="&#x202E;x">label</a>'
    assert [f.rule_id for f in findings_for(source)] == [RULE_ID]


# ========================================================== negative cases


@pytest.mark.parametrize("char", [LRE, RLE, PDF])
def test_embeddings_are_never_reported_by_this_rule(char):
    """Only an override can make display order differ from storage order."""
    source = f'<a href="/x{char}y">label{char}</a>'
    assert rule_findings_for(source) == ()


def test_an_embedding_in_a_comment_is_not_reported():
    source = f"<!-- note {RLE} -->"
    assert rule_findings_for(source) == ()


def test_a_document_with_no_controls_produces_nothing():
    source = f"<p>{ARABIC}</p><a href='/x'>English label</a>"
    assert rule_findings_for(source) == ()


def test_an_empty_document_produces_nothing():
    assert rule_findings_for("") == ()


def test_isolate_controls_are_not_reported():
    source = f"<a href='/x'>{ARABIC} {LRI}John{PDI}</a>"
    assert rule_findings_for(source) == ()


def test_the_word_rlo_in_prose_is_not_reported():
    """Documentation about the attack must not trip the rule."""
    source = (
        "<p>U+202E RIGHT-TO-LEFT OVERRIDE is the Trojan Source mechanism."
        " Avoid RLO and LRO in filenames.</p>"
    )
    assert rule_findings_for(source) == ()


def test_the_rules_own_documentation_text_is_not_reported():
    """DETECTION_RULES.md writes the controls as \\u202E, not literally."""
    source = (
        '<pre><code>&lt;a href="/files/invoice\\u202Efdp.exe"&gt;</code></pre>'
    )
    assert rule_findings_for(source) == ()


# ========================================================== boundary cases


def test_an_override_as_the_entire_document_is_reported():
    finding = only_finding(RLO)
    assert (finding.location.line, finding.location.column) == (1, 1)


def test_an_override_at_the_end_of_a_file_is_reported():
    source = f"<p>text</p>{RLO}"
    assert only_finding(source).location.column == len("<p>text</p>") + 1


def test_two_overrides_on_one_line_get_distinct_columns():
    source = f'<a href="/a{RLO}b">x{RLO}y</a>'
    columns = [f.location.column for f in rule_findings_for(source)]
    assert len(columns) == 2
    assert len(set(columns)) == 2
    assert columns == sorted(columns)


def test_overrides_on_separate_lines_report_separate_lines():
    source = f'<a href="/a{RLO}">x</a>\n<!-- {RLO} -->'
    lines = [f.location.line for f in rule_findings_for(source)]
    assert lines == [1, 2]


def test_the_column_counts_characters_not_bytes():
    source = f'<p title="{HEBREW}{RLO}">x</p>'
    finding = only_finding(source)
    assert finding.location.column == len('<p title="') + len(HEBREW) + 1


def test_malformed_markup_does_not_crash_the_rule():
    report = analyze_source(f"<<>{RLO}</></p", "page.html")
    assert [d for d in report.diagnostics if d.level == "error"] == []


def test_an_override_in_an_unterminated_tag_is_reported():
    assert len(rule_findings_for(f'<a href="/x{RLO}')) == 1


def test_a_script_body_override_is_reported_via_the_catch_all():
    """Test plan EC-11: script bodies are still scanned."""
    source = f'<script>var s = "{RLO}";</script>'
    assert reason_of(source) == "unbalanced-file"


# ======================================================== finding metadata


def test_the_severity_is_error():
    """The risk does not depend on design intent, so NFR-01 permits Error."""
    source = f'<a href="/x{RLO}y">label</a>'
    assert only_finding(source).severity is Severity.ERROR


def test_the_category_is_unicode_controls():
    source = f'<a href="/x{RLO}y">label</a>'
    assert only_finding(source).category is Category.UNICODE_CONTROLS


def test_the_false_positive_risk_is_low():
    source = f'<a href="/x{RLO}y">label</a>'
    assert only_finding(source).false_positive_risk is FalsePositiveRisk.LOW


def test_the_confidence_is_high():
    source = f'<a href="/x{RLO}y">label</a>'
    assert only_finding(source).confidence >= 0.9


def test_the_finding_links_to_its_documentation():
    source = f'<a href="/x{RLO}y">label</a>'
    assert only_finding(source).docs_anchor == (
        "DETECTION_RULES.md#bd-uni-002"
    )


def test_the_message_names_the_codepoint_and_the_risk():
    source = f'<a href="/x{RLO}y">label</a>'
    message = only_finding(source).message
    assert "U+202E" in message
    assert "RLO" in message
    assert "differ" in message


def test_the_explanation_names_the_attack_class():
    source = f'<a href="/x{RLO}y">label</a>'
    explanation = only_finding(source).explanation
    assert explanation is not None
    assert "Trojan Source" in explanation


def test_the_suggestion_offers_bdo_as_the_visible_alternative():
    source = f'<a href="/x{RLO}y">label</a>'
    suggestion = only_finding(source).suggestion
    assert suggestion is not None
    assert "bdo" in suggestion.lower()


def test_the_finding_is_serialisable():
    source = f'<a href="/x{RLO}y">label</a>'
    data = only_finding(source).to_json()
    assert data["ruleId"] == RULE_ID
    assert data["severity"] == "error"
    assert data["evidence"]["reason"] == "attribute-value"


def test_the_snippet_marks_the_override_position():
    source = f'<a href="/x{RLO}y">label</a>'
    finding = only_finding(source)
    assert finding.snippet is not None
    marker_line = finding.snippet.splitlines()[1]
    assert marker_line.index("^") == finding.location.column - 1


# ============================================ interaction with BD-UNI-001


def test_a_literal_override_is_reported_by_both_rules():
    """Different rule ids at one location are not duplicates (FR-17)."""
    source = f'<a href="/x{RLO}y">label</a>'
    by_rule = {f.rule_id: f for f in findings_for(source)}
    assert sorted(by_rule) == ["BD-UNI-001", "BD-UNI-002"]
    assert by_rule["BD-UNI-001"].location == by_rule["BD-UNI-002"].location


def test_the_two_findings_carry_different_severities():
    source = f'<a href="/x{RLO}y">label</a>'
    severities = {f.rule_id: f.severity for f in findings_for(source)}
    assert severities["BD-UNI-001"] is Severity.WARNING
    assert severities["BD-UNI-002"] is Severity.ERROR


def test_the_cross_reference_is_recorded_on_both_findings():
    source = f'<a href="/x{RLO}y">label</a>'
    by_rule = {f.rule_id: f for f in findings_for(source)}
    assert by_rule["BD-UNI-001"].evidence["escalatedByBdUni002"] is True
    assert by_rule["BD-UNI-002"].evidence["alsoReportedByBdUni001"] is True


def test_an_escaped_override_is_reported_by_this_rule_alone():
    source = '<a href="&#x202E;x">label</a>'
    finding = only_finding(source)
    assert finding.evidence["alsoReportedByBdUni001"] is False
    assert [f.rule_id for f in findings_for(source)] == [RULE_ID]


def test_this_rule_still_fires_when_bd_uni_001_is_disabled():
    """FR-31. The Error must not depend on the Warning being enabled."""
    source = f'<a href="/x{RLO}y">label</a>'
    options = AnalysisOptions(disabled_rules=("BD-UNI-001",))
    report = analyze_source(source, "page.html", options=options)
    assert [f.rule_id for f in report.findings] == [RULE_ID]


def test_the_two_rules_do_not_each_report_twice():
    """One occurrence yields one finding per rule, never two (FR-17)."""
    source = f'<a href="/x{RLO}y">label</a>'
    found = findings_for(source)
    assert len(found) == 2
    assert len({f.dedupe_key for f in found}) == 2


# ============================================================== fixtures


def test_the_href_spoofing_fixture_reports_both_positions():
    source = read_fixture("positive/BD-UNI-002_href_spoofing.html")
    found = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(found) == 2
    assert [f.evidence["reason"] for f in found] == [
        "attribute-value",
        "anchor-text",
    ]
    assert all(f.severity is Severity.ERROR for f in found)


def test_the_comment_fixture_reports_only_the_comment_override():
    source = read_fixture("positive/BD-UNI-002_comment_override.html")
    found = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(found) == 1
    assert found[0].evidence["reason"] == "comment"


def test_the_escaped_forms_fixture_reports_three_escapes_and_no_literals():
    source = read_fixture("positive/BD-UNI-002_escaped_forms.html")
    found = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(found) == 3
    assert {f.evidence["form"] for f in found} == {
        "css-escape", "html-entity",
    }
    assert [f for f in findings_for(source) if f.rule_id == "BD-UNI-001"] == []


def test_the_lone_override_fixture_uses_the_catch_all_reason():
    source = read_fixture(
        "positive/BD-UNI-002_unbalanced_lone_override.html"
    )
    found = [f for f in findings_for(source) if f.rule_id == RULE_ID]
    assert len(found) == 1
    assert found[0].evidence["reason"] == "unbalanced-file"


def test_the_all_five_controls_fixture_is_silent_for_this_rule():
    """Balanced, and in plain text: BD-UNI-001's fixture, not this rule's."""
    source = read_fixture("positive/BD-UNI-001_all_five_controls.html")
    assert [f for f in findings_for(source) if f.rule_id == RULE_ID] == []


# ================================================================ corpora


def test_the_clean_corpus_produces_no_errors(clean_corpus):
    """NFR-02, the precision guarantee this Error rule must not break."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_the_clean_corpus_produces_no_findings_from_this_rule(clean_corpus):
    report = analyze(clean_corpus)
    found = [f for f in report.findings if f.rule_id == RULE_ID]
    assert found == [], f"clean corpus produced {RULE_ID}: {found}"


def test_the_existing_acceptance_pages_are_unaffected(repo_root):
    """Neither test page holds an override, so this rule must stay silent."""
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
        f'<a href="/x{RLO}y">label</a>'
    )
    assert rule_findings_for(source) == ()


def test_suppressing_this_rule_leaves_bd_uni_001_reporting():
    """The Warning is independent; suppression is per rule id."""
    source = (
        f"<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        f'<a href="/x{RLO}y">label</a>'
    )
    assert [f.rule_id for f in findings_for(source)] == ["BD-UNI-001"]
