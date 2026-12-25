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


def test_the_registered_rule_set_is_exactly_the_implemented_one():
    """Current scope: four direction-declaration rules, two Unicode-control
    rules and one mixed-content rule built so far.

    Fails if a rule is added or removed without the documentation and this
    list being updated with it.
    """
    assert [rule.rule_id for rule in all_rules()] == [
        "BD-DIR-001",
        "BD-DIR-002",
        "BD-DIR-003",
        "BD-DIR-004",
        "BD-MIX-002",
        "BD-UNI-001",
        "BD-UNI-002",
    ]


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


@pytest.mark.parametrize(
    "rule_id", [rule.rule_id for rule in all_rules()]
)
def test_severity_matches_the_documented_severity(rules_doc, rule_id):
    """Each rule's severity in code must match its specification."""
    anchor = f'<a id="{rule_id.lower()}"></a>'
    section = rules_doc.split(anchor, 1)[1]
    header = section.split("**Description.**", 1)[0]

    rule = next(r for r in all_rules() if r.rule_id == rule_id)
    documented = {
        Severity.ERROR: "**Severity:** Error",
        Severity.WARNING: "**Severity:** Warning",
        Severity.SUGGESTION: "**Severity:** Suggestion",
        Severity.VISUAL_REVIEW: "**Severity:** Visual Review",
    }[rule.default_severity]
    assert documented in header, (
        f"{rule_id} is {rule.default_severity.value} in code; "
        f"the documented severity differs"
    )


@pytest.mark.parametrize(
    "rule_id", [rule.rule_id for rule in all_rules()]
)
def test_every_registered_rule_is_documented_as_implemented(
    rules_doc, rule_id
):
    """The other direction of the status check: no silent implementation."""
    assert rule_id in documented_as_implemented(rules_doc)
