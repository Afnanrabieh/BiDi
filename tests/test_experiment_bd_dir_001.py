"""Pin the BD-DIR-001 predominance experiment.

The experiment in ``experiments/bd_dir_001`` compares the production
measure with four alternatives on a labelled corpus, and
docs/EXPERIMENT_BD-DIR-001.md quotes its numbers. These tests make the
quoted numbers a property rather than a claim, and they guard the two
things that would invalidate the comparison:

* **Fidelity.** The baseline approach must agree with the unmodified
  BD-DIR-001 on every page. If it drifts, the baseline column measures the
  experiment's own code and every comparison against it is meaningless.
* **An untouched production rule.** The investigation was explicitly not
  allowed to change detection behaviour. The thresholds and the documented
  false negative are asserted here as well as in
  tests/test_rule_bd_dir_001.py, because this is the change that would have
  been tempted to move them.

These tests do not assert that any approach is *good*. They assert that the
measurements are reproducible, so a later decision can rest on them.
"""

from __future__ import annotations

import sys

import pytest

from conftest import REPO_ROOT

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bidi_checker.rules.direction import (  # noqa: E402
    MIN_RTL_SHARE,
    MIN_STRONG_RTL,
)
from experiments.bd_dir_001 import corpus as corpus_module  # noqa: E402
from experiments.bd_dir_001.approaches import (  # noqa: E402
    APPROACHES,
    by_key,
    decide,
)
from experiments.bd_dir_001.evaluate import (  # noqa: E402
    context_for,
    evaluate,
    evaluate_all,
    production_reports,
    verify_fidelity,
)

CORPUS = corpus_module.CORPUS


# ===================================================== production unchanged


def test_the_production_thresholds_are_untouched():
    """The investigation was not allowed to change these."""
    assert MIN_STRONG_RTL == 3
    assert MIN_RTL_SHARE == 0.5


def test_the_documented_false_negative_still_reproduces():
    """The page the investigation started from, measured through the tool.

    0.412 is the share docs/DETECTION_RULES.md records as 0.41.
    """
    page = next(
        item for item in CORPUS if item.page_id == "ar-brands-documented"
    )
    assert production_reports(page) is False

    decision = decide(by_key("A1-chars-0.50"), context_for(page))
    assert decision.strong_rtl_chars == 21
    assert decision.strong_ltr_chars == 30
    assert round(decision.share, 3) == 0.412


# ============================================================ corpus health


def test_page_ids_are_unique():
    ids = [page.page_id for page in CORPUS]
    assert len(ids) == len(set(ids))


def test_every_page_declares_a_known_category_and_a_rationale():
    for page in CORPUS:
        assert page.category in corpus_module.CATEGORIES, page.page_id
        assert page.rationale.strip(), page.page_id


def test_every_declared_category_has_pages():
    used = {page.category for page in CORPUS}
    assert used == set(corpus_module.CATEGORIES)


def test_the_corpus_holds_both_labels_in_quantity():
    """A corpus of one label measures nothing."""
    scored = corpus_module.scored_pages()
    positives = sum(1 for page in scored if page.expected)
    negatives = len(scored) - positives
    assert positives >= 10
    assert negatives >= 10


def test_ambiguous_pages_are_excluded_from_the_scored_set():
    scored = corpus_module.scored_pages()
    assert all(not page.ambiguous for page in scored)
    assert corpus_module.ambiguous_pages()


# ================================================================= fidelity


def test_the_baseline_approach_matches_the_production_rule():
    """The result the whole comparison depends on."""
    assert verify_fidelity() == []


@pytest.mark.parametrize("page", CORPUS, ids=lambda p: p.page_id)
def test_baseline_and_production_agree_page_by_page(page):
    """The same check, reported per page so a failure names the page."""
    mine = decide(APPROACHES[0], context_for(page)).reported
    assert mine is production_reports(page)


# ============================================== the measurements themselves

# Confusion matrices measured by ``python experiments/run_bd_dir_001.py``
# and quoted in docs/EXPERIMENT_BD-DIR-001.md, as (TP, FP, TN, FN).
MEASURED = {
    "A1-chars-0.50": (9, 1, 16, 4),
    "A2-chars-0.30": (12, 1, 16, 1),
    "A3-words-0.50": (10, 1, 16, 3),
    "A4-runs-0.50": (11, 0, 17, 2),
    "A5-blocks-0.50": (9, 0, 17, 4),
    "A5b-blocks-first-0.50": (11, 0, 17, 2),
}


def test_every_approach_has_a_recorded_result():
    assert {approach.key for approach in APPROACHES} == set(MEASURED)


@pytest.mark.parametrize("key", sorted(MEASURED))
def test_the_recorded_confusion_matrix_reproduces(key):
    """Fails if the corpus, an approach, or the rule changes.

    That is the point: docs/EXPERIMENT_BD-DIR-001.md quotes these numbers,
    so they must not move without the document moving with them.
    """
    metrics = evaluate(by_key(key)).metrics
    measured = (
        metrics.true_positives,
        metrics.false_positives,
        metrics.true_negatives,
        metrics.false_negatives,
    )
    assert measured == MEASURED[key], (
        f"{key} now measures {measured}; update the experiment report"
    )


# Verdicts on the post-hoc probes, which are deliberately not scored. Keyed
# by probe, then approach; True means "reports BD-DIR-001".
MEASURED_PROBES = {
    "probe-en-short-name-list-plain": {
        "A1-chars-0.50": True,
        "A2-chars-0.30": True,
        "A3-words-0.50": True,
        "A4-runs-0.50": False,
        "A5-blocks-0.50": True,
        "A5b-blocks-first-0.50": False,
    },
    "probe-en-short-name-list-spans": {
        "A1-chars-0.50": False,
        "A2-chars-0.30": True,
        "A3-words-0.50": False,
        "A4-runs-0.50": False,
        "A5-blocks-0.50": False,
        "A5b-blocks-first-0.50": False,
    },
    "probe-ar-inline-emphasis": {
        "A1-chars-0.50": True,
        "A2-chars-0.30": True,
        "A3-words-0.50": True,
        "A4-runs-0.50": True,
        "A5-blocks-0.50": True,
        "A5b-blocks-first-0.50": True,
    },
}


def test_every_probe_has_a_recorded_result():
    probes = {page.page_id for page in corpus_module.PROBES}
    assert probes == set(MEASURED_PROBES)


def test_probes_are_not_part_of_the_scored_corpus():
    """A case chosen because it discriminates cannot also score."""
    scored = {page.page_id for page in CORPUS}
    assert not scored & set(MEASURED_PROBES)


@pytest.mark.parametrize("probe_id", sorted(MEASURED_PROBES))
def test_the_recorded_probe_verdicts_reproduce(probe_id):
    page = next(
        item for item in corpus_module.PROBES if item.page_id == probe_id
    )
    context = context_for(page)
    measured = {
        approach.key: decide(approach, context).reported
        for approach in APPROACHES
    }
    assert measured == MEASURED_PROBES[probe_id]


def test_the_production_rule_reports_the_short_english_name_list():
    """A false positive the current measure really does produce.

    Not a regression and not a change: the page is a probe written during
    this investigation, and it is recorded here so the claim in
    docs/EXPERIMENT_BD-DIR-001.md rests on a test rather than on prose.
    """
    page = next(
        item
        for item in corpus_module.PROBES
        if item.page_id == "probe-en-short-name-list-plain"
    )
    assert production_reports(page) is True
    assert page.expected is False


def test_no_approach_misclassifies_a_guard_page():
    """The gates are shared, so no candidate measure may disturb them."""
    for evaluation in evaluate_all():
        guards = [
            outcome
            for outcome in evaluation.outcomes
            if outcome.page.category == "guard"
        ]
        assert guards
        wrong = [item.page.page_id for item in guards if not item.correct]
        assert not wrong, f"{evaluation.approach.key} fired on {wrong}"


def test_the_experiment_registers_no_rules():
    """The experiment must not reach the engine it is measuring.

    The list is the production rule set; importing the experiment must leave
    it untouched. It grows as rules ship, and no entry here may ever come
    from the experiment.
    """
    from bidi_checker.rules import all_rules

    assert [rule.rule_id for rule in all_rules()] == [
        "BD-DIR-001",
        "BD-DIR-002",
        "BD-DIR-003",
        "BD-DIR-004",
        "BD-MIX-002",
        "BD-UNI-001",
        "BD-UNI-002",
    ]
