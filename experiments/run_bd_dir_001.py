"""Measure BD-DIR-001's predominance decision against the alternatives.

Run: ``python experiments/run_bd_dir_001.py [--json results/x.json]``

Regenerates every measured number in docs/EXPERIMENT_BD-DIR-001.md. This is
an investigation script: it imports the production modules read-only, adds no
rule, and changes nothing the tool does.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from bidi_checker.console import configure_stdio  # noqa: E402

from experiments.bd_dir_001.approaches import (  # noqa: E402
    APPROACHES,
    decide,
)
from experiments.bd_dir_001.corpus import (  # noqa: E402
    CATEGORIES,
    CORPUS,
    PROBES,
)
from experiments.bd_dir_001.evaluate import (  # noqa: E402
    Evaluation,
    Metrics,
    context_for,
    evaluate_all,
    verify_fidelity,
)


def heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


def rate(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def report_corpus() -> None:
    heading("1. The labelled corpus")
    scored = [page for page in CORPUS if not page.ambiguous]
    positive = [page for page in scored if page.expected]
    negative = [page for page in scored if not page.expected]
    ambiguous = [page for page in CORPUS if page.ambiguous]
    print(f"pages            {len(CORPUS)}")
    print(f"  scored         {len(scored)}")
    print(f"    needs dir    {len(positive)}")
    print(f"    must not     {len(negative)}")
    print(f"  ambiguous      {len(ambiguous)} (reported, not scored)")
    print()
    print(f"{'category':<28}{'pages':>6}{'+':>4}{'-':>4}{'ambig':>7}")
    for category in CATEGORIES:
        pages = [page for page in CORPUS if page.category == category]
        plus = sum(1 for p in pages if p.expected and not p.ambiguous)
        minus = sum(1 for p in pages if not p.expected and not p.ambiguous)
        ambig = sum(1 for p in pages if p.ambiguous)
        print(f"{category:<28}{len(pages):>6}{plus:>4}{minus:>4}{ambig:>7}")


def report_fidelity() -> None:
    heading("2. Fidelity of the baseline to the production rule")
    disagreements = verify_fidelity()
    if not disagreements:
        print(
            f"A1 agrees with the unmodified BD-DIR-001 on all "
            f"{len(CORPUS)} pages."
        )
        return
    print("MISMATCH -- the baseline column is not the production rule:")
    for line in disagreements:
        print(f"  {line}")


def metric_row(label: str, metrics: Metrics) -> str:
    return (
        f"{label:<34}"
        f"{metrics.true_positives:>4}{metrics.false_positives:>4}"
        f"{metrics.true_negatives:>4}{metrics.false_negatives:>4}"
        f"{rate(metrics.precision):>10}{rate(metrics.recall):>9}"
        f"{rate(metrics.f1):>8}"
    )


def report_metrics(evaluations: tuple[Evaluation, ...]) -> None:
    heading("3. Measured results on the scored corpus")
    header = (
        f"{'approach':<34}{'TP':>4}{'FP':>4}{'TN':>4}{'FN':>4}"
        f"{'precision':>10}{'recall':>9}{'F1':>8}"
    )
    print(header)
    for evaluation in evaluations:
        print(metric_row(evaluation.approach.key, evaluation.metrics))


def report_failures(evaluations: tuple[Evaluation, ...]) -> None:
    heading("4. Every mistake, by approach")
    for evaluation in evaluations:
        failures = evaluation.failures()
        print(f"\n{evaluation.approach.key} -- {len(failures)} wrong")
        if not failures:
            print("  (none)")
            continue
        for outcome in failures:
            decision = outcome.decision
            print(
                f"  {outcome.kind}  {outcome.page.page_id:<32}"
                f"share={decision.share:.3f}  "
                f"rtl={decision.weights.rtl:g} ltr={decision.weights.ltr:g}"
                f"  [{evaluation.approach.unit}]"
            )


def report_per_category(evaluations: tuple[Evaluation, ...]) -> None:
    heading("5. Correct decisions per category")
    keys = [evaluation.approach.key for evaluation in evaluations]
    print(f"{'category':<28}" + "".join(f"{key[:10]:>12}" for key in keys))
    for category in CATEGORIES:
        cells = []
        for evaluation in evaluations:
            items = [
                item
                for item in evaluation.outcomes
                if item.page.category == category
            ]
            if not items:
                cells.append(f"{'-':>12}")
                continue
            correct = sum(1 for item in items if item.correct)
            cells.append(f"{f'{correct}/{len(items)}':>12}")
        print(f"{category:<28}" + "".join(cells))


def report_page_table(evaluations: tuple[Evaluation, ...]) -> None:
    heading("6. Per-page decisions (y = reported)")
    keys = [evaluation.approach.key for evaluation in evaluations]
    print(
        f"{'page':<34}{'label':>7}"
        + "".join(f"{key.split('-')[0]:>6}" for key in keys)
    )
    for index, page in enumerate(CORPUS):
        label = "needs" if page.expected else "must-not"
        if page.ambiguous:
            label = "ambig"
        cells = []
        for evaluation in evaluations:
            source = evaluation.outcomes + evaluation.ambiguous
            reported = [
                item.decision.reported
                for item in source
                if item.page.page_id == page.page_id
            ][0]
            cells.append(f"{'y' if reported else '.':>6}")
        del index
        print(f"{page.page_id:<34}{label:>7}" + "".join(cells))


def report_ambiguous(evaluations: tuple[Evaluation, ...]) -> None:
    heading("7. Ambiguous pages (excluded from the metrics)")
    for evaluation in evaluations:
        verdicts = ", ".join(
            f"{item.page.page_id}={'y' if item.decision.reported else '.'}"
            for item in evaluation.ambiguous
        )
        print(f"{evaluation.approach.key:<34}{verdicts}")


def report_probes() -> None:
    heading("8. Post-hoc probes (not scored -- see corpus.PROBES)")
    print(
        "Written after the first run to test one worry each, so they are"
        " excluded\nfrom every metric above. 'wrong' marks a verdict that"
        " contradicts the label."
    )
    print()
    print(
        f"{'probe':<34}{'label':>7}"
        + "".join(
            f"{approach.key.split('-')[0]:>6}" for approach in APPROACHES
        )
    )
    for page in PROBES:
        context = context_for(page)
        cells = []
        for approach in APPROACHES:
            reported = decide(approach, context).reported
            mark = "y" if reported else "."
            if reported != page.expected:
                mark = "Y!" if reported else "!"
            cells.append(f"{mark:>6}")
        label = "needs" if page.expected else "must-not"
        print(f"{page.page_id:<34}{label:>7}" + "".join(cells))
    print("\n! marks a wrong verdict; Y! a wrong report (false positive).")


def as_json(evaluations: tuple[Evaluation, ...]) -> dict[str, object]:
    return {
        "corpus": {
            "pages": len(CORPUS),
            "scored": sum(1 for p in CORPUS if not p.ambiguous),
            "ambiguous": sum(1 for p in CORPUS if p.ambiguous),
        },
        "probes": [
            {
                "page": page.page_id,
                "expected": page.expected,
                "reported": {
                    approach.key: decide(
                        approach, context_for(page)
                    ).reported
                    for approach in APPROACHES
                },
            }
            for page in PROBES
        ],
        "fidelityMismatches": verify_fidelity(),
        "approaches": [
            {
                "key": evaluation.approach.key,
                "name": evaluation.approach.name,
                "unit": evaluation.approach.unit,
                "threshold": evaluation.approach.threshold,
                "truePositives": evaluation.metrics.true_positives,
                "falsePositives": evaluation.metrics.false_positives,
                "trueNegatives": evaluation.metrics.true_negatives,
                "falseNegatives": evaluation.metrics.false_negatives,
                "precision": evaluation.metrics.precision,
                "recall": evaluation.metrics.recall,
                "f1": evaluation.metrics.f1,
                "mistakes": [
                    {
                        "page": item.page.page_id,
                        "kind": item.kind,
                        "share": round(item.decision.share, 4),
                    }
                    for item in evaluation.failures()
                ],
            }
            for evaluation in evaluations
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help="also write the measurements to this file",
    )
    args = parser.parse_args(argv)

    configure_stdio()
    print("BD-DIR-001 predominance measures -- experimental evaluation")
    print(f"{len(APPROACHES)} approaches, {len(CORPUS)} labelled pages")

    evaluations = evaluate_all()
    report_corpus()
    report_fidelity()
    report_metrics(evaluations)
    report_failures(evaluations)
    report_per_category(evaluations)
    report_page_table(evaluations)
    report_ambiguous(evaluations)
    report_probes()

    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(as_json(evaluations), indent=2),
            encoding="utf-8",
        )
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
