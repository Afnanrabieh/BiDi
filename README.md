# BiDi UI Checker

**Detecting Bidirectional (BiDi), RTL, and LTR issues in web interfaces.**

BiDi UI Checker is an academic software project that aims to help developers identify and understand text-direction and bidirectional layout issues in web interfaces.

The tool analyzes HTML and CSS source code to detect potential problems involving Right-to-Left (RTL), Left-to-Right (LTR), and bidirectional text. It provides structured findings that explain the detected issue, its location, and a suggested correction.

The project particularly focuses on multilingual interfaces containing Arabic, Hebrew, English, and mixed-direction content, including interfaces generated with AI tools.

> **Project status:** MVP development in progress. The Python analysis engine and the first seven detection rules — the direction-declaration rules BD-DIR-001 to BD-DIR-004, the Unicode-control rules BD-UNI-001 and BD-UNI-002, and the mixed-content rule BD-MIX-002 — have been implemented end to end. The final React + TypeScript + FastAPI web application is planned but not yet implemented.

---

## Table of Contents

- [The Problem](#the-problem)
- [Project Goals](#project-goals)
- [Current Features](#current-features)
- [How It Works](#how-it-works)
- [Implemented Detection Rules](#implemented-detection-rules)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Running Tests](#running-tests)
- [Development Roadmap](#development-roadmap)
- [Current Limitations](#current-limitations)
- [Documentation](#documentation)

---

## The Problem

Modern web applications frequently support multiple languages and writing directions.

- **LTR (Left-to-Right):** Used by languages such as English.
- **RTL (Right-to-Left):** Used by languages such as Arabic and Hebrew.
- **BiDi (Bidirectional Text):** Describes text containing multiple writing directions within the same content.

Incorrect direction attributes or conflicting direction settings can cause text and interface elements to appear incorrectly.

For example:

```html
<html lang="ar" dir="ltr">
```

This element declares Arabic as its language while explicitly setting its text direction to LTR.

Such inconsistencies can lead to confusing multilingual user experiences.

BiDi UI Checker aims to identify these issues automatically and help developers understand how to fix them.

## Project Goals

The main goals are:

1. Detect potential RTL, LTR, and BiDi issues in HTML and CSS.
2. Identify conflicting language and direction declarations.
3. Provide accurate source locations for detected problems.
4. Explain why each issue may cause a problem.
5. Suggest possible corrections.
6. Generate structured analysis reports.
7. Provide an accessible web interface for analyzing source code.

The project follows an MVP-first development approach: implement one complete, well-tested path through the system before adding breadth. The analysis engine was therefore built as a command-line tool with a single working detection rule, so that parsing, source positions, Unicode handling, and report generation could all be validated before the remaining rules and the web interface are built on top of them.

## Current Features

What works today:

- **HTML analysis** of a single file, several files, a whole directory, or standard input.
- **Exact source locations** — line and column of the offending attribute, not just the element.
- **Related locations** — a finding can point at the second half of a conflict, such as the `lang` attribute that contradicts a `dir` attribute.
- **Explanations and suggestions** in every finding, not just a rule code.
- **Two output formats** — a human-readable text report and a structured JSON report with a documented schema.
- **Correct Unicode handling** — character direction is determined from Unicode bidi classes, and invisible directional marks (RLM, LRM, ALM) are deliberately excluded, so a page is never classified as RTL because of a character nobody can see.
- **Full UTF-8 output on Windows**, so Arabic and Hebrew render in the terminal instead of raising an encoding error.
- **Meaningful exit codes**, so the tool can be used in a CI pipeline.
- **Offline by design** — the analyzer never fetches a remote URL.
- **In-source suppression** — a reviewed false positive can be silenced at its line with a `<!-- bidi-check-disable-next-line RULE-ID -->` comment.

What is documented but not yet implemented: 20 further detection rules, CSS cascade analysis, and the web interface. See [Development Roadmap](#development-roadmap).

## How It Works

The analysis runs as a pipeline:

```
HTML file(s)
   ↓  loader        read and decode as UTF-8, strip any byte-order mark
   ↓  context       parse with BeautifulSoup, build a source map of the raw text
   ↓  rules         run every enabled rule against the parsed document
   ↓  analyzer      remove duplicates, apply severity settings, sort by location
   ↓  reporting     render as text or JSON
   ↓  CLI           print the report, return an exit code
```

Two details are worth highlighting, because they shape the whole design:

**Source positions come from the raw text, not from the parser.** HTML parsers report which line an element starts on, but none of them reports where an individual attribute sits. A dedicated `SourceMap` module therefore scans the original source to locate the exact span of an attribute. This is what makes a finding point at column 17 of line 3 rather than at the element as a whole. The parser backends were compared before this decision was made; the results are recorded in [SPIKE_RESULTS.md](docs/SPIKE_RESULTS.md).

**Direction is decided by Unicode bidi class, not by codepoint ranges.** Checking whether a character "is Arabic" by comparing its codepoint against a range is a common shortcut that misclassifies punctuation, digits, and invisible marks. The tool asks Python's `unicodedata` module for each character's bidi class instead, and treats the 12 invisible bidi control characters as carrying no direction at all.

Each rule receives a parsed document and returns findings. Adding a rule means writing one class with a `check()` method and registering it; parsing, position lookup, and reporting are shared.

## Implemented Detection Rules

Seven of the 25 specified rules are built: four of the five direction-declaration rules, two of
the four Unicode-control rules, and one of the five mixed-content rules. Each is specified in full,
with its limitations, in [DETECTION_RULES.md](docs/DETECTION_RULES.md).

| ID | Name | Severity | Tests |
|---|---|---|---|
| BD-DIR-001 | Missing `dir` on `<html>` with RTL content | Error | 80 |
| BD-DIR-002 | `dir` contradicts `lang` | Error | 61 |
| BD-DIR-003 | Invalid `dir` value | Error | 102 |
| BD-DIR-004 | Direction declared below `<html>` only | Warning | 83 |
| BD-UNI-001 | Deprecated embedding/override control characters | Warning | 71 |
| BD-UNI-002 | Override controls spoofing display order | Error | 83 |
| BD-MIX-002 | Unknown-direction interpolated value not isolated | Warning | 142 |

### BD-DIR-001 — Missing `dir` on `<html>` with RTL content

**Severity:** Error · **Confidence:** high · **False-positive risk:** low

The document's text is predominantly right-to-left, but the root element declares no base direction,
so the browser falls back to left-to-right.

**Problematic:**

```html
<html lang="ar">
  <body><h1>حجز موعد</h1></body>
</html>
```

**Correct:**

```html
<html lang="ar" dir="rtl">
  <body><h1>حجز موعد</h1></body>
</html>
```

**How it is detected:** visible text is classified by Unicode bidi class. The strong right-to-left
characters must number at least three *and* form a strict majority of all strong characters before
the rule speaks.

**Deliberately not reported:**

- Text already inside an element that declares its own `dir` — on `<body>`, or on a wrapper. The
  direction is declared, just not on the root, which is BD-DIR-004's concern at Warning severity.
- A base direction set in CSS on `html`, `:root`, or `body`, whether in a `<style>` element or a
  `style` attribute.
- An English page quoting a short Arabic or Hebrew phrase — its root should stay `ltr`. On a *very
  short* English page this protection can fail; see the measured limitation below.
- A page whose only right-to-left characters are the **invisible** directional marks. U+200F and
  U+061C carry strong bidi classes, so a naive check reports a purely English page.
- Right-to-left text that appears only in `<script>`, `<style>`, a comment, or an attribute value.
- A fragment with no `<html>` element at all.

**Known limitations, measured.** One false positive comes from the unresolved cascade: a page that
declares its direction only in an external stylesheet is reported, because the MVP does not load
`<link>`ed CSS. The others come from the measure itself. Because the share is counted over
*characters*, it weighs each language by how much room its text takes rather than by how much of the
page is written in it, and it therefore fails in **both** directions: an Arabic page carrying Latin
brand names measures a share of `0.41` and is **missed**, while a short English page carrying Arabic
personal names measures `0.52` and is **wrongly reported**.

An experiment compared six candidate measures against a 30-page labelled corpus and found that
counting *text runs* instead of characters scores better on that corpus (precision `1.000` against
`0.900`, recall `0.846` against `0.692`). **It has not been adopted**: the production rule still
counts characters, both thresholds are unchanged, and 30 hand-written pages are not evidence about
real web pages. A corpus of at least 100 labelled pages including real ones is the condition for
changing it. See [EXPERIMENT_BD-DIR-001.md](docs/EXPERIMENT_BD-DIR-001.md) and
[DETECTION_RULES.md](docs/DETECTION_RULES.md).

### BD-DIR-003 — Invalid `dir` value

**Severity:** Error · **Confidence:** high · **False-positive risk:** low

`dir` accepts only `ltr`, `rtl`, and `auto`. A browser silently ignores anything else and falls back
to inheritance, so the author believes a direction is set when it is not and nothing in the rendered
page says otherwise.

**Problematic:**

```html
<div dir="right">نص عربي</div>
<div dir="">نص عربي</div>
```

**Correct:**

```html
<div dir="rtl">نص عربي</div>
```

**How it is detected:** every `dir` attribute's value is lowercased and compared against the three
keywords. Where the intent is obvious the finding names the correction — `right` → `rtl`,
`left` → `ltr`, `automatic` → `auto` — and where it is not, it lists the three keywords rather than
guessing.

**Deliberately not reported:**

- `dir="RTL"` and `dir="Auto"` — the match is ASCII case-insensitive, so these are valid.
- A template placeholder such as `dir="{{ direction }}"` or `dir="${dir}"` — the value a browser
  sees is substituted server-side and the tool cannot read it.

### BD-DIR-002 — `dir` contradicts `lang`

**Severity:** Error · **Confidence:** high · **False-positive risk:** low

An element declares a language written in one direction while explicitly setting the opposite direction.

**Problematic:**

```html
<html lang="ar" dir="ltr">
```

**Correct:**

```html
<html lang="ar" dir="rtl">
```

**How it is detected:** for every element carrying both `lang` and `dir`, the language's writing direction is resolved and compared against the declared `dir`. Where `lang` carries an explicit script subtag the script decides, so `lang="az-Latn"` resolves to LTR and `lang="az-Arab"` to RTL.

**Deliberately not reported**, to keep the Error severity trustworthy:

- `dir="auto"` — the browser decides from the content, so it cannot contradict anything.
- An ambiguous language with no script subtag, such as a bare `lang="az"` — neither `dir` value can be shown to be wrong.
- **An unrecognised language**, such as `lang="zz"` — its direction cannot be established, so no conflict can be proven.
- Transliterated content such as `lang="ar-Latn" dir="ltr"` — Arabic written in Latin script really is LTR.
- **`<bdo>` elements** — `<bdo>` exists to override direction, so a `dir` that disagrees with `lang` is what the element is for. `<bdi>` is still checked: it isolates a run rather than overriding it.
- Invalid `dir` values — a separate documented rule covers those.

A finding that survives all of that can still be wrong in a way only the author can judge — Arabic transliterated into Latin characters but tagged as bare `lang="ar"`, for instance. For those, a suppression comment silences the rule at that line:

```html
<!-- bidi-check-disable-next-line BD-DIR-002 -->
<p lang="ar" dir="ltr">Ahlan wa sahlan</p>
```

A comment that names an unknown rule, or that matches no finding, is reported as a diagnostic rather than quietly doing nothing.

### BD-UNI-001 — Deprecated embedding/override control characters

**Severity:** Warning · **Confidence:** high · **False-positive risk:** low

The five legacy bidi controls — U+202A LRE, U+202B RLE, U+202C PDF, U+202D LRO, U+202E RLO — let an
embedded run reorder the text around it, and Unicode now directs authors to the isolate controls
instead. They are invisible in an editor and nest fragilely, so one unterminated control silently
reorders every paragraph that follows it.

**Problematic:** `<p>النص\u202Breversed text\u202C</p>`

**Correct:** `<p>النص<bdi>embedded text</bdi></p>`, or the isolate controls if markup is unavailable.

**How it is detected:** the raw decoded source is scanned for the five codepoints — the whole file,
including attribute values, comments, and `<script>` and `<style>` bodies. Each occurrence is
reported at its own line and column with its codepoint, Unicode name, and abbreviation.

**Deliberately not reported:**

- The isolate controls U+2066–U+2069, which are the recommended fix.
- The invisible marks LRM, RLM and ALM — those belong to BD-UNI-004.
- Escaped forms such as `&#x202E;`, which belong to BD-UNI-002.

### BD-UNI-002 — Override controls spoofing display order

**Severity:** Error · **Confidence:** high · **False-positive risk:** low · **Security-relevant**

An override forces characters into one direction regardless of their own, so what a reader sees is
not what the machine uses. In a filename, a link, or a comment this is the mechanism behind
filename spoofing and the "Trojan Source" class of attacks.

**Problematic:**

```html
<a href="/files/invoice\u202Efdp.exe">invoice\u202Efdp.exe</a>
```

That displays as `invoice.pdf` and downloads an executable.

**Correct:** remove the control. If a reversed display is genuinely wanted, use `<bdo dir="rtl">`,
which puts the intent in the markup where a reviewer can see it.

**How it is detected:** U+202E and U+202D are reported in four positions — inside an attribute
value, inside a link's visible label, inside a comment, or anywhere in a file that uses no balanced
bidi controls of its own. The escaped forms are matched too: `&#x202E;`, `&#8238;` and their U+202D
equivalents anywhere, and CSS `\202e` escapes inside a `<style>` body or a `style` attribute.

This rule is an Error because the risk does not depend on design intent. BD-UNI-001 also reports a
literal override, at Warning, and the two findings cross-reference each other — one names the
deprecated character, the other the position that makes it dangerous.

**Deliberately not reported:**

- The embeddings LRE, RLE and PDF, which cannot spoof: only an override can.
- A *balanced* override in ordinary body text, which is deliberate, scoped use.
- Prose and code samples that merely name the controls, which is why this README writes them as
  `\u202E` rather than as the character itself.

### BD-MIX-002 — Unknown-direction interpolated value not isolated

**Severity:** Warning · **Confidence:** medium · **False-positive risk:** low

A template placeholder sits in page text with nothing isolating it. What gets substituted — a user
name, a city, a product title — may read left-to-right or right-to-left, and the author cannot know
which, so the punctuation beside it moves to the wrong end of the sentence for some users' data and
not others'. This is the defect `<bdi>` was added to HTML for, and it survives review precisely
because it is invisible for whoever wrote the page.

**Problematic:**

```html
<p dir="rtl">أهلاً، {{ userName }}! لديك 3 رسائل.</p>
```

**Correct:**

```html
<p dir="rtl">أهلاً، <bdi>{{ userName }}</bdi>! لديك 3 رسائل.</p>
```

**How it is detected:** seven interpolation syntaxes are matched in text nodes — `{{ … }}`,
`{ … }`, `${ … }`, `%s`, `%(name)s`, `<%= … %>`, `{% … %}` — using the same pattern list that
exempts a templated `dir` attribute under BD-DIR-003. A placeholder counts as isolated when isolate
controls enclose it *at its own offset*, or when its nearest `<bdi>` or `dir`-carrying ancestor is
not also carrying the surrounding sentence. That last condition is the one the specification does
not state and the rule cannot work without: the incorrect example above sits inside a `<p>` that
carries `dir="rtl"`, so a literal reading of "enclosed by an element with an explicit `dir`" would
exempt the rule's own worked example. The wrapper's whole isolation scope is therefore measured,
with nested isolated descendants and every placeholder removed first.

The finding points at the placeholder, not at the element — which needed new infrastructure, because
no parser backend records a position for a *string*.

**Deliberately not reported:**

- Placeholders in attribute values, in comments, and in `<script>` or `<style>` bodies.
- A placeholder wrapped in `<bdi>`, in an element with `dir="ltr"`, `dir="rtl"` or `dir="auto"`, or
  in isolate controls.
- A `<bdo dir="…">`, which does isolate; choosing it where `<bdi>` was meant belongs to BD-MIX-005.

It reports on left-to-right pages too, at `0.40` confidence instead of `0.60`, because an
right-to-left name inside an English sentence is half of the defect. A placeholder named `count`,
`total`, `num`, `qty`, `index` or `id` has its confidence lowered again — never suppressed, since
the tool cannot read the substituted value's type.

The full specification, including each rule's known limitations, is in [DETECTION_RULES.md](docs/DETECTION_RULES.md). That document also specifies the other 18 rules planned for the MVP, across five categories: direction declarations, direction inheritance, mixed-direction text, physical CSS properties, and suspicious Unicode bidi control characters.

## Technology Stack

| Layer | Technology | Status |
|---|---|---|
| Analysis engine | Python 3.11+ | Implemented |
| HTML parsing | BeautifulSoup 4 (`html.parser` backend) | Implemented |
| CSS parsing | tinycss2 | Used by BD-DIR-001 to read in-document `<style>`; the CSS rules are not yet built |
| Command-line interface | `argparse` (standard library) | Implemented |
| Unit and integration tests | pytest | Implemented |
| Linting | Flake8 | Implemented |
| Backend API | FastAPI | Planned |
| Frontend | React + TypeScript | Planned |
| Visual / rendered analysis | Playwright | Planned |

`html.parser` is the default backend because it was the only option that reported reliable line numbers in every test case. `lxml` discards source positions entirely and is excluded from production use. Character classification uses the standard-library `unicodedata` module, so no third-party Unicode dependency is required.

## Project Structure

```
BiDi/
├── docs/                         Specifications and design documents
│   ├── MVP_REQUIREMENTS.md       Scope, requirements, assumptions, limitations
│   ├── DETECTION_RULES.md        All 25 MVP rules, in full
│   ├── TEST_PLAN.md              Testing strategy and test cases
│   ├── ARCHITECTURE.md           Components, data flow, report schemas
│   ├── SPIKE_RESULTS.md          Parser evaluation and measured findings
│   └── EXPERIMENT_BD-DIR-001.md  Measured comparison of six predominance measures
├── src/bidi_checker/             The analysis engine
│   ├── cli.py                    Command-line entry point
│   ├── analyzer.py               Pipeline orchestration
│   ├── loader.py                 File discovery and decoding
│   ├── sourcemap.py              Exact attribute and text positions in the raw source
│   ├── console.py                UTF-8 terminal output
│   ├── context/                  Parsed document, Unicode, language and placeholder analysis
│   ├── model/                    Finding, Location, Report, Severity
│   ├── rules/                    Rule protocol, registry, and the BD-DIR-*, BD-UNI-* and BD-MIX-* rules
│   └── reporting/                Text and JSON reporters
├── tests/                        Test suite
│   └── fixtures/
│       ├── clean/                Correct HTML that must produce no findings
│       └── positive/             HTML that must produce a specific finding
├── test_pages/                   The original hand-written example pages
├── results/                      Output directory for generated reports
├── spike/                        The parser evaluation script
├── pyproject.toml                Project metadata and dependencies
└── requirements-lock.txt         Pinned versions, for reproducible runs
```

## Getting Started

### Requirements

Python 3.11 or newer.

### Installation

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux

pip install -e .
```

For development, including the test tools:

```bash
pip install -e ".[dev]"
```

To reproduce the exact versions this project was verified against:

```bash
pip install -r requirements-lock.txt
```

### Usage

Analyze a file:

```bash
bidi-check test_pages/incorrect.html
```

Output:

```
test_pages/incorrect.html
  3:17  error         BD-DIR-002  Element declares lang="ar" (a right-to-left language) but dir="ltr".
                                  -> Change dir="ltr" to dir="rtl" on the <html> element.
                                     3:7  The conflicting lang="ar" is declared here.

1 error, 0 warnings, 0 suggestions, 0 for visual review
Limitations: CSS cascade not resolved; JavaScript not executed; rendered output not inspected; columns approximate in malformed markup.
```

Analyze a directory, write a JSON report, and show the source line of each finding:

```bash
bidi-check src/pages --format json --output results/report.json
bidi-check test_pages/incorrect.html --show-snippets
```

### Command-line options

| Option | Purpose |
|---|---|
| `--format text\|json` | Output format. Default: `text`. |
| `--output PATH` | Write the report to a file instead of standard output. |
| `--fail-on LEVEL` | Lowest severity that produces a non-zero exit code; `never` disables this. Default: `error`. |
| `--disable RULE_ID` | Turn off a rule. May be given more than once. |
| `--encoding NAME` | Input encoding. Default: `utf-8`. |
| `--show-snippets` | Include the source line in text output. |
| `--no-limitations` | Omit the trailing limitations line. |
| `--version` | Print the version. |

With no file arguments the tool reads HTML from standard input.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | No finding at or above the failure threshold. |
| `1` | At least one such finding. |
| `2` | The tool could not run — bad arguments or an unreadable input file. |

### JSON output

Each finding is reported with its rule, severity, confidence, exact location, related locations, evidence, and a link into the rule documentation. Abridged, with the longer fields left out:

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

Arabic and Hebrew are written as real UTF-8 characters rather than escape sequences. The complete schema is documented in [ARCHITECTURE.md](docs/ARCHITECTURE.md).

The `selector` names the element itself, not just its shape. Each step counts only preceding siblings with the same tag name, as CSS `:nth-of-type()` does, so four identical `<li>` rows are reported as `li:nth-of-type(1)` through `li:nth-of-type(4)`. An earlier version located each element with BeautifulSoup's markup-based equality, so identical rows (a templated list, typically) all reported `li:nth-of-type(1)`. Their line and column were still right, but the selector could not tell them apart. Positions are now matched by object identity, and `tests/test_selector_positions.py` checks every produced selector by running it back through a CSS engine and requiring that it select exactly the element it was made for.

## Running Tests

```bash
pytest
```

The suite currently reports **1,224 passing tests and 1 documented expected failure**. The expected failure records a real limitation of an optional parser backend, which miscounts the first line when the file begins with a byte-order mark; it is marked strictly, so it will be reported if that behaviour ever changes.

Linting:

```bash
flake8 src tests spike
```

Tests cover character classification, language-direction resolution, source positions, the detection rule, both report formats, the command-line interface, and the consistency between the code and the documentation. Two corpora are used: HTML that must produce a specific finding, and correct HTML that must produce none. The second is the more important of the two — a linter that cries wolf is worse than no linter.

## Development Roadmap

**Phase 1 — Analysis engine (in progress)**

- [x] MVP requirements, detection rules, test plan, and architecture documented
- [x] Parser evaluation and source-position prototype
- [x] First end-to-end detection rule, from file to report
- [x] The direction-declaration rules BD-DIR-001 and BD-DIR-003
- [x] The Unicode-control rules BD-UNI-001 and BD-UNI-002, over a shared raw-source scanner
- [x] BD-DIR-004, closing the gap BD-DIR-001 deliberately left
- [x] BD-MIX-002, the first mixed-content rule, over a placeholder locator for text nodes
- [ ] The remaining 18 documented detection rules, starting with BD-INH-002 and BD-MIX-001
- [ ] CSS analysis, including physical-property rules

**Phase 2 — Web application**

- [ ] FastAPI service wrapping the analysis engine
- [ ] React + TypeScript interface with source highlighting
- [ ] Paste, upload, and inline editing of HTML and CSS

**Phase 3 — Visual analysis**

- [ ] Rendered-page inspection with Playwright
- [ ] Detection of issues that are only visible after layout

**Possible future extensions**

- Tailwind CSS utility-class analysis
- A comparative study of directionality issues in AI-generated interfaces

## Current Limitations

These are stated openly rather than discovered later:

- **Seven rules are implemented.** The other 18 are specified in the documentation but not yet in the code. The gap this list used to describe — markup declaring its direction on `<body>` rather than `<html>` producing no finding at all — is now closed by BD-DIR-004. One related gap remains open by decision: `dir="auto"` below the root has the same root-level defect and is not reported, because `auto` makes no directional claim of its own.
- **The CSS cascade is not resolved.** A `direction` property in a stylesheet is not yet traced to the elements it affects, and stylesheets referenced by `<link>` are not loaded. BD-DIR-001 reads a page's own `<style>` elements so that it does not report a direction that *is* declared, but a page declaring its direction only in an external stylesheet is still reported.
- **BD-DIR-001 decides "predominantly right-to-left" by counting characters**, which weighs each language by the room its text takes rather than by how much of the page it writes. It fails both ways: an Arabic page full of Latin brand names is missed, and a short English page full of Arabic names is wrongly reported. A measure counting *text runs* scored better on a 30-page experimental corpus but **has not been adopted** — see [EXPERIMENT_BD-DIR-001.md](docs/EXPERIMENT_BD-DIR-001.md), which also states why 30 pages are not enough to justify the change.
- **JavaScript is not executed.** Direction set at runtime is invisible to the tool.
- **The rendered page is not inspected.** Problems that only appear after layout cannot be detected yet; that is the purpose of Phase 3.
- **Column numbers are approximate in malformed markup.** Positions are recovered from the raw source, so badly broken HTML can shift them.
- **The language tables are finite**, but they now fail safely. A language in neither table resolves to "undetermined" and produces no finding, so an omission costs a *missed* detection rather than a *wrong* error. Both tables are the natural extension point.
- **Caret alignment is wrong on RTL lines.** In text output, the `^^^` marker is positioned by character count, which is arithmetically correct but does not line up visually under right-to-left glyphs. Snippets are therefore off by default, and the planned web interface will highlight by offset instead.

## Documentation

| Document | Contents |
|---|---|
| [MVP_REQUIREMENTS.md](docs/MVP_REQUIREMENTS.md) | Problem statement, target users, functional and non-functional requirements, explicit exclusions, assumptions, limitations |
| [DETECTION_RULES.md](docs/DETECTION_RULES.md) | All 25 MVP rules — detection logic, examples, severity, and known false-positive risks |
| [TEST_PLAN.md](docs/TEST_PLAN.md) | Testing strategy, character and direction test cases, corpora, coverage targets |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Component design, data flow, JSON report schema, phasing, risk register |
| [SPIKE_RESULTS.md](docs/SPIKE_RESULTS.md) | Measured parser comparison and the technical findings behind the design decisions |
| [EXPERIMENT_BD-DIR-001.md](docs/EXPERIMENT_BD-DIR-001.md) | Measured comparison of six ways to decide whether a page is predominantly right-to-left; a recommendation, not an adopted change |

---

This project is developed as part of academic research into bidirectional text handling in web interfaces.
