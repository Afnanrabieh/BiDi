"""Score the candidate approaches against the labelled corpus.

Definitions used throughout, fixed once so the numbers mean one thing:

* **Positive** -- the approach reports BD-DIR-001 on the page.
* **True positive** -- reported, and the page is labelled as needing a
  base direction on its root.
* **False positive** -- reported, and the page is labelled as not needing
  one. This is the expensive error: NFR-01 asks that a rule reporting Error
  be trustworthy when it speaks.
* **False negative** -- not reported, and the page needs it. The error the
  investigation started from.

Precision, recall and F1 are reported as ``None`` where their denominator is
zero -- an approach that reports nothing has no precision, and saying 0.0
would be a different and false claim.

``verify_fidelity`` is what makes the comparison admissible: it asserts that
approach A1, re-implemented here, agrees with the production rule on every
page of the corpus. If it does not, the baseline column is measuring the
experiment's own code rather than the tool's, and nothing else here can be
trusted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from bidi_checker.analyzer import analyze_source
from bidi_checker.context.analysis import AnalysisContext

from .approaches import APPROACHES, Approach, Decision, decide
from .corpus import CORPUS, Page, scored_pages

__all__ = [
    "Evaluation",
    "Metrics",
    "Outcome",
    "evaluate",
    "evaluate_all",
    "production_reports",
    "verify_fidelity",
]

RULE_ID = "BD-DIR-001"


@dataclass(frozen=True)
class Outcome:
    """One approach's verdict on one page, next to the page's label."""

    page: Page
    decision: Decision

    @property
    def correct(self) -> bool:
        return self.decision.reported == self.page.expected

    @property
    def kind(self) -> str:
        if self.decision.reported:
            return "TP" if self.page.expected else "FP"
        return "FN" if self.page.expected else "TN"


@dataclass(frozen=True)
class Metrics:
    """A confusion matrix and the three rates derived from it."""

    true_positives: int = 0
    false_positives: int = 0
    true_negatives: int = 0
    false_negatives: int = 0

    @property
    def total(self) -> int:
        return (
            self.true_positives
            + self.false_positives
            + self.true_negatives
            + self.false_negatives
        )

    @property
    def precision(self) -> float | None:
        predicted = self.true_positives + self.false_positives
        if not predicted:
            return None
        return self.true_positives / predicted

    @property
    def recall(self) -> float | None:
        actual = self.true_positives + self.false_negatives
        if not actual:
            return None
        return self.true_positives / actual

    @property
    def f1(self) -> float | None:
        precision, recall = self.precision, self.recall
        if precision is None or recall is None:
            return None
        if precision + recall == 0:
            return 0.0
        return 2 * precision * recall / (precision + recall)

    @property
    def accuracy(self) -> float | None:
        if not self.total:
            return None
        correct = self.true_positives + self.true_negatives
        return correct / self.total


def metrics_for(outcomes: Sequence[Outcome]) -> Metrics:
    """Build the confusion matrix for a set of outcomes."""
    counts = {"TP": 0, "FP": 0, "TN": 0, "FN": 0}
    for outcome in outcomes:
        counts[outcome.kind] += 1
    return Metrics(
        true_positives=counts["TP"],
        false_positives=counts["FP"],
        true_negatives=counts["TN"],
        false_negatives=counts["FN"],
    )


@dataclass(frozen=True)
class Evaluation:
    """Everything measured about one approach."""

    approach: Approach
    outcomes: tuple[Outcome, ...]
    ambiguous: tuple[Outcome, ...]

    @property
    def metrics(self) -> Metrics:
        return metrics_for(self.outcomes)

    def metrics_by_category(self) -> dict[str, Metrics]:
        grouped: dict[str, list[Outcome]] = {}
        for outcome in self.outcomes:
            grouped.setdefault(outcome.page.category, []).append(outcome)
        return {
            category: metrics_for(items)
            for category, items in grouped.items()
        }

    def failures(self) -> tuple[Outcome, ...]:
        return tuple(item for item in self.outcomes if not item.correct)


def context_for(page: Page) -> AnalysisContext:
    """Parse one corpus page the way the production engine would."""
    return AnalysisContext.from_source(f"{page.page_id}.html", page.html)


def evaluate(
    approach: Approach,
    pages: Sequence[Page] | None = None,
) -> Evaluation:
    """Run one approach over the corpus."""
    all_pages = tuple(pages) if pages is not None else CORPUS
    scored: list[Outcome] = []
    ambiguous: list[Outcome] = []
    for page in all_pages:
        outcome = Outcome(page, decide(approach, context_for(page)))
        (ambiguous if page.ambiguous else scored).append(outcome)
    return Evaluation(
        approach=approach,
        outcomes=tuple(scored),
        ambiguous=tuple(ambiguous),
    )


def evaluate_all(
    pages: Sequence[Page] | None = None,
) -> tuple[Evaluation, ...]:
    """Run every approach over the corpus."""
    return tuple(evaluate(approach, pages) for approach in APPROACHES)


# ------------------------------------------------------- fidelity to the tool


def production_reports(page: Page) -> bool:
    """Does the real, unmodified rule report this page?"""
    report = analyze_source(page.html, f"{page.page_id}.html")
    return any(
        finding.rule_id == RULE_ID for finding in report.findings
    )


def verify_fidelity(pages: Sequence[Page] | None = None) -> list[str]:
    """Pages where the A1 re-implementation and the real rule disagree.

    An empty list is the result the experiment needs.
    """
    baseline = APPROACHES[0]
    disagreements: list[str] = []
    for page in (tuple(pages) if pages is not None else CORPUS):
        mine = decide(baseline, context_for(page)).reported
        theirs = production_reports(page)
        if mine != theirs:
            disagreements.append(
                f"{page.page_id}: harness={mine}, production={theirs}"
            )
    return disagreements


def scored_corpus_size() -> int:
    """How many pages carry a firm enough label to be scored."""
    return len(scored_pages())
