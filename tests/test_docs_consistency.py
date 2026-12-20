"""Keep the code and docs/DETECTION_RULES.md in step.

Test plan section 9: no undocumented rule, and no rule documented as
implemented that is not actually registered. Without this, the documentation
drifts quietly and stops being trustworthy.
"""

from __future__ import annotations

import io
import re

import pytest

from bidi_checker.model.severity import Severity
from bidi_checker.rules import all_rules
from conftest import REPO_ROOT

RULES_DOC = REPO_ROOT / "docs" / "DETECTION_RULES.md"


@pytest.fixture(scope="module")
def rules_doc() -> str:
    return io.open(RULES_DOC, encoding="utf-8").read()


def documented_rule_ids(text: str) -> set[str]:
    """Rule ids that have their own section anchor in the document."""
    return {
        anchor.upper()
        for anchor in re.findall(r'<a id="(bd-[a-z]+-\d+)"></a>', text)
    }


def documented_as_implemented(text: str) -> set[str]:
    """Rule ids whose section carries a '**Status: implemented**' line."""
    implemented = set()
    sections = re.split(r'<a id="(bd-[a-z]+-\d+)"></a>', text)
    # re.split with one group yields [pre, id, body, id, body, ...]
    for rule_id, body in zip(sections[1::2], sections[2::2]):
        if "**Status: implemented**" in body:
            implemented.add(rule_id.upper())
    return implemented


# ------------------------------------------------------------ both directions


def test_every_registered_rule_is_documented(rules_doc):
    registered = {rule.rule_id for rule in all_rules()}
    undocumented = registered - documented_rule_ids(rules_doc)
    assert not undocumented, (
        f"rules exist in code but not in DETECTION_RULES.md: {undocumented}"
    )


def test_every_rule_documented_as_implemented_is_registered(rules_doc):
    registered = {rule.rule_id for rule in all_rules()}
    claimed = documented_as_implemented(rules_doc)
    missing = claimed - registered
    assert not missing, (
        f"documented as implemented but not registered: {missing}"
    )


def test_the_vertical_slice_implements_exactly_one_rule():
    """Phase 1 scope: BD-DIR-002 only. Fails if a rule is added silently."""
    assert [rule.rule_id for rule in all_rules()] == ["BD-DIR-002"]


# --------------------------------------------------------- rule declarations


def test_every_rule_declares_the_required_attributes():
    for rule in all_rules():
        assert rule.rule_id
        assert rule.category is not None
        assert isinstance(rule.default_severity, Severity)
        assert 0.0 <= rule.default_confidence <= 1.0
        assert rule.false_positive_risk is not None


def test_every_rule_links_to_its_documentation_anchor(rules_doc):
    for rule in all_rules():
        anchor = rule.docs_anchor
        assert anchor.startswith("DETECTION_RULES.md#")
        fragment = anchor.split("#", 1)[1]
        assert f'<a id="{fragment}"></a>' in rules_doc


def test_rule_ids_follow_the_documented_naming_scheme():
    for rule in all_rules():
        assert re.fullmatch(r"BD-[A-Z]+-\d{3}", rule.rule_id), rule.rule_id


def test_severity_matches_the_documented_severity(rules_doc):
    """BD-DIR-002 is documented as Error; the code must agree."""
    section = rules_doc.split('<a id="bd-dir-002"></a>', 1)[1]
    header = section.split("**Description.**", 1)[0]
    assert "**Severity:** Error" in header

    rule = next(r for r in all_rules() if r.rule_id == "BD-DIR-002")
    assert rule.default_severity is Severity.ERROR
