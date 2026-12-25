# Experiment — BD-DIR-001's RTL-Predominance Measure

| Field | Value |
|---|---|
| Document | Alpha-quality investigation of one known false negative |
| Date | 2026-12-25 |
| Status | Complete — recommendation made, **no production change applied** |
| Audience | Project supervisor / examiner, and whoever implements the Alpha milestone |
| Reproduce with | `python experiments/run_bd_dir_001.py` and `python -m pytest tests/test_experiment_bd_dir_001.py` |

**Question.** BD-DIR-001 decides whether a document is predominantly right-to-left by counting
*characters*. An Arabic page carrying a handful of Latin brand names falls below the threshold and is
missed. Is the character count the wrong measure, is the threshold the wrong number, or is the
missed page an acceptable cost?

**Answer, in one line.** The threshold is not the problem; the **unit** is. Measuring the share by
*text run* instead of by character raises recall from 0.692 to 0.846 **and** removes the one false
positive the current measure produces on this corpus, while lowering the threshold to 0.30 buys
nearly the same recall by moving the decision boundary into the middle of the pages the rule must
never fire on.

**Nothing in `src/` was changed.** This document is evidence for a decision, not a record of one.

---

## 1. The limitation, stated precisely

`rules/direction.py` requires two things of the undirected text of a page: at least
`MIN_STRONG_RTL = 3` strong right-to-left characters, and a strong-RTL share above
`MIN_RTL_SHARE = 0.5`. The share is computed over **characters**:

```
share = strong RTL characters / (strong RTL characters + strong LTR characters)
```

Arabic and Hebrew words are shorter in characters than their English glosses, and Latin brand names
are long. So a page whose *content* is Arabic can have a minority of Arabic *characters*. Measured,
through the unmodified tool:

| Page | Strong RTL | Strong LTR | Share | Reported |
|---|---|---|---|---|
| Three Arabic phrases + `Google Maps, WhatsApp, iPhone 15 Pro Max` | 21 | 30 | **0.412** | no |
| Arabic headings + four Latin product names in a list | 26 | 66 | **0.283** | no |
| Hebrew page + the same line of brand names | 18 | 30 | **0.375** | no |

This is the false negative `docs/DETECTION_RULES.md` already records as the rule's main one, and
`tests/test_rule_bd_dir_001.py::test_an_arabic_page_full_of_latin_brand_names_is_missed` pins it.

**A second finding, not previously recorded.** The same unit produces a *false positive* on short
English pages that carry Arabic names, because there the Arabic is the longer text. A three-item
English attendee list with one Arabic name per item measures 30 RTL characters against 28 LTR — a
share of 0.52 — and the production rule reports it (`probe-en-short-name-list-plain`, pinned by
`test_the_production_rule_reports_the_short_english_name_list`). The character measure therefore
fails in **both** directions, and for the same reason: it weighs text by length, and length is not
what makes a page's direction.

---

## 2. The five approaches

All five were implemented behind one interface in `experiments/bd_dir_001/approaches.py`. Every one
reuses the production rule's gating **exactly** — the same root checks, the same CSS check, the same
exclusion of text that declares its own direction, the same absolute floor of three strong RTL
characters. Only the unit of measurement and the threshold differ, so a difference in outcome is
attributable to the measure and to nothing else.

A sixth row, 5b, is a variant of approach 5 that was added because it is what `dir="auto"` already
does in every browser, and because it behaves very differently from 5.

| # | Approach | Unit | Threshold |
|---|---|---|---|
| 1 | Character share (production) | strong characters | 0.50 |
| 2 | Character share, lowered | strong characters | 0.30 |
| 3 | Word share | words | 0.50 |
| 4 | Text-run share | maximal same-direction runs | 0.50 |
| 5 | Block share, block majority | block elements | 0.50 |
| 5b | Block share, first strong per block | block elements | 0.50 |

### Approach 1 — character share (current)

**How it works.** One vote per visible strong character, excluding the invisible directional marks
and controls.

**Advantages.** Simple, script-agnostic, no tables to maintain, no dependence on markup structure.
It is already implemented, tested and documented.

**False positives.** Short English pages whose Arabic quotations or Arabic personal names exceed the
English text in characters — measured twice on this corpus
(`en-quoting-arabic-short`, `probe-en-short-name-list-plain`).

**False negatives.** Every page in the *arabic-with-brands* and *hebrew-with-brands* categories
except the one where Latin text is a small minority by character count too. 4 of 13 positives missed.

**Complexity.** None; it exists.

**MVP suitability.** Adequate, and honest about its failures. It is the baseline, not the goal.

### Approach 2 — lower `MIN_RTL_SHARE` to 0.30

**How it works.** Identical to approach 1 with a different constant.

**Advantages.** A one-line change. Highest recall of any approach measured here (0.923), and the
highest F1 (0.923). Catches three of the four brand-name false negatives.

**False positives.** This is the objection. Lowering the boundary does not make the measure better
at distinguishing the classes — it moves the boundary into them. On this corpus, three pages sit
within 0.05 of a 0.30 threshold, and **two of them are English pages that must not be reported**
(`en-arabic-names-list` at 0.257, `en-arabic-names-credits` at 0.275 — both below 0.30, but by less
than the width of one extra Arabic name). The probe page `probe-en-short-name-list-spans` is an
English page that approach 2 reports and approach 1 does not. The measured false-positive count on
the scored corpus is 1, the same as approach 1, but the *margin* protecting that number has largely
been spent.

**False negatives.** 1 of 13 (`ar-brands-heavy`, at 0.283 — just under the new threshold, which is
the same fragility from the other side).

**Complexity.** Trivial.

**MVP suitability.** Rejected, not because the numbers are bad but because of what produces them.
NFR-01 asks that a rule reporting Error be trustworthy when it speaks; a threshold tuned to sit a
few characters away from the negative class is not that.

### Approach 3 — word share

**How it works.** Split the undirected text on whitespace; each word votes for the direction of the
majority of its own strong characters. Words with no strong characters (`15`, `+972`) and words with
an exact tie vote for neither.

**Advantages.** Normalises away the length difference *within* a word, so one Arabic word counts the
same as `WhatsApp`. Still structure-independent, and still needs no tables.

**False positives.** The same short-page problem as approach 1, slightly worse:
`en-quoting-arabic-short` measures 0.750 by words against 0.682 by characters, because a short
Arabic quotation is several words.

**False negatives.** 3 of 13. It does not fix the documented page: `Google Maps, WhatsApp, iPhone 15
Pro Max` is six voting words against the six Arabic words beside it, giving exactly 0.500 — which
fails a strict "greater than" test. The brand-name problem is partly a *word-count* problem, not
only a character-count problem, so normalising at the word level does not reach it.

**Complexity.** Low. One addition: tokenisation, which is where a word measure becomes
script-dependent (Arabic uses spaces, so this works; a script without spaces would need more).

**MVP suitability.** No advantage over approach 4 at similar cost.

### Approach 4 — text-run share

**How it works.** One vote per *maximal stretch of same-direction strong text*. Neutral and weak
characters — spaces, punctuation, digits — do not end a run, so `Google Maps, WhatsApp, iPhone 15
Pro Max` is **one** left-to-right run. A text-node boundary does end a run.

**Advantages.** It measures *how many times the page switches language*, which is much closer to what
"predominantly right-to-left" means than how much text each language occupies. It is the only
measure that fixes the documented false negative (0.667 on `ar-brands-documented`) **without**
introducing a false positive anywhere on the corpus, and it is the only one of the three
length-independent measures that is independent of the block-element table as well. It also removes
both of the character measure's false positives.

**False positives.** Its exposure is inline markup: a run ends at a text-node boundary, so an English
page that wraps each Arabic name in a `<span>` reports more right-to-left runs than the same page
without the markup. Probed directly (`probe-en-short-name-list-spans`): the run share **falls** from
0.43 to 0.30 there, because wrapping also splits the surrounding English, so the worry did not
materialise on this page — but it is the right thing to watch on a larger corpus.

**False negatives.** 2 of 13: `ar-brands-heavy` (0.429) and `he-brands-heavy` (0.400). Both are
pages whose Latin names are in *separate list items*, so each name is its own run; counting switches
cannot help when the page really does switch that often.

**Complexity.** Low — one pass over the characters of each text node, about 20 lines. No tables, no
new dependencies.

**MVP suitability.** Strong. It is a change of measure rather than of tolerance, it needs no new
data, and it is explainable in a finding's evidence ("3 right-to-left runs against 1 left-to-right").

### Approach 5 — block share (block majority)

**How it works.** Group the undirected text by its innermost block-level ancestor; each block votes
for the direction of the majority of *its own* characters; one vote per block, whatever its length.

**Advantages.** Matches the intuition behind "the page is Arabic": a page of mostly-Arabic paragraphs
is Arabic however long one English paragraph is. Perfect precision on the scored corpus.

**False positives.** Short blocks are the weakness, and they are everywhere in real interfaces. In a
credits block, `Design: محمد العلي` is a block whose majority is Arabic, so the *page* reads as 3
right-to-left blocks against 3 left-to-right ones — a share of exactly 0.500, saved from being a
false positive only by the strict inequality (`en-arabic-names-credits`). The attendee-list probe is
not saved: each `<li>` is majority-Arabic, so the page scores 0.750 and is reported, which is wrong
(`probe-en-short-name-list-plain`). Approach 5 is the only non-production approach that reports a
probe page it should not.

**False negatives.** 4 of 13 — the worst recall measured, tied with the production baseline. A long
mostly-Latin paragraph still counts as one left-to-right block, and that is enough to tie a short
page.

**Complexity.** Moderate: it needs a maintained list of block-level element names (44 of them in the
experiment), and that list is a source of quiet wrongness as HTML evolves.

**MVP suitability.** Weakest of the alternatives: the highest implementation cost, a maintained
table, and a demonstrated false positive.

### Approach 5b — block share, first strong character per block (variant)

**How it works.** As approach 5, but a block's direction is decided by its *first* strong character,
which is exactly what `dir="auto"` does to one element.

**Advantages.** Identical measured outcome to approach 4 (11/0/17/2) and correct on all three probes.
It also matches a behaviour browsers already implement, which is a real argument when explaining a
finding to an author.

**False positives.** None measured. Its exposure is a block that *opens* in the other language —
`Welcome — مرحبا بكم` votes left-to-right whatever follows.

**False negatives.** The same 2 of 13 as approach 4.

**Complexity.** Moderate, for the same reason as approach 5: the block-element table.

**MVP suitability.** Good, but it buys nothing over approach 4 on this evidence while costing the
table. If a larger corpus separates them, it is the first alternative to revisit.

---

## 3. The experimental test matrix

`experiments/bd_dir_001/corpus.py` holds **32 labelled pages**. Each page carries the label *should
BD-DIR-001 report it?*, the reasoning for that label, and a category. The labels were written and
committed **before** any approach was run, and three labelling rules were applied consistently:

1. A page whose content is mainly right-to-left needs `dir="rtl"` however many Latin brand names it
   contains. Latin fragments inside Arabic prose are Arabic content.
2. A page whose content is mainly left-to-right does **not** need `dir="rtl"` however many Arabic
   quotations or Arabic names it contains. Those need *isolation* — BD-MIX-001 and BD-MIX-004 — not
   a right-to-left root.
3. Where neither direction is the page's own, the page is marked **ambiguous**, excluded from every
   metric, and reported separately. Scoring a tool against a label competent reviewers would dispute
   measures the label, not the tool.

| Category | Pages | Needs `dir` | Must not | Ambiguous |
|---|---|---|---|---|
| arabic-only | 3 | 3 | 0 | 0 |
| hebrew-only | 2 | 2 | 0 | 0 |
| english-only | 3 | 0 | 3 | 0 |
| arabic-with-brands | 4 | 4 | 0 | 0 |
| hebrew-with-brands | 2 | 2 | 0 | 0 |
| english-quoting-arabic | 3 | 0 | 3 | 0 |
| english-with-arabic-names | 3 | 0 | 3 | 0 |
| balanced | 2 | — | — | 2 |
| mixed-multilingual | 3 | 2 | 1 | 0 |
| guard | 7 | 0 | 7 | 0 |
| **Total** | **32** | **13** | **17** | **2** |

The seven **guard** pages are not about predominance. They pin the conditions BD-DIR-001 already
gets right — invisible marks only, Arabic inside `<script>`, Arabic inside a `dir` wrapper, a CSS
`direction` on the root, a fragment with no root, a root that already has `dir`, and text below the
absolute floor — so that a candidate measure cannot buy recall by disturbing them. No approach did:
all six score 7/7.

Three further pages are **post-hoc probes** (`corpus.PROBES`). They were written *after* the first
run to test one specific worry each, so including them in the metrics would flatter whichever
approach survives a case chosen to be difficult. They are reported separately in §4.5.

---

## 4. Measured results

Produced by `python experiments/run_bd_dir_001.py`. Every number below is reproduced by
`tests/test_experiment_bd_dir_001.py`, which fails if the corpus, an approach, or the rule changes.

### 4.1 Fidelity of the baseline

> `A1 agrees with the unmodified BD-DIR-001 on all 32 pages.`

This is the precondition for everything else: approach 1 as re-implemented in the experiment makes
the same decision as the real rule, page for page, so the baseline column measures the tool and not
the harness. It is asserted twice — once in aggregate and once per page — in
`test_baseline_and_production_agree_page_by_page`.

### 4.2 Headline metrics — 30 scored pages (13 positive, 17 negative)

| Approach | TP | FP | TN | FN | Precision | Recall | F1 | Accuracy |
|---|---|---|---|---|---|---|---|---|
| A1 character share (production) | 9 | 1 | 16 | 4 | 0.900 | 0.692 | 0.783 | 0.833 |
| A2 character share, 0.30 | 12 | 1 | 16 | 1 | 0.923 | **0.923** | **0.923** | 0.933 |
| A3 word share | 10 | 1 | 16 | 3 | 0.909 | 0.769 | 0.833 | 0.867 |
| A4 text-run share | 11 | **0** | 17 | 2 | **1.000** | 0.846 | 0.917 | 0.933 |
| A5 block share (majority) | 9 | **0** | 17 | 4 | **1.000** | 0.692 | 0.818 | 0.867 |
| A5b block share (first strong) | 11 | **0** | 17 | 2 | **1.000** | 0.846 | 0.917 | 0.933 |

### 4.3 The same metrics on pages that actually reach the measure

Ten of the thirty pages never reach any measure: three English pages and six guard pages stop at the
shared gates, and one stops at the absolute floor. Those ten are identical for every approach and
inflate all six rows equally. Restricted to the **20 pages where the measure decides**:

| Approach | TP | FP | TN | FN | Precision | Recall | F1 | Accuracy |
|---|---|---|---|---|---|---|---|---|
| A1 character share (production) | 9 | 1 | 6 | 4 | 0.900 | 0.692 | 0.783 | 0.750 |
| A2 character share, 0.30 | 12 | 1 | 6 | 1 | 0.923 | 0.923 | 0.923 | 0.900 |
| A3 word share | 10 | 1 | 6 | 3 | 0.909 | 0.769 | 0.833 | 0.800 |
| A4 text-run share | 11 | 0 | 7 | 2 | 1.000 | 0.846 | 0.917 | 0.900 |
| A5 block share (majority) | 9 | 0 | 7 | 4 | 1.000 | 0.692 | 0.818 | 0.800 |
| A5b block share (first strong) | 11 | 0 | 7 | 2 | 1.000 | 0.846 | 0.917 | 0.900 |

Precision, recall and F1 are unchanged by the restriction — the gated pages are all true negatives —
but accuracy drops by 7 to 15 points, which is the honest figure for the decision under test.

### 4.4 Every mistake, named

| Approach | Mistakes | Pages |
|---|---|---|
| A1 | 5 | FN `ar-brands-documented` 0.412 · FN `ar-brands-heavy` 0.283 · FN `he-brands-documented` 0.375 · FN `he-brands-heavy` 0.461 · **FP** `en-quoting-arabic-short` 0.682 |
| A2 | 2 | FN `ar-brands-heavy` 0.283 · **FP** `en-quoting-arabic-short` 0.682 |
| A3 | 4 | FN `ar-brands-documented` 0.500 · FN `ar-brands-heavy` 0.375 · FN `he-brands-documented` 0.500 · **FP** `en-quoting-arabic-short` 0.750 |
| A4 | 2 | FN `ar-brands-heavy` 0.429 · FN `he-brands-heavy` 0.400 |
| A5 | 4 | FN `ar-brands-documented` 0.500 · FN `ar-brands-heavy` 0.429 · FN `he-brands-documented` 0.500 · FN `he-brands-heavy` 0.400 |
| A5b | 2 | FN `ar-brands-heavy` 0.429 · FN `he-brands-heavy` 0.400 |

Two observations the aggregate table hides:

- **`ar-brands-heavy` is missed by all six approaches.** An Arabic page whose four longest blocks are
  Latin product names is beyond every measure tried here. It is the residual limitation whichever
  approach is adopted.
- **The kinds of error differ.** A2's two mistakes include a false positive; A4's two are both false
  negatives. Under NFR-01 those are not equivalent costs.

### 4.5 Robustness: how close the decisions were

Two measurements that the confusion matrix cannot show.

**Pages within 0.05 of the threshold** — a decision this close is a coin toss on a corpus of this
size:

| Approach | Near-boundary pages | Which |
|---|---|---|
| A1 | 1 | `he-brands-heavy` |
| **A2** | **3** | `ar-brands-heavy`, **`en-arabic-names-list`**, **`en-arabic-names-credits`** |
| A3 | 2 | `ar-brands-documented`, `he-brands-documented` |
| A4 | 1 | `en-quoting-arabic-short` |
| A5 | 4 | `ar-brands-documented`, `he-brands-documented`, `en-quoting-arabic-short`, `en-arabic-names-credits` |
| A5b | 1 | `en-quoting-arabic-short` |

Two of A2's three near-boundary pages are English pages that must not be reported. That is the
evidence behind rejecting A2: its clean precision on this corpus is a margin of a few characters.

**Separation of the two classes** — the highest share among the negatives against the lowest among
the positives. No measure separates them completely on this corpus, but they are not equally bad:

| Approach | Highest negative | Lowest positive | Overlap |
|---|---|---|---|
| A1 / A2 (characters) | 0.682 | 0.283 | 0.399 |
| A3 (words) | 0.750 | 0.375 | 0.375 |
| A4 / A5 / A5b (runs, blocks) | 0.500 | 0.400 | **0.100** |

Changing the unit shrinks the overlap region fourfold. **That** is the finding — not that one
threshold scored better than another, but that runs and blocks place the two classes nearly four
times further apart than characters do. A measure whose classes overlap by 0.10 can be thresholded;
one whose classes overlap by 0.40 cannot, at any threshold.

### 4.6 The post-hoc probes (not scored)

| Probe | Label | A1 | A2 | A3 | A4 | A5 | A5b |
|---|---|---|---|---|---|---|---|
| `probe-en-short-name-list-plain` | must not | **FP** | **FP** | **FP** | ok | **FP** | ok |
| `probe-en-short-name-list-spans` | must not | ok | **FP** | ok | ok | ok | ok |
| `probe-ar-inline-emphasis` | needs `dir` | ok | ok | ok | ok | ok | ok |

The first probe is the new false positive described in §1: a short English attendee list with one
Arabic name per item, which the **production rule reports today**. The second tests whether inline
`<span>`s inflate A4's run count; they did not, because wrapping splits the surrounding English too.
The third tests the mirror — inline emphasis inside Arabic paragraphs — and no approach was
disturbed by it.

### 4.7 The ambiguous pages, for completeness

| Approach | `balanced-ar-en-parallel` | `balanced-he-en-parallel` |
|---|---|---|
| A1 | reports | silent |
| A2 | reports | reports |
| A3 | reports | silent |
| A4, A5, A5b | silent | silent |

The character measure gives opposite answers to two pages built to the same template, decided by
nothing but the Arabic and Hebrew phrases differing in length (0.514 against 0.429). The run and block
measures give both the same answer. Neither answer is *right* — that is why the pages are excluded —
but one pair of answers is at least consistent.

---

## 5. What this evidence does and does not support

Stated plainly, because a 30-page corpus is a small corpus.

- **It supports** a comparison of *measures* on the page types the corpus covers. The gating is
  identical across approaches and the baseline is verified against the real rule, so differences are
  attributable to the measure.
- **It does not support** a precision or recall estimate for real-world pages. Thirty hand-written
  pages are not a sample of the web; the confidence interval on a proportion from 13 positives is
  roughly ±0.2. The numbers in §4.2 rank the approaches; they do not predict field performance.
- **The corpus was written by the same person who wrote the approaches**, which is the standard
  objection to an experiment like this one. The mitigations applied are: labels fixed before the
  first run; labelling rules written down; ambiguous cases excluded rather than resolved; probes kept
  out of the scored set; and every number pinned by a test. The objection is reduced, not removed.
- **One category is thin.** `hebrew-with-brands` has two pages, and both are hard cases, so each
  approach's score there moves by 50 points per page.
- **No approach is tested against a real page.** `test_pages/` and the fixture corpus were not used
  as labelled data here, and a page drawn from an actual site would exercise markup patterns
  (inline `<a>`, `<strong>`, `<time>`, templated fragments) that a hand-written page does not.

---

## 6. Recommendation for the Alpha milestone

**Adopt approach 4, the text-run share, as BD-DIR-001's measure. Keep `MIN_RTL_SHARE` at 0.50 and
`MIN_STRONG_RTL` at 3. Do not lower the threshold.**

The reasoning, in order of weight:

1. **It is a strict improvement on the baseline, in both directions.** Two fewer false negatives and
   one fewer false positive on the scored corpus, plus one more false positive removed on the probes.
   No approach-4 mistake is a page the production rule gets right.
2. **It separates the classes rather than moving the line.** The overlap between the two classes
   falls from 0.399 to 0.100. Approach 2 reaches a similar F1 by placing the threshold 0.02–0.03 away
   from English pages carrying Arabic names, which is the opposite of what NFR-01 asks for.
3. **It keeps the Error severity honest.** Precision 1.000 on the scored corpus, and the two
   remaining mistakes are silence rather than a wrong Error.
4. **It is the cheapest of the length-independent measures.** About twenty lines in
   `context/unicode_bidi.py`, no new table, no new dependency, and nothing a future HTML version can
   invalidate — unlike the 44-name block-element list that approaches 5 and 5b require for an
   identical (5b) or worse (5) result.
5. **It explains itself in a finding.** "3 right-to-left runs against 1 left-to-right" is something
   an author can check by eye; "an RTL share of 0.412" is not.

**Conditions on adopting it**, so the change is made on evidence rather than on this document alone:

- **Expand the corpus to at least 100 pages first, pre-registered.** Label before measuring, and
  include real pages — the three probes in `corpus.PROBES` are the first candidates, together with
  pages carrying inline `<a>` and `<strong>` inside right-to-left prose, templated fragments, and
  tables. If approach 4's precision holds there, the case is made; if inline markup inflates run
  counts on real pages as §2 warns it might, approach 5b is the fallback, since it measured
  identically here and is insensitive to text-node boundaries.
- **Keep both counts in the finding's evidence.** Report `strongRtlCount` and `strongLtrCount`
  alongside the new `rtlRunCount` and `ltrRunCount`, so a field report can be re-scored under either
  measure without re-running the tool.
- **Keep `ar-brands-heavy` as a documented false negative.** No measure tried here catches it, and
  the documentation should say so rather than imply the problem is solved.
- **Do not bundle a threshold change with the unit change.** If both move at once, a later regression
  cannot be attributed to either.

**Not recommended:** lowering `MIN_RTL_SHARE` to 0.30 (§2, approach 2 — rejected on margin, not on
score), and approach 5 (a demonstrated false positive at the highest implementation cost).

---

## 7. Files created and modified

**Created — the experiment, none of it reachable from the tool:**

| File | Purpose |
|---|---|
| `experiments/__init__.py` | Marks the investigation package. |
| `experiments/bd_dir_001/__init__.py` | Package docstring stating the separation. |
| `experiments/bd_dir_001/approaches.py` | The six measures behind one interface, sharing the production gating. |
| `experiments/bd_dir_001/corpus.py` | 32 labelled pages with their reasoning, plus 3 post-hoc probes. |
| `experiments/bd_dir_001/evaluate.py` | Confusion matrices, the three rates, and the fidelity check. |
| `experiments/run_bd_dir_001.py` | The runner that produced every number above. |
| `tests/test_experiment_bd_dir_001.py` | 55 tests pinning the measurements, the fidelity, and the untouched thresholds. |
| `docs/EXPERIMENT_BD-DIR-001.md` | This document. |

**Modified:** none. No file under `src/`, no existing test, no existing document, and no
configuration was changed by this investigation.

`results/bd_dir_001_experiment.json` is written by `run_bd_dir_001.py --json`; `results/*.json` is
git-ignored by project convention, as the spike's output is, because the measurements belong in this
document and are regenerated on demand.

---

## 8. Confirmation that the production implementation is unchanged

- `git status` shows no modification to any file under `src/`, to any existing test, or to any
  existing document attributable to this work; the experiment adds new paths only.
- `MIN_STRONG_RTL == 3` and `MIN_RTL_SHARE == 0.5` are asserted in
  `test_the_production_thresholds_are_untouched`.
- The documented false negative still reproduces through the unmodified tool, with its documented
  numbers — 21 RTL, 30 LTR, share 0.412 — in `test_the_documented_false_negative_still_reproduces`.
- The registered rule set is still exactly BD-DIR-001, BD-DIR-002 and BD-DIR-003
  (`test_the_experiment_registers_no_rules`); the experiment registers nothing.
- BD-DIR-002 and BD-DIR-003 were not touched, and their tests are unchanged.
- The full suite: **566 passed, 1 xfailed** — the 511 passing tests and 1 strict xfail from before
  this work, plus 55 new tests, with none removed, skipped or weakened.
- `flake8` is clean across `src/`, `tests/` and `experiments/`.
