# BiDi UI Checker

**Static detection of bidirectional (BiDi), right-to-left and left-to-right text problems in HTML.**

> **Project status:** MVP development, Phase 1 (analysis engine). A Python command-line analyser
> with **7 of the 25 specified detection rules** is implemented and tested end to end. The web
> application (FastAPI + React) and rendered-page analysis are planned but not built.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Main Features](#main-features)
- [Detection Rules](#detection-rules)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Performance and Engineering Improvements](#performance-and-engineering-improvements)
- [Installation and Usage](#installation-and-usage)
- [Testing and Quality](#testing-and-quality)
- [Limitations and Scope](#limitations-and-scope)
- [Roadmap](#roadmap)
- [Documentation](#documentation)

---

## Project Overview

BiDi UI Checker reads HTML source code and reports concrete, located, explained problems with text
direction. These problems affect interfaces that display right-to-left (RTL) scripts such as Arabic
and Hebrew, alone or mixed with left-to-right (LTR) text such as English.

Such problems are easy to create and hard to see. An interface that renders correctly in English can
break in Arabic in ways a developer who does not read Arabic will never notice. Text can align to
the wrong edge, punctuation can jump to the wrong end of a sentence, and a user's name can reorder
the words around it. General-purpose HTML validators do not check for these problems, because the
markup is usually *valid*: it just declares the wrong direction, or none at all.

The tool is a **static advisory analyser**, not a correctness oracle. It reads source code and does
not render pages, so its findings are risk signals with an honest severity and a stated confidence,
not verdicts. Each finding gives the exact source position, the reason it is a risk, and a concrete
suggested fix.

**Intended users** (from [MVP_REQUIREMENTS.md](docs/MVP_REQUIREMENTS.md) §2):

| User | Use |
|---|---|
| Developer who does not read RTL scripts (primary target) | A located list of likely problems in plain English, each with a fix |
| Developer who does read RTL scripts | A fast triage pass over mechanical issues before design review |
| QA / accessibility reviewer | A machine-readable report to diff between builds |
| Researcher | Reproducible, rule-tagged output over a corpus of pages |
| Educator / student | Explanations and correct/incorrect examples for each rule |

**Academic context.** This is an academic software project investigating how bidirectional text is
handled in web interfaces, with particular attention to interfaces produced with AI code-generation
tools. The hypothesis that AI-generated interfaces show these problems more often than hand-written
ones *motivates* the project. It is not a finding of it: the requirements state that testing it
needs a measured comparison on a labelled corpus, which is listed as future work.

## Problem Statement

Each problem below is one the implemented rules detect. Every example is the input of a rule test,
and the rule fires on it.

**A missing base direction.** A page written in Arabic whose `<html>` declares no `dir` is laid out
left-to-right, because LTR is the browser default:

```html
<html lang="ar">            <!-- BD-DIR-001: should be <html lang="ar" dir="rtl"> -->
```

**A direction that contradicts the language.** The page says it is Arabic, then says it reads
left-to-right:

```html
<html lang="ar" dir="ltr">  <!-- BD-DIR-002 -->
```

**An invalid direction value.** `dir` accepts only `ltr`, `rtl` and `auto`. Browsers silently ignore
anything else, so the author believes a direction is set when it is not:

```html
<div dir="right">نص عربي</div>   <!-- BD-DIR-003: did you mean dir="rtl"? -->
```

**A direction declared in the wrong place.** Direction set on `<body>` or a wrapper instead of on
`<html>` orders the content correctly. It leaves the scrollbar side, document-level UI and anything
outside the wrapper left-to-right:

```html
<html lang="ar"><body dir="rtl">…</body></html>   <!-- BD-DIR-004 -->
```

**Unisolated dynamic values.** A template placeholder may be filled with an English name on one
user's screen and an Arabic name on another's. Without isolation, the punctuation next to it moves
for some users' data and not others':

```html
<p dir="rtl">أهلاً، {{ userName }}! لديك 3 رسائل.</p>               <!-- BD-MIX-002 -->
<p dir="rtl">أهلاً، <bdi>{{ userName }}</bdi>! لديك 3 رسائل.</p>    <!-- correct -->
```

**Invisible Unicode bidi controls.** Characters such as U+202E RIGHT-TO-LEFT OVERRIDE are invisible
in an editor but reorder what the reader sees. In a link label they can disguise a file type, the
mechanism behind filename spoofing and "Trojan Source" attacks. (Here and below the controls are
written as `\u202E` escapes, not as the characters themselves.)

```html
<a href="/files/invoice\u202Efdp.exe">invoice\u202Efdp.exe</a>   <!-- displays as "invoice.pdf"; BD-UNI-002 -->
```

**Direction in CSS.** A base direction can also be set with `direction: rtl` in CSS. The
implemented rules read a page's **own** `<style>` elements and `style` attributes on `html`,
`:root` and `body`, so a direction declared there is not reported as missing. External stylesheets
and the full CSS cascade are not analysed; see [Limitations](#limitations-and-scope).

## Main Features

### Implemented

- **HTML analysis** of a single file, several files, a directory (`.html` and `.htm`), or standard
  input.
- **Direction-declaration analysis**: a missing root direction, `dir`/`lang` conflicts (with BCP 47
  script subtags, so `az-Arab` is RTL and `az-Latn` LTR), invalid `dir` values, and direction
  declared below the root.
- **Invalid direction value detection**, with a named correction where the intent is obvious
  (`right` → `rtl`). Values are matched ASCII case-insensitively, and templated values such as
  `dir="{{ direction }}"` are exempt.
- **Unicode bidi control detection** over the raw source, including attribute values, comments,
  scripts and styles. Escaped forms (`&#x202E;`, `&#8238;`, CSS `\202e`) are also detected where
  they can spoof display order.
- **Mixed-direction interpolation analysis**: seven placeholder syntaxes in text nodes, with
  isolation by `<bdi>`, by a `dir`-carrying wrapper, or by isolate controls.
- **Source-location reporting**: line and column of the offending attribute, character or
  placeholder, not just of the element. Related locations point at the other half of a conflict,
  such as the `lang` that a `dir` contradicts. Each finding also carries a CSS selector naming the
  element.
- **Severity, confidence and false-positive risk** on every finding, with an explanation and a
  suggested fix.
- **Text and JSON reports**, the JSON with a documented schema, and exit codes for CI use.
- **In-source suppression** of a reviewed false positive:
  `<!-- bidi-check-disable-next-line RULE-ID -->`. A suppression naming an unknown rule, or
  matching nothing, is reported rather than ignored.
- **Unicode-correct classification**: direction comes from each character's Unicode bidi class, not
  from codepoint ranges, and the invisible marks (LRM, RLM, ALM) never make a page "RTL".
- **Offline by design**: the analyser never fetches a URL.
- **Clean-corpus regression testing**: a corpus of correct pages that must stay free of errors.

### Not implemented

18 further specified rules, including all CSS-property rules. Also missing: CSS cascade resolution,
loading of linked or separate `.css` files, JavaScript execution, rendered-page inspection and the
web interface. See [Roadmap](#roadmap).

## Detection Rules

Seven rules are implemented and registered. The list below was checked against the rule registry
and [DETECTION_RULES.md](docs/DETECTION_RULES.md), which gives each rule's full detection logic,
limitations and examples.

| ID | Name | What it detects | Severity | Confidence | Status |
|---|---|---|---|---|---|
| [BD-DIR-001](docs/DETECTION_RULES.md#bd-dir-001) | Missing `dir` on `<html>` with RTL content | A predominantly RTL document whose root declares no direction in markup or in its own CSS | Error | 0.90 | Implemented |
| [BD-DIR-002](docs/DETECTION_RULES.md#bd-dir-002) | `dir` contradicts `lang` | An element whose `dir` is the opposite of its language's writing direction | Error | 0.95 | Implemented |
| [BD-DIR-003](docs/DETECTION_RULES.md#bd-dir-003) | Invalid `dir` value | A `dir` that is not `ltr`, `rtl` or `auto`, including `dir=""` | Error | 0.95 | Implemented |
| [BD-DIR-004](docs/DETECTION_RULES.md#bd-dir-004) | Direction declared below `<html>` only | An RTL document whose direction is set on `<body>` or a wrapper holding most of its text, not on the root | Warning | 0.60 | Implemented |
| [BD-UNI-001](docs/DETECTION_RULES.md#bd-uni-001) | Deprecated embedding/override control characters | The legacy controls LRE, RLE, PDF, LRO, RLO anywhere in the source | Warning | 0.95 | Implemented |
| [BD-UNI-002](docs/DETECTION_RULES.md#bd-uni-002) | Override controls spoofing display order | LRO/RLO, literal or escaped, in attributes, link labels, comments, or files with no balanced controls | Error | 0.95 | Implemented |
| [BD-MIX-002](docs/DETECTION_RULES.md#bd-mix-002) | Unknown-direction interpolated value not isolated | A template placeholder in page text with no isolation around it | Warning | 0.60 | Implemented |

Confidence is the rule's default. BD-MIX-002 lowers it to 0.40 on LTR pages, and again for
placeholders named like numbers (`count`, `id`, …).

**What the rules deliberately do not report.** Each rule's precision depends on its exemptions,
which are tested as carefully as its detections:

- **BD-DIR-001** ignores RTL text that only appears in `<script>`, `<style>`, comments or
  attributes. It also ignores pages whose only RTL characters are invisible marks, text already
  inside an element declaring its own `dir` (BD-DIR-004's concern), and an English page quoting a
  short Arabic phrase. It decides "predominantly RTL" by character count, which has measured
  failures in both directions; see [Limitations](#limitations-and-scope).
- **BD-DIR-002** skips `dir="auto"`, unrecognised or script-ambiguous languages, transliteration
  (`lang="ar-Latn" dir="ltr"`) and `<bdo>`, whose purpose is to override direction.
- **BD-DIR-003** accepts `dir="RTL"` (ASCII case-insensitive) and templated values.
- **BD-DIR-004** reports only the outermost misplaced declaration, and only when its subtree holds
  most of the page's strong text. A deliberately LTR page with one RTL region is correct and is not
  reported. `dir="auto"` below the root is a known, pinned gap.
- **BD-UNI-001** leaves the isolate controls U+2066–U+2069 alone, since they are the recommended
  fix.
- **BD-UNI-002** ignores embeddings, which cannot spoof, and balanced overrides in body text. It
  also ignores prose that names a control as an escape such as `\u202E`.
- **BD-MIX-002** ignores placeholders in attributes, comments, scripts and styles. It also ignores
  those wrapped in `<bdi>`, in a `dir` element that carries nothing else, or in isolate controls. A
  `dir` on an element that also carries the surrounding sentence does **not** isolate the
  placeholder, which is why the rule fires on its own worked example above.

The remaining 18 rules (BD-DIR-005, BD-INH-001–004, BD-MIX-001/003/004/005, BD-CSS-001–007,
BD-UNI-003/004) are **specified, not implemented**.

## How It Works

```mermaid
flowchart TD
    A["Input: files, directories or stdin<br/>(loader.py)"] --> B["Decode UTF-8, strip BOM"]
    B --> C["Parse with BeautifulSoup html.parser<br/>Build SourceMap over raw text<br/>(AnalysisContext)"]
    C --> D["Run each enabled rule<br/>(rules/registry.py)"]
    D --> E["Apply in-source suppressions<br/>(suppression.py)"]
    E --> F["Deduplicate, sort by location<br/>(analyzer.py)"]
    F --> G["Render text or JSON<br/>(reporting/)"]
    G --> H["Print or write the report, set exit code<br/>(cli.py)"]
```

1. **Input acquisition.** `loader.py` finds `.html`/`.htm` files under the given paths, or the CLI
   reads standard input. Input is decoded as UTF-8 by default (`--encoding` overrides it) and any
   byte-order mark is stripped.
2. **HTML parsing.** BeautifulSoup with the standard-library `html.parser` backend. It was the
   only backend that reported reliable line numbers in every test case
   ([SPIKE_RESULTS.md](docs/SPIKE_RESULTS.md)). `lxml` discards source positions entirely and is
   excluded from production use.
3. **Analysis context.** One read-only `AnalysisContext` per file holds the parse tree, the raw
   source and a `SourceMap`, plus lazily built indexes. Rules read it; they never parse.
4. **Source-region and text-node analysis.** Shared helpers in `context/` classify characters by
   Unicode bidi class and resolve `lang` to a writing direction. They also measure how much text a
   declaration governs, read the page's own CSS `direction` declarations, scan the raw source for
   control characters, and find template placeholders in text nodes.
5. **Rule execution.** Every enabled rule's `check()` runs against the context. A rule that raises
   becomes a diagnostic in the report rather than crashing the run.
6. **Finding generation.** Each finding carries a rule ID, category, severity, confidence,
   false-positive risk, message, explanation, suggestion, evidence and a documentation anchor.
   Findings silenced by suppression comments are removed, and duplicates at the same rule and
   position are merged.
7. **Source-location mapping.** Parsers record the line an element starts on, but not where an
   attribute or a piece of text sits. `SourceMap` recovers exact spans from the raw source. Text
   matches are checked against a lexer's regions, so a placeholder inside a comment or `<script>` is
   never the one reported.
8. **Final reporting.** The canonical report (metadata, summary, findings, standing limitations,
   diagnostics) is projected to text or JSON, and the CLI sets the exit code.

## Architecture

```
BiDi/
├── src/bidi_checker/
│   ├── cli.py              Command-line entry point (bidi-check)
│   ├── analyzer.py         Pipeline orchestration: rules, suppression, dedup, sort
│   ├── loader.py           File discovery and decoding
│   ├── sourcemap.py        Exact positions of attributes and text in the raw source
│   ├── suppression.py      In-source suppression comments
│   ├── console.py          UTF-8-safe terminal output
│   ├── context/            The prepared analysis context and shared analysis helpers
│   ├── rules/              Rule interface, registry, and the implemented rules
│   ├── model/              Finding, Location, Severity, Report
│   └── reporting/          Text and JSON reporters
├── tests/                  pytest suite
│   └── fixtures/           positive/ (must fire) and clean/ (must stay error-free)
├── docs/                   Requirements, rules, test plan, architecture, spike, experiment
├── experiments/            BD-DIR-001 predominance-measure experiment
├── spike/                  Parser-backend evaluation script
├── test_pages/             The original hand-written example pages
├── results/                Default output directory for reports
├── checker/                Superseded placeholder (empty checker.py), kept pending removal
├── pyproject.toml          Package metadata, dependencies, pytest configuration
└── requirements-lock.txt   Pinned versions for reproducible runs
```

| Component | Responsibility |
|---|---|
| `rules/` | `base.py` defines the rule interface: ID, category, default severity and confidence, false-positive risk, `check()`. `registry.py` registers and orders rules. `direction.py` holds BD-DIR-001–004, `unicode_controls.py` BD-UNI-001–002, `mixed.py` BD-MIX-002. |
| `context/` | `analysis.py` (`AnalysisContext`: parse tree, element iteration, attribute positions, selectors). `unicode_bidi.py` (bidi-class classification), `language.py` (BCP 47 → direction), `direction.py` (declaration placement and governed text), `inline_css.py` (in-document CSS `direction`), `control_scan.py` (raw-source control-character lexer), `templating.py` and `interpolation.py` (placeholder syntaxes and their source positions). |
| `sourcemap.py` | Maps parsed elements back to the original text: attribute spans, the *n*th same-name tag on a line, and text occurrences. This is what makes a finding point at column 17 rather than at "the `<html>` element". |
| `model/` and `reporting/` | The canonical finding and report model, and the two projections of it: `text_report.py` and `json_report.py`. |
| `tests/` and fixtures | Rule, context, source-map, reporting, CLI and documentation-consistency tests. `fixtures/positive/` (24 pages) and `fixtures/clean/` (21 pages) are the two corpora. |
| `docs/` | The specification set; see [Documentation](#documentation). |

Adding a rule means writing one class with a `check()` method and registering it. Parsing, position
lookup, suppression and reporting are shared. A documentation-consistency test fails if a rule is
registered but not documented as implemented, or the reverse.

## Performance and Engineering Improvements

### Selector-path caching

Every finding names its element with a CSS path such as `html > body > ul > li:nth-of-type(3)`.
That path used to be built by rebuilding the parent's list of same-name children on every call. In
a parent holding *N* same-name children (which is exactly what a templated list renders to), naming
*N* findings therefore cost O(N²). BD-MIX-002 reports once per placeholder and exposed this
immediately: on a 4,700-row page, profiling attributed 35.5 of 37.5 seconds to selector
construction.

The fix indexes the positions of each parent's same-name children **once**, caches the index on the
`AnalysisContext` against `(id(parent), tag name)`, and reuses it. Measured during that work:

| Test case | Before | After |
|---|---:|---:|
| 2,000 flat placeholders | 1.279 s | 0.323 s |
| 4,700 flat placeholders | 5.395 s | 1.056 s |
| 3,000 sectioned placeholders | 1.565 s | 0.917 s |

The 4,700-row case is the ~500 KB page recorded in [ARCHITECTURE.md](docs/ARCHITECTURE.md) §7
(5.40 s → 1.06 s). These are end-to-end timings of one machine and one page shape: they show the
change of complexity class, not a performance guarantee. A test asserts the complexity class
rather than a time budget: ten times the rows must cost well under a hundred times the time.

**The tree-immutability assumption.** Keying the cache by `id()` is safe only because the parsed
tree is never modified during a run. Every cached tag stays reachable from the parse tree for the
context's whole lifetime, so no object is freed and no `id` is reused. A future rule that mutates
the tree would invalidate both this cache and the line-occurrence index that works the same way.

### Identity-based sibling positions

The original code located an element among its siblings with `list.index`, which compares by
`==`. BeautifulSoup compares tags *structurally*, so every byte-identical sibling reported the
position of the first: a list of identical rows gave `li:nth-of-type(1)` for every row. The first
optimisation preserved that output deliberately, so that a performance change would not also
change results. The defect was then corrected separately, and **is implemented**. Positions are now
recorded per element by object identity and follow CSS `:nth-of-type()`: one plus the number of
preceding siblings with the same tag name.

```
Before:  li:nth-of-type(1)  li:nth-of-type(1)  li:nth-of-type(1)  li:nth-of-type(1)
After:   li:nth-of-type(1)  li:nth-of-type(2)  li:nth-of-type(3)  li:nth-of-type(4)
```

On a page of 4,700 identical placeholder rows, the 4,700 BD-MIX-002 findings now carry 4,700
distinct selectors instead of one. Line and column were always correct; the selector is what a
reader or a future web interface would use to find the element in the DOM. Deduplication keys on
rule and position, not the selector, so no finding was gained or lost. The correction kept the
cache and removed the equality-matching work. Measured old against new on the same synthetic pages
(median of nine interleaved runs), end-to-end time was unchanged or slightly lower in every case,
and selector construction alone was about 2–2.6× faster. The figures are in
[ARCHITECTURE.md](docs/ARCHITECTURE.md) §7.

`tests/test_selector_positions.py` checks selectors against two independent oracles. One is a
reference written from the CSS definition. The other is a round trip through soupsieve
(BeautifulSoup's CSS engine), which requires each selector to select exactly the element it was
produced for.

## Installation and Usage

### Requirements

Python 3.11 or newer. The suite was verified on Python 3.14.4.

### Installation

```bash
git clone https://github.com/Afnanrabieh/BiDi.git
cd BiDi

python -m venv .venv
.venv\Scripts\activate          # Windows (cmd); PowerShell: .venv\Scripts\Activate.ps1
source .venv/bin/activate       # macOS / Linux

pip install -e ".[dev]"         # the analyser and pytest
pip install flake8              # linting (not part of the dev extra)
```

Runtime dependencies are `beautifulsoup4` and `tinycss2`. To reproduce the exact versions this
project was verified against (this includes pytest, Flake8, and the optional `html5lib` and `lxml`
backends used by the parser tests), install the lock file, then the package itself:

```bash
pip install -r requirements-lock.txt
pip install -e . --no-deps
```

### Running the analyser

The package installs a `bidi-check` command.

```bash
bidi-check test_pages/incorrect.html
```

```
test_pages/incorrect.html
  3:17  error         BD-DIR-002  Element declares lang="ar" (a right-to-left language) but dir="ltr".
                                  -> Change dir="ltr" to dir="rtl" on the <html> element.
                                     3:7  The conflicting lang="ar" is declared here.

1 error, 0 warnings, 0 suggestions, 0 for visual review
Limitations: CSS cascade not resolved; JavaScript not executed; rendered output not inspected; columns approximate in malformed markup.
```

More examples:

```bash
bidi-check tests/fixtures/positive                        # a whole directory
bidi-check test_pages --format json --output results/report.json
bidi-check test_pages/incorrect.html --show-snippets      # include the source line
bidi-check --disable BD-DIR-002 test_pages/incorrect.html # turn off one rule
bidi-check < test_pages/incorrect.html                    # read from standard input
```

| Option | Purpose |
|---|---|
| `--format text\|json` | Output format. Default: `text`. |
| `--output PATH` | Write the report to a file instead of standard output. |
| `--fail-on LEVEL` | Lowest severity giving a non-zero exit: `error`, `warning`, `suggestion`, `visual-review`, or `never`. Default: `error`. |
| `--disable RULE_ID` | Turn off a rule. Repeatable. |
| `--encoding NAME` | Input file encoding. Default: `utf-8`. |
| `--show-snippets` | Include the source line in text output. |
| `--no-limitations` | Omit the trailing limitations line. |
| `--version` | Print the version. |

| Exit code | Meaning |
|---|---|
| `0` | No finding at or above the `--fail-on` threshold. |
| `1` | At least one such finding. |
| `2` | The tool could not run: bad arguments or an unreadable input. |

### JSON output

Each finding in the JSON report has this shape (the `explanation`, `snippet` and
`falsePositiveRisk` fields are omitted here):

```json
{
  "ruleId": "BD-DIR-002",
  "category": "direction-declaration",
  "severity": "error",
  "confidence": 0.95,
  "message": "Element declares lang=\"ar\" (a right-to-left language) but dir=\"ltr\".",
  "suggestion": "Change dir=\"ltr\" to dir=\"rtl\" on the <html> element.",
  "location": { "file": "test_pages/incorrect.html", "line": 3, "column": 17, "endColumn": 25 },
  "element": { "tag": "html", "selector": "html", "attribute": "dir" },
  "evidence": {
    "langSubtag": "ar",
    "langScriptDirection": "rtl",
    "declaredDir": "ltr",
    "resolvedVia": "language-table"
  },
  "relatedLocations": [
    {
      "location": { "file": "test_pages/incorrect.html", "line": 3, "column": 7, "endColumn": 15 },
      "message": "The conflicting lang=\"ar\" is declared here."
    }
  ],
  "docsAnchor": "DETECTION_RULES.md#bd-dir-002"
}
```

The report envelope also carries `schemaVersion`, `tool`, `generatedAt`, `target`, `configuration`,
`summary`, `limitations` and `diagnostics`. Arabic and Hebrew are written as UTF-8, not escape
sequences. The full schema is in [ARCHITECTURE.md](docs/ARCHITECTURE.md) §6.

## Testing and Quality

```bash
pytest
flake8 src tests spike experiments
```

**Current status:** **1224 passed, 1 xfailed**, Flake8 clean. This was verified by running both
commands for this revision of the README; it is not carried over from an earlier report. The one
expected failure is strict and documents a real limitation of the optional `html5lib` backend,
which miscounts the first line when a file starts with a byte-order mark. Because it is strict, it
will be reported if that behaviour ever changes.

| Area | Files | Tests | Role |
|---|---|---:|---|
| Rule-specific | `test_rule_bd_*.py` (7 files) | 623 | Each rule's detections, exemptions, locations, messages and interactions with other rules |
| Shared context | `test_unicode_bidi.py`, `test_language_direction.py`, `test_context_direction.py`, `test_control_scan.py`, `test_interpolation.py`, `test_selector_positions.py` | 389 | The helpers every rule relies on: bidi classes, language resolution, governed text, control scanning, placeholder location, selector paths |
| Source positions | `test_sourcemap.py`, `test_css_positions.py` | 44 | Attribute and text spans in the raw source; tinycss2 declaration positions |
| Reporting and CLI | `test_cli.py`, `test_json_report.py`, `test_console_encoding.py`, `test_suppression.py` | 80 | Output formats, exit codes, stdin, Windows UTF-8 output, suppression comments |
| Parser and docs | `test_parser_backends.py`, `test_docs_consistency.py`, `test_experiment_bd_dir_001.py` | 89 | Backend position behaviour, code/documentation agreement, the pinned experiment |

**Fixture-based tests.** `tests/fixtures/positive/` holds pages named for the rule they must
trigger. BD-DIR-004 and BD-MIX-002 also assert that their fixtures trigger no other rule.
`tests/fixtures/clean/` holds correct pages, and every rule asserts that they produce **no
errors**. BD-UNI-001, BD-UNI-002 and BD-MIX-002 further assert that they never fire on the clean
corpus at all. BD-DIR-004 asserts that it fires on exactly one clean page,
`clean_css_direction_body.html`. That page declares its direction through
`body { direction: rtl }`, so its text is ordered correctly but the direction is not declared at
the root; the result is a Warning, not an error. The clean corpus is the more important of the two
corpora, because a linter that cries wolf gets disabled.

**Documentation consistency.** `test_docs_consistency.py` fails if the registered rules and the
rules documented as implemented in [DETECTION_RULES.md](docs/DETECTION_RULES.md) ever differ, or if
a rule's severity or documentation anchor disagrees with its specification.

## Limitations and Scope

These are stated openly rather than left to be discovered:

- **18 of the 25 specified rules are not implemented**, including every CSS-property rule
  (BD-CSS-\*), every inheritance rule (BD-INH-\*), and four of the five mixed-content rules.
- **The CSS cascade is not resolved.** Only a page's own `<style>` elements and `style` attributes
  are read, and only for `direction` on `html`, `:root` and `body`. Stylesheets referenced by
  `<link>` and separate `.css` files are not loaded. A page declaring its direction only in an
  external stylesheet is therefore reported by BD-DIR-001.
- **JavaScript is not executed**, so direction or content set at runtime is invisible.
- **The rendered page is not inspected.** Problems that only appear after layout cannot be detected.
  The tool performs no accessibility validation.
- **BD-DIR-001's "predominantly RTL" test counts characters**, so it weighs a language by how much
  room its text takes. It fails both ways: an Arabic page full of Latin brand names can be missed,
  and a short English page full of Arabic names can be wrongly reported. A text-run measure scored
  better on a 30-page experimental corpus but **has not been adopted**. Thirty hand-written pages
  are not enough evidence; see [EXPERIMENT_BD-DIR-001.md](docs/EXPERIMENT_BD-DIR-001.md).
- **Template interpolation is recognised by pattern, not by template engine.** Literal braces in
  prose (`use {braces} like this`) are read as a placeholder and reported. Placeholders whose source
  form differs from the parsed text (for example containing `&amp;`) are skipped, not reported at
  an approximate position. Isolation by CSS `unicode-bidi: isolate` is not recognised.
- **Context-dependent false positives are possible by design.** A Warning such as BD-DIR-004 or
  BD-MIX-002 cannot know the author's intent or the type of a substituted value. Suppression
  comments exist for reviewed cases.
- **Source positions are approximate in malformed markup.** They are recovered from the raw source,
  so badly broken HTML can shift columns. A selector is guaranteed to identify its element only in
  a well-formed tree.
- **The language tables are finite**, but fail safely: an unknown language produces no finding
  rather than a wrong one.
- **Caret alignment is wrong on RTL lines** in text output with `--show-snippets`, because the `^^^`
  marker is positioned by character count. Snippets are off by default.
- **Standard input on Windows is decoded with the console code page**, not UTF-8, so Arabic or
  Hebrew piped into `bidi-check` is garbled before analysis and can go unreported. Passing the file
  as a path, or setting `PYTHONIOENCODING=utf-8`, avoids it. Files given as paths are unaffected.

## Roadmap

**Implemented**

- Requirements, 25 rule specifications, test plan and architecture
- Parser-backend evaluation and the source-position design
- The analysis engine: loader, context, source map, rule registry, suppression, text and JSON
  reports, CLI
- BD-DIR-001, BD-DIR-002, BD-DIR-003, BD-DIR-004, BD-UNI-001, BD-UNI-002, BD-MIX-002
- Selector-path caching and identity-based sibling positions
- An experiment comparing six predominance measures for BD-DIR-001 (recommendation recorded, not
  adopted)

**In progress: Phase 1, analysis engine**

- Rule coverage: the remaining 18 rules, next BD-INH-002 and BD-MIX-001
- BD-DIR-001's predominance measure: changing it awaits a labelled corpus of at least 100 pages,
  including real ones

**Planned / deferred**

- CSS analysis: the physical-property rules (BD-CSS-001–007) and static selector matching for the
  inheritance rules
- Phase 2, web application: a FastAPI service around the engine; a React + TypeScript interface
  with source highlighting; paste, upload and inline editing
- Phase 3, visual analysis: rendered-page inspection with Playwright, for issues only visible after
  layout
- Possible extensions: Tailwind CSS utility-class analysis; a measured comparative study of
  directionality issues in AI-generated interfaces

## Documentation

| Document | Contents |
|---|---|
| [MVP_REQUIREMENTS.md](docs/MVP_REQUIREMENTS.md) | Problem statement, target users, functional and non-functional requirements, exclusions, assumptions |
| [DETECTION_RULES.md](docs/DETECTION_RULES.md) | All 25 MVP rules: detection logic, examples, severity, implementation status and known false positives |
| [TEST_PLAN.md](docs/TEST_PLAN.md) | Testing strategy, test cases, corpora and per-module test inventory |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data flow, JSON report schema, phasing, design decisions and risks |
| [SPIKE_RESULTS.md](docs/SPIKE_RESULTS.md) | Measured parser-backend comparison and the findings behind the design |
| [EXPERIMENT_BD-DIR-001.md](docs/EXPERIMENT_BD-DIR-001.md) | Comparison of six ways to decide whether a page is predominantly RTL; a recommendation, not an adopted change |

---

This project is developed as part of academic research into bidirectional text handling in web
interfaces.
