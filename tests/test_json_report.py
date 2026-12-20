"""JSON report tests -- schema shape, serialisation, and RTL preservation.

The schema is docs/ARCHITECTURE.md sections 6.1 and 6.2.
"""

from __future__ import annotations

import json

import pytest

from bidi_checker.analyzer import analyze, analyze_source
from bidi_checker.model.report import (
    RULE_SET_VERSION,
    SCHEMA_VERSION,
    TOOL_NAME,
)
from bidi_checker.model.severity import Category, FalsePositiveRisk, Severity
from bidi_checker.reporting import json_report
from conftest import ARABIC, HEBREW

REPORT_KEYS = {
    "schemaVersion",
    "tool",
    "generatedAt",
    "target",
    "configuration",
    "summary",
    "findings",
    "limitations",
    "diagnostics",
}

REQUIRED_FINDING_KEYS = {
    "id",
    "ruleId",
    "category",
    "severity",
    "confidence",
    "falsePositiveRisk",
    "message",
    "location",
    "evidence",
    "relatedLocations",
}


@pytest.fixture()
def report_dict(incorrect_html_path):
    return json_report.to_dict(analyze([incorrect_html_path]))


# ------------------------------------------------------------ report shape


def test_report_has_exactly_the_documented_top_level_keys(report_dict):
    assert set(report_dict) == REPORT_KEYS


def test_report_metadata(report_dict):
    assert report_dict["schemaVersion"] == SCHEMA_VERSION
    assert report_dict["tool"]["name"] == TOOL_NAME
    assert report_dict["tool"]["ruleSetVersion"] == RULE_SET_VERSION
    assert report_dict["generatedAt"].endswith("Z")


def test_target_records_inputs_and_analyzed_files(report_dict):
    """``inputs`` echoes what was asked for, which here is an absolute path;
    ``analyzedFiles`` holds the display paths that findings use."""
    target = report_dict["target"]
    assert len(target["inputs"]) == 1
    assert target["inputs"][0].endswith("test_pages/incorrect.html")
    assert target["analyzedFiles"] == ["test_pages/incorrect.html"]
    assert target["unresolvedReferences"] == []


def test_analyzed_files_match_the_paths_used_in_findings(report_dict):
    analyzed = set(report_dict["target"]["analyzedFiles"])
    reported = {f["location"]["file"] for f in report_dict["findings"]}
    assert reported <= analyzed


def test_configuration_is_echoed_back(report_dict):
    config = report_dict["configuration"]
    assert set(config) == {"disabledRules", "severityOverrides", "strict"}
    assert config["disabledRules"] == []
    assert config["strict"] is False


def test_summary_counts_every_severity_and_groups_by_rule(report_dict):
    summary = report_dict["summary"]
    assert summary["total"] == 1
    assert summary["error"] == 1
    assert summary["warning"] == 0
    assert summary["suggestion"] == 0
    assert summary["visualReview"] == 0
    assert summary["byRule"] == {"BD-DIR-002": 1}
    assert summary["byCategory"] == {"direction-declaration": 1}


def test_limitations_are_always_present(report_dict):
    """FR-23: a report must not invite over-trust."""
    limitations = report_dict["limitations"]
    assert len(limitations) == 4
    joined = " ".join(limitations)
    assert "cascade" in joined
    assert "JavaScript" in joined


def test_limitations_are_present_even_with_no_findings(repo_root):
    report = analyze([repo_root / "test_pages" / "correct.html"])
    data = json_report.to_dict(report)
    assert data["findings"] == []
    assert len(data["limitations"]) == 4


# ----------------------------------------------------------- finding shape


def test_finding_has_the_required_keys(report_dict):
    finding = report_dict["findings"][0]
    assert REQUIRED_FINDING_KEYS <= set(finding)


def test_finding_enum_values_are_the_documented_strings(report_dict):
    finding = report_dict["findings"][0]
    assert finding["severity"] in {s.value for s in Severity}
    assert finding["category"] in {c.value for c in Category}
    assert finding["falsePositiveRisk"] in {r.value for r in FalsePositiveRisk}
    assert finding["severity"] == "error"
    assert finding["category"] == "direction-declaration"


def test_finding_location_matches_the_documented_example(report_dict):
    location = report_dict["findings"][0]["location"]
    assert location == {
        "file": "test_pages/incorrect.html",
        "line": 3,
        "column": 17,
        "endColumn": 25,
    }


def test_single_line_locations_omit_end_line(report_dict):
    assert "endLine" not in report_dict["findings"][0]["location"]


def test_related_locations_are_serialised(report_dict):
    related = report_dict["findings"][0]["relatedLocations"]
    assert len(related) == 1
    assert related[0]["location"]["line"] == 3
    assert related[0]["location"]["column"] == 7
    assert "message" in related[0]


def test_confidence_is_a_number_between_zero_and_one(report_dict):
    confidence = report_dict["findings"][0]["confidence"]
    assert isinstance(confidence, float)
    assert 0.0 <= confidence <= 1.0


def test_finding_id_is_an_eight_character_hex_string(report_dict):
    finding_id = report_dict["findings"][0]["id"]
    assert len(finding_id) == 8
    int(finding_id, 16)  # raises if not hex


# ------------------------------------------------------------ serialisation


def test_report_is_json_serialisable_and_round_trips(report_dict):
    text = json.dumps(report_dict, ensure_ascii=False)
    assert json.loads(text) == report_dict


def test_render_produces_parsable_json(incorrect_html_path):
    text = json_report.render(analyze([incorrect_html_path]))
    assert json.loads(text)["schemaVersion"] == SCHEMA_VERSION


def test_rtl_text_is_not_escaped_in_the_rendered_json():
    """EN-03: ensure_ascii=False, so Arabic stays readable."""
    source = f'<html lang="en" dir="rtl"><h1>{ARABIC}</h1></html>'
    report = analyze_source(source, "page.html")
    text = json_report.render(report)
    assert "\\u" not in text


def test_rtl_snippets_survive_a_json_round_trip():
    """EN-02. The snippet is the field that actually carries RTL text."""
    source = f'<p lang="he" dir="ltr" title="{HEBREW}">{HEBREW}</p>'
    report = analyze_source(source, "page.html")
    text = json_report.render(report)

    assert HEBREW in text
    restored = json.loads(text)
    assert HEBREW in restored["findings"][0]["snippet"]


def test_rendered_json_encodes_to_utf8_without_loss():
    source = f'<html lang="ar" dir="ltr"><h1>{ARABIC}</h1></html>'
    text = json_report.render(analyze_source(source, "page.html"))
    assert json.loads(text.encode("utf-8").decode("utf-8"))


# -------------------------------------------------------------- determinism


def test_two_runs_differ_only_in_the_timestamp(incorrect_html_path):
    """NFR-05."""
    first = json_report.to_dict(analyze([incorrect_html_path]))
    second = json_report.to_dict(analyze([incorrect_html_path]))
    first.pop("generatedAt")
    second.pop("generatedAt")
    assert first == second
