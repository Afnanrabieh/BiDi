# BiDi UI Checker

**Detecting Bidirectional (BiDi), RTL, and LTR issues in web interfaces.**

BiDi UI Checker is an academic software project that aims to help developers identify and understand text-direction and bidirectional layout issues in web interfaces.

The tool analyzes HTML and CSS source code to detect potential problems involving Right-to-Left (RTL), Left-to-Right (LTR), and bidirectional text. It provides structured findings that explain the detected issue, its location, and a suggested correction.

The project particularly focuses on multilingual interfaces containing Arabic, Hebrew, English, and mixed-direction content, including interfaces generated with AI tools.

> **Project status:** MVP development in progress. The Python analysis engine and its first end-to-end detection rule have been implemented. The final React + TypeScript + FastAPI web application is planned but not yet implemented.

---

## Table of Contents

- [The Problem](#the-problem)
- [Project Goals](#project-goals)
- [Current Features](#current-features)
- [How It Works](#how-it-works)
- [Implemented Detection Rule](#implemented-detection-rule)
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

What is documented but not yet implemented: 24 further detection rules, CSS cascade analysis, and the web interface. See [Development Roadmap](#development-roadmap).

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

## Implemented Detection Rule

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

The full specification, including its known limitations, is in [DETECTION_RULES.md](docs/DETECTION_RULES.md). That document also specifies the other 24 rules planned for the MVP, across five categories: direction declarations, direction inheritance, mixed-direction text, physical CSS properties, and suspicious Unicode bidi control characters.

## Technology Stack

| Layer | Technology | Status |
|---|---|---|
| Analysis engine | Python 3.11+ | Implemented |
| HTML parsing | BeautifulSoup 4 (`html.parser` backend) | Implemented |
| CSS parsing | tinycss2 | Verified, not yet used by a rule |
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
│   └── SPIKE_RESULTS.md          Parser evaluation and measured findings
├── src/bidi_checker/             The analysis engine
│   ├── cli.py                    Command-line entry point
│   ├── analyzer.py               Pipeline orchestration
│   ├── loader.py                 File discovery and decoding
│   ├── sourcemap.py              Exact attribute positions in the raw source
│   ├── console.py                UTF-8 terminal output
│   ├── context/                  Parsed document, Unicode and language analysis
│   ├── model/                    Finding, Location, Report, Severity
│   ├── rules/                    Rule protocol, registry, and BD-DIR-002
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

## Running Tests

```bash
pytest
```

The suite currently reports **324 passing tests and 1 documented expected failure**. The expected failure records a real limitation of an optional parser backend, which miscounts the first line when the file begins with a byte-order mark; it is marked strictly, so it will be reported if that behaviour ever changes.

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
- [ ] The remaining 24 documented detection rules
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

- **One rule is implemented.** The other 24 are specified in the documentation but not yet in the code.
- **The CSS cascade is not resolved.** A `direction` property in a stylesheet is not yet traced to the elements it affects.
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

---

This project is developed as part of academic research into bidirectional text handling in web interfaces.
