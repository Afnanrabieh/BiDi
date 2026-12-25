"""BD-MIX-002 -- unknown-direction interpolated value not isolated.

Rule specification: docs/DETECTION_RULES.md, anchor bd-mix-002.

Four decisions taken before implementation are pinned here by name, because
the specification does not settle them and a future reader would otherwise
have to guess how the rule was meant to behave:

* **A wrapper carrying a sentence does not isolate.** Read literally, "not
  enclosed by ... an element with an explicit ``dir``" exempts the rule's own
  incorrect example, since its ``<p>`` carries ``dir="rtl"``. The whole
  isolation scope is therefore measured -- see
  :func:`test_the_specifications_incorrect_example_is_reported` and the
  "isolation scope" section.
* **The rule runs on left-to-right pages too**, at lower confidence; there is
  no base-direction gate. See
  :func:`test_an_ltr_only_page_is_reported_at_the_lower_tier`.
* **A direction-neutral name lowers confidence and never exempts.** See the
  "neutral identifiers" section.
* **A ``<bdo>`` with a valid ``dir`` is an isolation boundary**, leaving the
  internal-order problem to the unbuilt BD-MIX-005. See
  :func:`test_bdo_with_a_valid_dir_isolates`.

Every fixture declares ``dir`` on ``<html>`` on purpose. Without it a
``<p dir="rtl">`` holding most of the page's text makes BD-DIR-004 fire as
well, which is correct behaviour for that rule but would perturb assertions
that are about this one.
"""

from __future__ import annotations

import io

import pytest

from bidi_checker.analyzer import AnalysisOptions, analyze, analyze_source
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from bidi_checker.rules.mixed import (
    CONFIDENCE_WITHOUT_RTL_EVIDENCE,
    CONFIDENCE_WITH_RTL_EVIDENCE,
    NEUTRAL_IDENTIFIER_PENALTY,
)
from conftest import ARABIC, read_fixture

RULE_ID = "BD-MIX-002"

AR_GREET = "\u0623\u0647\u0644\u0627\u064b\u060c"
AR_TAIL = "\u0644\u062f\u064a\u0643 3 \u0631\u0633\u0627\u0626\u0644."
HE_GREET = "\u05e9\u05dc\u05d5\u05dd,"
HE_TAIL = "\u05d9\u05e9 \u05dc\u05da 3 \u05d4\u05d5\u05d3\u05e2\u05d5\u05ea."

LRI = "\u2066"
RLI = "\u2067"
FSI = "\u2068"
PDI = "\u2069"


def document(body: str, html_attrs: str = ' lang="ar" dir="rtl"') -> str:
    """A minimal document whose ``<body>`` content starts on line 4."""
    return (
        "<!DOCTYPE html>\n"
        f"<html{html_attrs}>\n"
        '<head><meta charset="UTF-8"></head>\n'
        f"<body>{body}</body>\n"
        "</html>\n"
    )


def findings_for(source: str, path: str = "page.html"):
    return analyze_source(source, path).findings


def rule_findings_for(source: str, path: str = "page.html"):
    """Only this rule's findings, so another rule firing cannot mask it."""
    return tuple(f for f in findings_for(source, path) if f.rule_id == RULE_ID)


def matched(source: str) -> list[str]:
    return [f.evidence["matchedText"] for f in rule_findings_for(source)]


# ============================================================== positives


def test_the_specifications_incorrect_example_is_reported():
    """The canonical defect, verbatim from DETECTION_RULES.md.

    Its ``<p>`` carries an explicit ``dir``, so a literal reading of the
    detection logic would exempt it. It must fire.
    """
    source = document(
        f'<p dir="rtl">{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>'
    )
    (finding,) = rule_findings_for(source)
    assert finding.evidence["matchedText"] == "{{ userName }}"


def test_the_specifications_correct_example_is_not_reported():
    source = document(
        f'<p dir="rtl">{AR_GREET} <bdi>{{{{ userName }}}}</bdi>! {AR_TAIL}</p>'
    )
    assert rule_findings_for(source) == ()


@pytest.mark.parametrize(
    "placeholder",
    [
        "{{ userName }}",
        "{ userName }",
        "${ userName }",
        "<%= userName %>",
        "{% user %}",
        "%s",
        "%(userName)s",
    ],
)
def test_every_documented_syntax_fires(placeholder):
    source = document(f"<p>{AR_GREET} {placeholder}! {AR_TAIL}</p>")
    assert len(rule_findings_for(source)) == 1


@pytest.mark.parametrize(
    "greeting, tail",
    [(AR_GREET, AR_TAIL), (HE_GREET, HE_TAIL)],
)
def test_arabic_and_hebrew_pages_both_fire(greeting, tail):
    source = document(f"<p>{greeting} {{{{ userName }}}}! {tail}</p>")
    assert len(rule_findings_for(source)) == 1


def test_a_mixed_arabic_and_hebrew_page_fires_once_per_placeholder():
    source = document(
        f"<p>{AR_GREET} {{{{ userName }}}}!</p>"
        f"<p>{HE_GREET} {{{{ city }}}}!</p>"
    )
    assert matched(source) == ["{{ userName }}", "{{ city }}"]


def test_several_placeholders_in_one_text_node_each_fire():
    source = document(f"<p>{{{{ a }}}} {AR_GREET} {{{{ b }}}} {AR_TAIL}</p>")
    assert matched(source) == ["{{ a }}", "{{ b }}"]


@pytest.mark.parametrize(
    "name, count",
    [
        ("BD-MIX-002_unisolated_name_ar.html", 2),
        ("BD-MIX-002_unisolated_name_he.html", 2),
        ("BD-MIX-002_multiple_syntaxes.html", 7),
        ("BD-MIX-002_bare_span_no_dir.html", 2),
    ],
)
def test_the_fixture_corpus_fires_as_expected(name, count):
    source = read_fixture(f"positive/{name}")
    found = rule_findings_for(source, name)
    assert len(found) == count, (name, [f.evidence for f in found])


@pytest.mark.parametrize(
    "name",
    [
        "BD-MIX-002_unisolated_name_ar.html",
        "BD-MIX-002_unisolated_name_he.html",
        "BD-MIX-002_multiple_syntaxes.html",
        "BD-MIX-002_bare_span_no_dir.html",
    ],
)
def test_the_positive_fixtures_fire_no_other_rule(name):
    """Each dirty fixture holds this rule's problem and as little else."""
    source = read_fixture(f"positive/{name}")
    others = {
        f.rule_id for f in findings_for(source, name) if f.rule_id != RULE_ID
    }
    assert others == set(), (name, others)


# ======================================================= isolation: <bdi>


def test_a_bdi_wrapper_isolates():
    source = document(f'<p dir="rtl">{AR_GREET} <bdi>{{{{ x }}}}</bdi>!</p>')
    assert rule_findings_for(source) == ()


def test_a_bdi_wrapper_needs_no_dir():
    source = document(f"<p>{AR_GREET} <bdi>{{{{ x }}}}</bdi>! {AR_TAIL}</p>")
    assert rule_findings_for(source) == ()


def test_a_bdi_with_an_explicit_dir_isolates():
    source = document(
        f'<p>{AR_GREET} <bdi dir="ltr">{{{{ x }}}}</bdi>! {AR_TAIL}</p>'
    )
    assert rule_findings_for(source) == ()


def test_a_nested_element_inside_a_bdi_is_still_isolated():
    source = document(
        f"<p>{AR_GREET} <bdi><span>{{{{ x }}}}</span></bdi>! {AR_TAIL}</p>"
    )
    assert rule_findings_for(source) == ()


def test_a_bdi_carrying_other_strong_text_does_not_isolate():
    """An approved consequence of measuring the whole scope: strong text
    sharing the wrapper is text the value can still reorder against."""
    source = document(f"<p>{AR_GREET} <bdi>Hello {{{{ x }}}}</bdi>!</p>")
    assert len(rule_findings_for(source)) == 1


def test_a_bdi_outside_the_placeholder_does_not_isolate_it():
    source = document(
        f"<p>{AR_GREET} <bdi>{ARABIC}</bdi> {{{{ x }}}} {AR_TAIL}</p>"
    )
    assert len(rule_findings_for(source)) == 1


# ================================================= isolation: explicit dir


@pytest.mark.parametrize("value", ["ltr", "rtl", "auto", "LTR", "RTL", "Auto"])
def test_an_explicit_dir_wrapper_isolates_in_any_ascii_case(value):
    source = document(
        f'<p dir="rtl">{AR_GREET} <span dir="{value}">{{{{ x }}}}'
        f"</span>! {AR_TAIL}</p>"
    )
    assert rule_findings_for(source) == ()


def test_dir_auto_on_the_wrapper_isolates():
    """Named explicitly by the specification as an acceptable alternative."""
    source = document(
        f'<p dir="rtl">{AR_GREET} <span dir="auto">{{{{ x }}}}</span>!</p>'
    )
    assert rule_findings_for(source) == ()


def test_a_templated_dir_on_the_wrapper_counts_as_a_declaration():
    """The tool cannot see what is substituted, so it does not report."""
    source = document(
        f'<p dir="rtl">{AR_GREET} <span dir="{{{{ d }}}}">{{{{ x }}}}'
        f"</span>!</p>"
    )
    assert rule_findings_for(source) == ()


@pytest.mark.parametrize("value", ["right", "", "rtl ltr", "0"])
def test_an_invalid_dir_on_the_wrapper_does_not_isolate(value):
    """A browser ignores an unusable value, so the content is not isolated."""
    source = document(
        f'<p dir="rtl">{AR_GREET} <span dir="{value}">{{{{ x }}}}'
        f"</span>! {AR_TAIL}</p>"
    )
    assert len(rule_findings_for(source)) == 1


def test_a_bare_span_does_not_isolate():
    source = document(
        f'<p dir="rtl">{AR_GREET} <span>{{{{ x }}}}</span>! {AR_TAIL}</p>'
    )
    assert len(rule_findings_for(source)) == 1


@pytest.mark.parametrize("tag", ["code", "kbd", "samp", "em", "strong"])
def test_elements_with_no_directional_behaviour_do_not_isolate(tag):
    """BD-MIX-004 says a bare <code> does not isolate; nor do these."""
    source = document(
        f"<p>{AR_GREET} <{tag}>{{{{ x }}}}</{tag}>! {AR_TAIL}</p>"
    )
    assert len(rule_findings_for(source)) == 1


def test_bdo_with_a_valid_dir_isolates():
    """It isolates from the surroundings; the override inside it is
    BD-MIX-005's finding, not this rule's."""
    source = document(
        f'<p>{AR_GREET} <bdo dir="ltr">{{{{ x }}}}</bdo>! {AR_TAIL}</p>'
    )
    assert rule_findings_for(source) == ()


def test_a_bdo_without_a_dir_does_not_isolate():
    source = document(f"<p>{AR_GREET} <bdo>{{{{ x }}}}</bdo>! {AR_TAIL}</p>")
    assert len(rule_findings_for(source)) == 1


# ======================================================== isolation scope


def test_a_wrapper_holding_the_sentence_does_not_isolate():
    source = document(
        f'<p dir="rtl">{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>'
    )
    assert len(rule_findings_for(source)) == 1


def test_a_wrapper_holding_only_the_placeholder_isolates():
    """Nothing shares the scope, so nothing can be reordered against."""
    source = document('<p dir="rtl">{{ userName }}</p>')
    assert rule_findings_for(source) == ()


def test_a_wrapper_holding_only_neutral_text_isolates():
    """Digits and punctuation are weak or neutral, not strong (TR-05)."""
    source = document('<p dir="rtl">({{ userName }}) 2026-01-01</p>')
    assert rule_findings_for(source) == ()


def test_scope_text_is_read_through_the_whole_subtree_not_just_direct_text():
    """The approved refinement: a descendant's strong text counts."""
    source = document(
        f'<div dir="rtl"><span>{ARABIC}</span><p>{{{{ x }}}}</p></div>'
    )
    assert len(rule_findings_for(source)) == 1


def test_an_independently_isolated_descendant_is_excluded_from_the_scope():
    """Its text belongs to the nested scope, not to this wrapper's."""
    source = document(f'<div dir="rtl"><bdi>{ARABIC}</bdi> {{{{ x }}}} </div>')
    assert rule_findings_for(source) == ()


def test_a_descendant_with_its_own_dir_is_excluded_from_the_scope():
    source = document(
        f'<div dir="rtl"><span dir="rtl">{ARABIC}</span> {{{{ x }}}} </div>'
    )
    assert rule_findings_for(source) == ()


def test_placeholders_are_removed_before_the_scope_is_measured():
    """Two placeholders sharing a wrapper do not isolate each other, and
    neither counts as the other's surrounding strong text."""
    source = document('<p dir="rtl">{{ a }} {{ b }}</p>')
    assert rule_findings_for(source) == ()


def test_the_nearest_wrapper_is_the_one_consulted():
    source = document(
        f'<div dir="rtl">{ARABIC}<span dir="ltr">{{{{ x }}}}</span></div>'
    )
    assert rule_findings_for(source) == ()


def test_a_placeholder_with_no_wrapper_at_all_is_reported():
    source = (
        "<!DOCTYPE html>\n<html>\n<body>\n"
        f"<p>{AR_GREET} {{{{ x }}}}! {AR_TAIL}</p>\n</body>\n</html>\n"
    )
    assert len(rule_findings_for(source)) == 1


def test_the_root_dir_alone_does_not_isolate():
    """``<html dir="rtl">`` is a wrapper, but it holds the whole page."""
    source = document(f"<p>{AR_GREET} {{{{ x }}}}! {AR_TAIL}</p>")
    assert len(rule_findings_for(source)) == 1


def test_text_in_script_and_style_is_not_scope_text():
    """EC-11: code is not page content, in either direction of the test."""
    source = document(
        f'<div dir="rtl"><script>var a = "{ARABIC}";</script>'
        f"{{{{ x }}}}</div>"
    )
    assert rule_findings_for(source) == ()


# ====================================================== isolate controls


def test_isolate_controls_around_the_placeholder_isolate_it():
    source = document(
        f'<p dir="rtl">{AR_GREET} {FSI}{{{{ x }}}}{PDI}! {AR_TAIL}</p>'
    )
    assert rule_findings_for(source) == ()


@pytest.mark.parametrize("initiator", [LRI, RLI, FSI])
def test_every_isolate_initiator_is_accepted(initiator):
    source = document(
        f'<p dir="rtl">{AR_GREET} {initiator}{{{{ x }}}}{PDI}!</p>'
    )
    assert rule_findings_for(source) == ()


def test_an_isolate_closed_before_the_placeholder_does_not_isolate_it():
    """'A control somewhere in this node' is not the question asked."""
    source = document(
        f'<p dir="rtl">{FSI}{ARABIC}{PDI} {{{{ x }}}}! {AR_TAIL}</p>'
    )
    assert len(rule_findings_for(source)) == 1


def test_an_isolate_opened_after_the_placeholder_does_not_isolate_it():
    source = document(
        f'<p dir="rtl">{AR_GREET} {{{{ x }}}} {FSI}{ARABIC}{PDI}</p>'
    )
    assert len(rule_findings_for(source)) == 1


def test_a_lone_pop_directional_isolate_does_not_isolate():
    source = document(
        f'<p dir="rtl">{PDI}{AR_GREET} {{{{ x }}}}! {AR_TAIL}</p>'
    )
    assert len(rule_findings_for(source)) == 1


def test_an_isolate_in_a_different_text_node_does_not_isolate():
    source = document(
        f'<p dir="rtl"><span>{FSI}{ARABIC}{PDI}</span>'
        f"{AR_GREET} {{{{ x }}}}! {AR_TAIL}</p>"
    )
    assert len(rule_findings_for(source)) == 1


def test_nested_isolates_around_the_placeholder_still_isolate():
    source = document(
        f'<p dir="rtl">{FSI}{LRI}{{{{ x }}}}{PDI}{PDI} {AR_GREET}'
        f" {AR_TAIL}</p>"
    )
    assert rule_findings_for(source) == ()


def test_isolate_controls_do_not_make_the_unicode_rules_fire():
    """U+2066-U+2069 are the modern controls BD-UNI-001 recommends."""
    source = document(
        f'<p dir="rtl">{AR_GREET} {FSI}{{{{ x }}}}{PDI}! {AR_TAIL}</p>'
    )
    assert findings_for(source) == ()


# ============================================================ out of scope


def test_a_placeholder_in_an_attribute_is_not_reported():
    source = document(
        f'<p dir="rtl" title="{{{{ userName }}}}">{AR_GREET} {AR_TAIL}</p>'
    )
    assert rule_findings_for(source) == ()


@pytest.mark.parametrize("attribute", ["alt", "title", "placeholder", "value"])
def test_no_attribute_value_is_reported(attribute):
    source = document(
        f'<p dir="rtl"><input {attribute}="{{{{ x }}}}"> {AR_GREET}</p>'
    )
    assert rule_findings_for(source) == ()


def test_a_templated_dir_attribute_is_not_reported_by_this_rule():
    """BD-DIR-003 owns the attribute case and exempts it; so does this."""
    source = read_fixture("clean/clean_dir_templated.html")
    assert rule_findings_for(source, "clean_dir_templated.html") == ()


def test_a_placeholder_in_a_comment_is_not_reported():
    source = document(
        f"<!-- {{{{ userName }}}} --><p>{AR_GREET} {AR_TAIL}</p>"
    )
    assert rule_findings_for(source) == ()


def test_a_placeholder_in_a_script_is_not_reported():
    source = document(
        f'<script>var name = "{{{{ userName }}}}";</script>'
        f"<p>{AR_GREET} {AR_TAIL}</p>"
    )
    assert rule_findings_for(source) == ()


def test_a_placeholder_in_a_style_is_not_reported():
    source = document(
        "<style>.a { color: red }</style>" f"<p>{AR_GREET} {AR_TAIL}</p>"
    )
    assert rule_findings_for(source) == ()


def test_a_comment_decoy_is_located_at_the_page_text_occurrence():
    source = document(
        f"<!-- {{{{ userName }}}} --><p>{AR_GREET} {{{{ userName }}}}!"
        f" {AR_TAIL}</p>"
    )
    (finding,) = rule_findings_for(source)
    line = source.splitlines()[finding.location.line - 1]
    assert line.rindex("{{") + 1 == finding.location.column


# ================================================================= <title>


def test_a_placeholder_in_a_title_is_reported():
    """Kept in scope: text_nodes() returns it, and the value is as
    reorderable there as anywhere else."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar" dir="rtl">\n'
        f'<head><meta charset="UTF-8"><title>{AR_GREET} {{{{ userName }}}}'
        f"! {AR_TAIL}</title></head>\n"
        "<body><p>x</p></body>\n"
        "</html>\n"
    )
    (finding,) = rule_findings_for(source)
    assert finding.element.tag == "title"


def test_the_title_suggestion_names_isolate_controls_not_bdi():
    """<title> admits no child elements, so <bdi> cannot be applied there."""
    source = (
        "<!DOCTYPE html>\n"
        '<html lang="ar" dir="rtl">\n'
        f"<head><title>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</title>"
        "</head>\n"
        "<body><p>x</p></body>\n"
        "</html>\n"
    )
    (finding,) = rule_findings_for(source)
    assert "U+2068" in finding.suggestion and "U+2069" in finding.suggestion
    assert "cannot be used inside it" in finding.suggestion
    assert "Wrap the value in <bdi>" not in finding.suggestion


def test_the_textarea_suggestion_offers_dir_on_the_element_itself():
    source = document(
        f"<textarea>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</textarea>"
    )
    (finding,) = rule_findings_for(source)
    assert 'dir="auto"' in finding.suggestion
    assert "Wrap the value in <bdi>" not in finding.suggestion


def test_the_option_suggestion_offers_dir_on_the_element_itself():
    source = document(
        f"<select><option>{AR_GREET} {{{{ city }}}}! {AR_TAIL}</option>"
        "</select>"
    )
    (finding,) = rule_findings_for(source)
    assert 'dir="auto"' in finding.suggestion


def test_an_ordinary_element_is_told_to_use_bdi():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert "<bdi>{{ userName }}</bdi>" in finding.suggestion


# ========================================================== confidence


def test_an_rtl_page_is_reported_at_the_higher_tier():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.confidence == CONFIDENCE_WITH_RTL_EVIDENCE
    assert finding.evidence["rtlEvidence"] is True


def test_an_ltr_only_page_is_reported_at_the_lower_tier():
    """No base-direction gate: the rule runs on LTR pages too."""
    source = document(
        "<p>Welcome back, {{ userName }}! You have 3 messages.</p>",
        html_attrs=' lang="en" dir="ltr"',
    )
    (finding,) = rule_findings_for(source)
    assert finding.confidence == CONFIDENCE_WITHOUT_RTL_EVIDENCE
    assert finding.evidence["rtlEvidence"] is False


def test_an_rtl_declaration_without_rtl_text_is_still_rtl_evidence():
    """A fully templated RTL page has no literal Arabic in it yet."""
    source = document(
        '<p dir="rtl">Welcome, {{ userName }}, to {{ siteName }} today.</p>',
        html_attrs=' lang="ar" dir="ltr"',
    )
    found = rule_findings_for(source)
    assert found
    for finding in found:
        assert finding.confidence == CONFIDENCE_WITH_RTL_EVIDENCE


def test_a_hebrew_page_is_rtl_evidence():
    source = document(
        f"<p>{HE_GREET} {{{{ userName }}}}! {HE_TAIL}</p>",
        html_attrs=' lang="he" dir="rtl"',
    )
    (finding,) = rule_findings_for(source)
    assert finding.confidence == CONFIDENCE_WITH_RTL_EVIDENCE


def test_confidence_stays_within_range():
    source = document(
        "<p>Welcome back, {{ itemCount }} items waiting for you.</p>",
        html_attrs=' lang="en" dir="ltr"',
    )
    found = rule_findings_for(source)
    assert found
    for finding in found:
        assert 0.0 <= finding.confidence <= 1.0


# ================================================== neutral identifiers


@pytest.mark.parametrize(
    "name", ["id", "account_id", "itemCount", "total", "num", "qty", "index"]
)
def test_a_neutral_identifier_lowers_confidence_without_exempting(name):
    source = document(f"<p>{AR_GREET} {{{{ {name} }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.evidence["neutralIdentifier"] is True
    assert finding.confidence == round(
        CONFIDENCE_WITH_RTL_EVIDENCE - NEUTRAL_IDENTIFIER_PENALTY, 2
    )


@pytest.mark.parametrize(
    "name", ["idiom", "userName", "city", "productTitle", "identity"]
)
def test_an_unrelated_identifier_is_not_treated_as_neutral(name):
    source = document(f"<p>{AR_GREET} {{{{ {name} }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.evidence["neutralIdentifier"] is False
    assert finding.confidence == CONFIDENCE_WITH_RTL_EVIDENCE


def test_a_neutral_identifier_on_an_ltr_page_lowers_both_tiers():
    source = document(
        "<p>You have {{ itemCount }} new messages waiting.</p>",
        html_attrs=' lang="en" dir="ltr"',
    )
    (finding,) = rule_findings_for(source)
    assert finding.confidence == round(
        CONFIDENCE_WITHOUT_RTL_EVIDENCE - NEUTRAL_IDENTIFIER_PENALTY, 2
    )


def test_the_explanation_names_the_neutral_identifier():
    source = document(f"<p>{AR_GREET} {{{{ itemCount }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert "count" in finding.explanation


# ============================================================== location


def test_the_finding_points_at_the_placeholder_not_the_element():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    line = source.splitlines()[finding.location.line - 1]
    assert line.index("{{") + 1 == finding.location.column


def test_the_end_column_covers_the_whole_placeholder():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    width = finding.location.end_column - finding.location.column + 1
    assert width == len("{{ userName }}")


def test_two_placeholders_on_one_line_get_distinct_columns():
    source = document(f"<p>{{{{ x }}}} {AR_GREET} {{{{ x }}}} {AR_TAIL}</p>")
    first, second = rule_findings_for(source)
    assert first.location.column != second.location.column
    assert first.location.line == second.location.line


def test_a_multi_line_text_node_reports_the_placeholders_own_line():
    source = document(
        f"<p>\n  {AR_GREET}\n  {{{{ userName }}}}\n  {AR_TAIL}\n</p>"
    )
    (finding,) = rule_findings_for(source)
    assert source.splitlines()[finding.location.line - 1].strip() == (
        "{{ userName }}"
    )


def test_columns_count_characters_on_an_arabic_line():
    """EN-04: an Arabic character is one column."""
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    line = source.splitlines()[finding.location.line - 1]
    assert line[finding.location.column - 1:].startswith("{{ userName }}")


def test_the_snippet_marks_the_placeholder():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert "^" in finding.snippet
    assert finding.snippet.count("^") == len("{{ userName }}")


def test_an_entity_decoded_placeholder_is_skipped_not_mislocated():
    source = document(f"<p>{AR_GREET} {{{{ a &amp; b }}}}! {AR_TAIL}</p>")
    assert rule_findings_for(source) == ()


# ============================================== message and metadata


def test_the_finding_carries_the_documented_classification():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.rule_id == RULE_ID
    assert finding.category is Category.MIXED_CONTENT
    assert finding.severity is Severity.WARNING
    assert finding.false_positive_risk is FalsePositiveRisk.LOW


def test_the_message_names_the_placeholder():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert "{{ userName }}" in finding.message


def test_the_finding_has_an_explanation_and_a_suggestion():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.explanation and finding.suggestion


def test_the_element_reference_names_the_containing_element():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.element.tag == "p"
    assert "p" in finding.element.selector


def test_the_evidence_records_the_decision_inputs():
    source = document(f"<p>{AR_GREET} {{{{ itemCount }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.evidence["matchedText"] == "{{ itemCount }}"
    assert finding.evidence["identifierWords"] == ["item", "count"]
    assert finding.evidence["neutralIdentifier"] is True
    assert finding.evidence["containingElement"] == "p"


def test_the_finding_links_to_its_documentation_anchor():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    assert finding.docs_anchor == "DETECTION_RULES.md#bd-mix-002"


def test_the_finding_serialises_to_json():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    (finding,) = rule_findings_for(source)
    data = finding.to_json()
    assert data["ruleId"] == RULE_ID
    assert data["severity"] == "warning"
    assert data["location"]["column"] >= 1


# ========================================== interaction with other rules


def test_bd_dir_001_is_unaffected():
    """An Arabic page with no root dir still produces its Error."""
    source = (
        '<!DOCTYPE html>\n<html lang="ar">\n'
        '<head><meta charset="UTF-8"></head>\n'
        f"<body><p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p></body>\n"
        "</html>\n"
    )
    ids = {f.rule_id for f in findings_for(source)}
    assert "BD-DIR-001" in ids and RULE_ID in ids


def test_bd_dir_002_is_unaffected():
    source = document(
        f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>",
        html_attrs=' lang="ar" dir="ltr"',
    )
    ids = {f.rule_id for f in findings_for(source)}
    assert "BD-DIR-002" in ids and RULE_ID in ids


def test_bd_dir_003_still_exempts_a_templated_dir():
    source = document(
        f'<p dir="{{{{ d }}}}">{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>'
    )
    assert [f.rule_id for f in findings_for(source)] == [RULE_ID]


def test_bd_dir_003_still_reports_an_invalid_dir_on_a_wrapper():
    source = document(
        f'<p dir="rtl">{AR_GREET} <span dir="right">{{{{ x }}}}</span>!'
        f" {AR_TAIL}</p>"
    )
    ids = {f.rule_id for f in findings_for(source)}
    assert "BD-DIR-003" in ids and RULE_ID in ids


def test_bd_dir_004_is_unaffected():
    source = (
        '<!DOCTYPE html>\n<html lang="ar">\n'
        '<head><meta charset="UTF-8"></head>\n'
        f'<body dir="rtl"><p>{AR_GREET} {{{{ userName }}}}!'
        f" {AR_TAIL}</p></body>\n</html>\n"
    )
    ids = {f.rule_id for f in findings_for(source)}
    assert "BD-DIR-004" in ids and RULE_ID in ids


def test_the_unicode_rules_are_unaffected():
    source = document(
        f'<p dir="rtl">{AR_GREET}\u202e{{{{ userName }}}}! {AR_TAIL}</p>'
    )
    ids = {f.rule_id for f in findings_for(source)}
    assert "BD-UNI-001" in ids and RULE_ID in ids


def test_each_rule_reports_its_own_concern_once():
    source = document(
        f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>",
        html_attrs=' lang="ar" dir="ltr"',
    )
    counts: dict[str, int] = {}
    for finding in findings_for(source):
        counts[finding.rule_id] = counts.get(finding.rule_id, 0) + 1
    assert counts == {"BD-DIR-002": 1, RULE_ID: 1}


# ================================================ config and suppression


def test_the_rule_can_be_disabled_by_configuration():
    """FR-31."""
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    report = analyze_source(
        source,
        "page.html",
        AnalysisOptions(disabled_rules=frozenset({RULE_ID})),
    )
    assert [f for f in report.findings if f.rule_id == RULE_ID] == []


def test_the_severity_can_be_overridden():
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    report = analyze_source(
        source,
        "page.html",
        AnalysisOptions(severity_overrides={RULE_ID: Severity.SUGGESTION}),
    )
    (finding,) = [f for f in report.findings if f.rule_id == RULE_ID]
    assert finding.severity is Severity.SUGGESTION


def test_a_suppression_comment_silences_the_rule():
    """FR-32, inherited from the shared mechanism."""
    source = document(
        f"\n<!-- bidi-check-disable-next-line {RULE_ID} -->\n"
        f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>\n"
    )
    assert rule_findings_for(source) == ()


def test_a_suppression_comment_for_another_rule_does_not_silence_this_one():
    source = document(
        "\n<!-- bidi-check-disable-next-line BD-DIR-001 -->\n"
        f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>\n"
    )
    assert len(rule_findings_for(source)) == 1


# ================================================ corpora and determinism


def test_the_clean_corpus_produces_no_errors(clean_corpus):
    """NFR-02, the precision guarantee."""
    report = analyze(clean_corpus)
    errors = [f for f in report.findings if f.severity is Severity.ERROR]
    assert errors == [], f"clean corpus produced errors: {errors}"


def test_the_clean_corpus_produces_no_findings_from_this_rule(clean_corpus):
    report = analyze(clean_corpus)
    found = [f for f in report.findings if f.rule_id == RULE_ID]
    assert found == [], f"{RULE_ID} fired on the clean corpus: {found}"


def test_the_existing_acceptance_pages_are_unaffected(repo_root):
    for name in ("correct.html", "incorrect.html"):
        source = io.open(
            repo_root / "test_pages" / name, encoding="utf-8"
        ).read()
        found = [
            f
            for f in analyze_source(source, name).findings
            if f.rule_id == RULE_ID
        ]
        assert found == [], f"{name} produced {RULE_ID}: {found}"


def test_repeated_runs_are_identical():
    """NFR-05."""
    source = document(f"<p>{AR_GREET} {{{{ userName }}}}! {AR_TAIL}</p>")
    first = [f.to_json() for f in rule_findings_for(source)]
    second = [f.to_json() for f in rule_findings_for(source)]
    assert first == second


def test_findings_at_the_same_place_are_reported_once():
    """FR-17: dedupe must not collapse two genuine placeholders."""
    source = document(f"<p>{{{{ x }}}} {AR_GREET} {{{{ x }}}} {AR_TAIL}</p>")
    assert len(rule_findings_for(source)) == 2


# ============================================== edge cases and robustness


def test_an_empty_document_produces_nothing():
    assert rule_findings_for("") == ()


def test_a_document_with_no_placeholders_produces_nothing():
    source = document(f"<p>{AR_GREET} {AR_TAIL}</p>")
    assert rule_findings_for(source) == ()


def test_prose_with_literal_braces_is_reported():
    """A documented false positive, pinned so it is never a surprise."""
    source = document("<p>Use {braces} like this.</p>", ' lang="en" dir="ltr"')
    assert len(rule_findings_for(source)) == 1


def test_an_unclosed_placeholder_is_not_matched():
    source = document(f"<p>{AR_GREET} {{{{ userName ! {AR_TAIL}</p>")
    assert rule_findings_for(source) == ()


def test_a_percentage_is_not_read_as_a_printf_placeholder():
    source = document(f"<p>{AR_GREET} 50% {AR_TAIL}</p>")
    assert rule_findings_for(source) == ()


def test_malformed_markup_does_not_raise():
    source = f'<html dir="rtl"><p><div>{AR_GREET} {{{{ x }}}}</p>'
    assert isinstance(rule_findings_for(source), tuple)


def test_a_fragment_with_no_html_element_is_analysed():
    source = f'<p dir="rtl">{AR_GREET} {{{{ x }}}}! {AR_TAIL}</p>\n'
    assert len(rule_findings_for(source)) == 1


def test_deeply_nested_markup_completes():
    """EC-07."""
    depth = 200
    inner = f"{AR_GREET} {{{{ x }}}}! {AR_TAIL}"
    source = document("<div>" * depth + inner + "</div>" * depth)
    assert len(rule_findings_for(source)) == 1


def test_a_very_long_single_line_keeps_correct_columns():
    """EC-08: no quadratic blow-up, and the column still points at it."""
    filler = "a" * 100_000
    source = document(f"<p>{filler}{{{{ userName }}}}{AR_GREET}</p>")
    (finding,) = rule_findings_for(source)
    line = source.splitlines()[finding.location.line - 1]
    assert line[finding.location.column - 1:].startswith("{{ userName }}")


def test_crlf_line_endings_report_editor_line_numbers():
    """EC-06."""
    source = document(f"<p>\n{AR_GREET} {{{{ userName }}}}! {AR_TAIL}\n</p>")
    lf = rule_findings_for(source)
    crlf = rule_findings_for(source.replace("\n", "\r\n"))
    assert [f.location.line for f in lf] == [f.location.line for f in crlf]
