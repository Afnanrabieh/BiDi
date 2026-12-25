# BiDi UI Checker — Architecture

| Field | Value |
|---|---|
| Document | Proposed system architecture and data flow |
| Version | 0.1 (draft) |
| Date | 2026-12-19 |
| Status | Proposed. Sections 4.2–4.3 are **verified** by the Phase 1 spike — see [SPIKE_RESULTS.md](SPIKE_RESULTS.md) |
| Audience | Project supervisor / examiner, and whoever implements the system |

Companion documents: [MVP_REQUIREMENTS.md](MVP_REQUIREMENTS.md),
[DETECTION_RULES.md](DETECTION_RULES.md), [TEST_PLAN.md](TEST_PLAN.md),
[SPIKE_RESULTS.md](SPIKE_RESULTS.md).

---

## 1. Architectural goals

| # | Goal | Consequence for the design |
|---|---|---|
| G1 | The analysis logic must be usable without a web stack | The core is a plain Python package with no framework dependency; the API and UI are clients of it |
| G2 | Rules must be addable without touching the engine | Rules are registered objects over a shared, read-only analysis context |
| G3 | Findings must survive a change of front end | One canonical, versioned finding schema; every output format is a projection of it |
| G4 | Rendered (browser) analysis must be addable later without redesign | The finding model carries an `evidence` field able to hold rendered observations from day one |
| G5 | The tool must be reproducible for research use | Pinned dependencies; rule-set version and limitations recorded in every report |

---

## 2. Component overview

```
                      ┌──────────────────────────────────────────┐
                      │  Clients (separate deliverables)         │
                      │                                          │
                      │   CLI  (Phase 1)                         │
                      │   HTTP API — FastAPI  (Phase 2)          │
                      │   Web UI — React + TS  (Phase 2)         │
                      └───────────────────┬──────────────────────┘
                                          │  calls  analyze(sources, config)
                                          │  gets   Report
┌─────────────────────────────────────────▼──────────────────────────────────────┐
│  bidi_checker  —  analysis core (pure Python, no web dependency)               │
│                                                                                │
│  ┌────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐       │
│  │  Loader    │──▶│  Parsers     │──▶│  Context     │──▶│  Rule Engine │       │
│  │            │   │              │   │  Builder     │   │              │       │
│  │ read files │   │ HTML → tree  │   │ direction    │   │ run enabled  │       │
│  │ decode     │   │ CSS  → rules │   │ chain, text  │   │ rules, collect│      │
│  │ discover   │   │ raw text kept│   │ runs, bidi   │   │ findings      │      │
│  │ stylesheets│   │ for offsets  │   │ classes      │   │               │      │
│  └────────────┘   └──────────────┘   └──────────────┘   └───────┬──────┘       │
│                                                                 │              │
│                              ┌──────────────────────────────────▼───────────┐  │
│                              │  Rule registry                               │  │
│                              │  DIR · INH · MIX · CSS · UNI                  │  │
│                              └──────────────────────────────────┬───────────┘  │
│                                                                 │              │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────┐ ┌───────▼──────┐       │
│  │  Reporters   │◀──│  Report      │◀──│  Dedupe /    │◀│  Findings    │       │
│  │  json · text │   │  assembly    │   │  severity    │ │              │       │
│  └──────────────┘   └──────────────┘   │  override    │ └──────────────┘       │
│                                        └──────────────┘                        │
│                                                                                │
│  ┌──────────────────────────────────────────────────────────────────────────┐  │
│  │  Phase 3 — Renderer probe (Playwright): loads the page, reads computed    │  │
│  │  direction / unicode-bidi and box geometry, attaches rendered evidence    │  │
│  │  to existing findings and raises confidence. Additive, not a rewrite.     │  │
│  └──────────────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────────────┘
```

### Component responsibilities

| Component | Responsibility | Explicitly not responsible for |
|---|---|---|
| **Loader** | Resolve paths, read bytes, decode text, discover local stylesheets referenced by `<link>`, record unresolved references | Network access (FR-08), parsing |
| **Parsers** | HTML → element tree with source positions; CSS → declaration list with source positions; keep raw text alongside for offset recovery | Interpreting meaning |
| **Context Builder** | Compute the `dir` chain per element, collect CSS `direction`/`unicode-bidi` declarations, segment text into bidi runs, classify characters | Deciding whether anything is wrong |
| **Rule Engine** | Run enabled rules over the context, isolate rule failures, collect findings | Rule logic itself |
| **Rules** | One concern each; read the context, emit findings with severity, confidence, location, and suggestion | Reading files, formatting output |
| **Reporters** | Project the canonical report into JSON or text | Analysis, filtering |
| **CLI** | Argument parsing, config loading, exit codes, console encoding | Analysis |
| **HTTP API** (Phase 2) | Expose the core over HTTP, validate requests, enforce size limits | Analysis, rule logic |
| **Web UI** (Phase 2) | Upload/paste, render findings against highlighted source, filter by severity and rule | Analysis of any kind |
| **Renderer probe** (Phase 3) | Load a page in a real browser, read computed styles and geometry, produce rendered evidence | Replacing static rules |

---

## 3. Phasing, and why the CLI comes first

The requested stack is React + TypeScript over Python + FastAPI. **The stack is appropriate.** The
recommendation is to change the *order* in which it is built, not the choice.

Building the API and UI before the analysis core carries real risk for this project: the interesting,
difficult, and assessable work is the rule logic, and a UI consumes development time without
advancing it. A thin CLI over the core gives the same end-to-end loop with a fraction of the
surface, and it is what makes the test strategy in [TEST_PLAN.md](TEST_PLAN.md) practical — golden-file
tests over a corpus need a command, not a browser.

| Phase | Deliverable | Rationale |
|---|---|---|
| **1 (MVP)** | `bidi_checker` core + `bidi-check` CLI + JSON/text reporters + pytest suite | Smallest end-to-end system; all rule work lands here; fully testable |
| **2** | FastAPI wrapper (`POST /analyze`), React + TypeScript UI | Demonstrability; the API is a thin adapter because the core already returns a serialisable report |
| **3** | Playwright renderer probe; rendered-evidence rules (BD-VIS-*) | The genuinely novel extension — the static tool's findings become checkable |

If a visible UI is needed earlier for assessment, the cheapest route is to keep Phase 1 as-is and
render the JSON report in a single static HTML page — no backend, no build step — rather than pulling
the whole Phase 2 stack forward.

---

## 4. Technology assessment

### 4.1 The proposed stack, component by component

| Component | Proposed | Assessment |
|---|---|---|
| Analysis language | **Python** | **Correct.** `unicodedata` in the standard library provides exactly the primitive these rules need: `unicodedata.bidirectional(ch)` returns the Unicode bidi class. Verified in this workspace on Python 3.14.4 against Unicode 16.0.0 — `ا` → `AL`, `א` → `R`, `A` → `L`, `5` → `EN`, `٠` → `AN`, `.` → `CS`. This removes any need to hand-maintain script ranges, which is where naive implementations go wrong. |
| HTML parsing | **BeautifulSoup** | **Appropriate, with a parser-backend caveat.** See §4.2. |
| CSS parsing | **tinycss2** | **Appropriate.** Small, spec-aligned, tokeniser-level, and its nodes expose `source_line` / `source_column`, which is what finding locations need. A full cascade engine would be overkill for the MVP, which explicitly does not resolve the cascade (X4). |
| Backend | **FastAPI** | **Appropriate for Phase 2.** Pydantic models for the report schema are a genuine fit for G3: the finding schema becomes one definition serving validation, OpenAPI, and the TypeScript types the UI consumes. Deferring it to Phase 2 is the only change recommended. |
| Frontend | **React + TypeScript** | **Appropriate for Phase 2**, and TypeScript is worth it specifically because the finding schema is the contract between the two halves — generate the types from the OpenAPI schema rather than hand-writing them. A small page showing a source pane with highlighted findings needs no state-management library. |
| Backend tests | **pytest** | **Correct.** Parametrised fixtures over the rule corpus are the natural shape of this test suite. |
| Browser validation | **Playwright** | **Correct, and well placed in Phase 3.** It is the only practical way to answer "does this page actually look wrong", via computed `direction`/`unicode-bidi` and element geometry. |

### 4.2 The one substantive technical caveat: source positions

Findings are only useful if they point at a line. This constrains the parser choice, and the
constraint is easy to miss:

- `BeautifulSoup` exposes `Tag.sourceline` and `Tag.sourcepos` with the **`html.parser`** and
  **`html5lib`** backends, but **not** with `lxml`. Choosing `lxml` for speed would silently cost every
  finding its location.
- Even with a supporting backend, positions are **per element**, not per attribute. BD-DIR-002 wants to
  point at the `dir` attribute specifically, and BD-UNI-002 wants a column inside an attribute value.
- BeautifulSoup normalises and repairs markup, so an element's serialised form does not necessarily
  match the bytes in the file, and offsets cannot be recovered from the tree alone.

**Recommendation.** Keep the raw decoded source text alongside the parsed tree for every file, and
give the core a small `SourceMap` helper that, given an element's `sourceline` and an attribute name,
locates the attribute within that line's raw text to produce a column. Rules ask the `SourceMap` for
locations rather than reading parser internals. Default to `html.parser` (no extra dependency, fully
error-tolerant); treat `html5lib` as an option where exact spec-conformant tree construction matters.

**Verified by the spike.** All of the above was measured against beautifulsoup4 4.15.0, tinycss2
1.5.1 and lxml 6.2.1; see [SPIKE_RESULTS.md §2–§4](SPIKE_RESULTS.md). The spike confirmed the lxml
limitation and found three things this section did not anticipate:

1. **`sourcepos` means different things per backend** — `html.parser` reports the offset of the
   tag's opening `<`, `html5lib` the offset of its closing `>`. `SourceMap` therefore reads
   `sourceline` only and never `sourcepos`.
2. **html5lib miscounts the first line when a UTF-8 BOM is present**, reporting line 2 for an element
   on line 3. `html.parser` is unaffected — a second reason it is the default.
3. **Re-serialising a CSS at-rule resets its positions.** Declarations inside a `@media` block keep
   their true file positions only if the at-rule's token list is passed directly to
   `parse_rule_list`; serialising and re-parsing yields plausible but wrong line numbers.

`html.parser` is the confirmed default backend. `html5lib` remains an optional extra; `lxml` is
excluded from production use.

### 4.3 A second caveat, verified in this workspace

The default console encoding here is **`cp1252`**, which cannot represent Arabic or Hebrew. Printing an
Arabic snippet to stdout raises `UnicodeEncodeError` — reproduced in this workspace. The CLI must
therefore configure its output stream explicitly (`reconfigure(encoding="utf-8", errors="replace")`
or equivalent) and fall back to an escaped representation rather than crashing. This is FR-25, and it
is the kind of defect that would otherwise appear only on the examiner's machine.

**Implemented and verified** in `src/bidi_checker/console.py` (`configure_stdio`, `safe_text`), with
15 tests covering the cp1252 reproduction, the fix, the escaping fallback, and RTL round-tripping
through the JSON report.

### 4.4 Dependencies (not to be installed yet)

| Package | Phase | Purpose |
|---|---|---|
| `beautifulsoup4` | 1 | HTML parsing |
| `tinycss2` | 1 | CSS parsing |
| `pytest`, `pytest-cov` | 1 | Tests |
| `html5lib` | 1 (optional) | Alternative parser backend |
| `fastapi`, `uvicorn`, `pydantic` | 2 | HTTP API |
| `playwright` | 3 | Rendered analysis |

No framework for the rule engine, no CSS cascade library, no linter framework. Standard library
`unicodedata`, `re`, `dataclasses`, `json`, `tomllib`, and `argparse` cover the rest.

---

## 5. Input and analysis workflow

### 5.1 Supported inputs (MVP)

| Input | Supported | Notes |
|---|---|---|
| `.html` / `.htm` file | Yes | Primary case. Includes `<style>` blocks and inline `style` attributes |
| `.css` file | Yes | CSS-only rules (BD-CSS-*, BD-INH-004) |
| Directory | Yes | Recursive, honouring ignore patterns |
| HTML string on stdin | Yes | For editor and API integration |
| `<link rel="stylesheet">` → local file | Yes | Resolved relative to the HTML file; unresolved links become report metadata, not findings |
| `<link>` → remote URL | No | Offline by design (FR-08); recorded as an unresolved reference |
| `.scss`, `.less`, CSS-in-JS | No | Compile first (X5) |
| `.jsx`, `.tsx`, `.vue` | No | Needs JS execution (X3) |
| Live URL | No | Phase 3 with Playwright |

### 5.2 Workflow

```
1. Resolve targets        paths → file list, filtered by extension and ignore patterns
2. Load and decode        bytes → text (UTF-8 default); decoding failure → clean error, no crash
3. Parse
     HTML                 → element tree (+ sourceline/sourcepos) + raw text + SourceMap
     CSS                  → declarations (+ source_line/source_column), from <style>,
                            style="", and linked local files
4. Build context
     a. direction chain    per element: dir attribute, nearest directed ancestor, resolved base
     b. CSS direction      selector → direction / unicode-bidi declarations (unresolved cascade)
     c. text runs          per text node: segmentation by Unicode bidi class
     d. document signals   has RTL content? has dir="rtl"? has RTL-scoped CSS selectors?
5. Run rules              each enabled rule reads the context, emits findings;
                          an exception in one rule is recorded as a diagnostic and does not abort
6. Post-process           dedupe (FR-17), apply config severity overrides, apply suppressions,
                          group high-volume Suggestion rules
7. Report                 assemble canonical Report → json and/or text reporter
8. Exit                   exit code from the highest severity present vs the configured threshold
```

Step 4 is the part worth getting right: every rule reads the same prepared context, so direction
resolution and bidi-class segmentation are implemented and tested **once** rather than
re-implemented per rule. That is the main structural decision in this design.

---

## 6. Output format

### 6.1 Finding structure

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string | Yes | Stable per-finding identifier (`rule + location` hash); lets reports be diffed between runs |
| `ruleId` | string | Yes | e.g. `BD-DIR-002` |
| `category` | string | Yes | `direction-declaration` \| `direction-inheritance` \| `mixed-content` \| `physical-css` \| `unicode-controls` |
| `severity` | string | Yes | `error` \| `warning` \| `suggestion` \| `visual-review` |
| `confidence` | number | Yes | `0.0–1.0` |
| `falsePositiveRisk` | string | Yes | `low` \| `medium` \| `high` |
| `message` | string | Yes | What is wrong, in one sentence |
| `explanation` | string | No | Why it matters — the U1 audience depends on this |
| `suggestion` | string | No | Concrete fix |
| `location` | object | Yes | `file`, `line`, and optionally `column`, `endLine`, `endColumn` |
| `element` | object | No | `tag`, `selector` (CSS path), `attribute` |
| `snippet` | string | No | Source excerpt, with the offending span marked |
| `evidence` | object | No | Rule-specific data; the extension point for Phase 3 rendered observations (G4) |
| `relatedLocations` | array | No | Secondary locations, e.g. the conflicting CSS declaration for BD-INH-001 |
| `docsAnchor` | string | No | Anchor into `DETECTION_RULES.md` |

### 6.2 Report structure

```
Report
├── schemaVersion        string   — consumers check this before reading
├── tool                 { name, version, ruleSetVersion }
├── generatedAt          ISO-8601 timestamp
├── target               { inputs[], analyzedFiles[], unresolvedReferences[] }
├── configuration        { disabledRules[], severityOverrides{}, strict }
├── summary              { counts by severity, total, byRule{}, byCategory{} }
├── findings             Finding[]
├── limitations          string[]  — which documented limitations applied to this run
└── diagnostics          Diagnostic[] — parse warnings, rule failures, skipped files
```

`limitations` is not decoration. A report that does not say "the CSS cascade was not resolved" and
"JavaScript-rendered content was not analysed" invites the reader to over-trust it. Reproducing the
applicable limitations in every report is a requirement (FR-23), not a nicety.

### 6.3 JSON example

Produced by analysing the two files already in this repository, `test_pages/incorrect.html` and a
hypothetical `styles.css`. The position of the `BD-DIR-002` finding is **measured**, not illustrative:
the spike's `SourceMap` locates `dir="ltr"` at line 3, columns 17–25, and that value is asserted by
`tests/test_sourcemap.py`. The whole `BD-DIR-002` finding below is the tool's **actual output** as of
the Phase 1 vertical slice, reproducible with
`bidi-check test_pages/incorrect.html --format json`; only its `id` varies with the file path.
Positions attributed to the hypothetical `styles.css` remain illustrative.

```json
{
  "schemaVersion": "1.0",
  "tool": { "name": "bidi-ui-checker", "version": "0.1.0", "ruleSetVersion": "0.1" },
  "generatedAt": "2026-12-19T10:24:31Z",
  "target": {
    "inputs": ["test_pages/incorrect.html"],
    "analyzedFiles": ["test_pages/incorrect.html"],
    "unresolvedReferences": []
  },
  "configuration": {
    "disabledRules": ["BD-MIX-003", "BD-CSS-007"],
    "severityOverrides": {},
    "strict": false
  },
  "summary": {
    "total": 4,
    "error": 1,
    "warning": 1,
    "suggestion": 1,
    "visualReview": 1,
    "byRule": {
      "BD-DIR-002": 1,
      "BD-MIX-004": 1,
      "BD-CSS-001": 1,
      "BD-INH-004": 1
    },
    "byCategory": {
      "direction-declaration": 1,
      "mixed-content": 1,
      "physical-css": 1,
      "direction-inheritance": 1
    }
  },
  "findings": [
    {
      "id": "f1a9c2e7",
      "ruleId": "BD-DIR-002",
      "category": "direction-declaration",
      "severity": "error",
      "confidence": 0.95,
      "falsePositiveRisk": "low",
      "message": "Element declares lang=\"ar\" (a right-to-left language) but dir=\"ltr\".",
      "explanation": "Arabic is written right-to-left. With dir=\"ltr\" the base direction is left-to-right, so paragraphs align to the left edge and punctuation at the ends of sentences resolves against the wrong base direction.",
      "suggestion": "Change dir=\"ltr\" to dir=\"rtl\" on the <html> element.",
      "location": { "file": "test_pages/incorrect.html", "line": 3, "column": 17, "endColumn": 25 },
      "element": { "tag": "html", "selector": "html", "attribute": "dir" },
      "snippet": "<html lang=\"ar\" dir=\"ltr\">\n                ^^^^^^^^^",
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
    },
    {
      "id": "b7e4d110",
      "ruleId": "BD-MIX-004",
      "category": "mixed-content",
      "severity": "warning",
      "confidence": 0.7,
      "falsePositiveRisk": "medium",
      "message": "Email address in right-to-left context is not isolated.",
      "explanation": "An email address contains neutral characters (@ and .) whose display order is resolved against the surrounding base direction, so its segments can appear reordered inside an RTL paragraph.",
      "suggestion": "Wrap the address in <bdi dir=\"ltr\">…</bdi>.",
      "location": { "file": "test_pages/incorrect.html", "line": 14, "column": 28, "endColumn": 47 },
      "element": { "tag": "p", "selector": "body > p:nth-of-type(1)" },
      "snippet": "<p>راسلنا على support@example.com</p>",
      "evidence": { "matchedPattern": "email", "matchedText": "support@example.com", "baseDirection": "rtl" },
      "relatedLocations": [],
      "docsAnchor": "DETECTION_RULES.md#bd-mix-004"
    },
    {
      "id": "c0582aa4",
      "ruleId": "BD-INH-004",
      "category": "direction-inheritance",
      "severity": "visual-review",
      "confidence": 0.9,
      "falsePositiveRisk": "low",
      "message": "unicode-bidi: bidi-override forces character order regardless of inherent direction.",
      "explanation": "bidi-override is correct only when raw character order must be shown deliberately. Applied to ordinary or user-supplied content it visibly reverses text. Isolation (unicode-bidi: isolate, or <bdi>) is usually what was intended.",
      "suggestion": "Review the rendered output. If the goal was to stop this element affecting the order of surrounding text, use unicode-bidi: isolate.",
      "location": { "file": "styles.css", "line": 42, "column": 3 },
      "element": { "selector": ".user-name" },
      "snippet": ".user-name { unicode-bidi: bidi-override; }",
      "evidence": { "declaredValue": "bidi-override" },
      "relatedLocations": [],
      "docsAnchor": "DETECTION_RULES.md#bd-inh-004"
    },
    {
      "id": "9d31f6b0",
      "ruleId": "BD-CSS-001",
      "category": "physical-css",
      "severity": "suggestion",
      "confidence": 0.45,
      "falsePositiveRisk": "high",
      "message": "11 physical inline-axis spacing declarations will not mirror in right-to-left layout.",
      "explanation": "margin-left / margin-right / padding-left / padding-right are defined relative to the screen rather than to text flow, so spacing they create appears on the wrong side under dir=\"rtl\". Some of these may be intentional.",
      "suggestion": "Where the spacing should follow reading direction, replace with margin-inline-start / -end and padding-inline-start / -end.",
      "location": { "file": "styles.css", "line": 8, "column": 3 },
      "element": { "selector": ".avatar" },
      "snippet": ".avatar { margin-right: 12px; }",
      "evidence": {
        "grouped": true,
        "occurrenceCount": 11,
        "hasRtlScopedSelectors": false,
        "occurrences": [
          { "file": "styles.css", "line": 8,  "property": "margin-right",  "selector": ".avatar" },
          { "file": "styles.css", "line": 15, "property": "padding-left",  "selector": ".list-item" },
          { "file": "styles.css", "line": 23, "property": "margin-left",   "selector": ".badge" }
        ]
      },
      "relatedLocations": [],
      "docsAnchor": "DETECTION_RULES.md#bd-css-001"
    }
  ],
  "limitations": [
    "The CSS cascade, specificity, and media queries were not resolved; CSS findings report declarations, not computed styles.",
    "JavaScript was not executed; content rendered at runtime was not analysed.",
    "Rendered output was not inspected; findings are static risk signals, not confirmed visual defects.",
    "Attribute-level columns are derived from raw source text and may be approximate in malformed markup."
  ],
  "diagnostics": [
    {
      "level": "info",
      "message": "Rule BD-MIX-003 is disabled by default; enable with --strict.",
      "file": null
    }
  ]
}
```

Note the shape of the `BD-CSS-001` finding: one grouped finding carrying 11 occurrences rather than
11 top-level findings. High-volume, high-false-positive rules must not dominate a report by count, or
the single Error that matters is lost in the noise. This is the reporting half of the severity
discipline argued in [DETECTION_RULES.md §1](DETECTION_RULES.md).

### 6.4 Text output

```
test_pages/incorrect.html
  3:17  error         BD-DIR-002  lang="ar" is a right-to-left language but dir="ltr"
                                  → change dir="ltr" to dir="rtl"
 14:28  warning       BD-MIX-004  email address in RTL context is not isolated
                                  → wrap in <bdi dir="ltr">…</bdi>

styles.css
 42:3   visual review BD-INH-004  unicode-bidi: bidi-override forces character order
  8:3   suggestion    BD-CSS-001  11 physical inline-axis spacing declarations (see --verbose)

1 error, 1 warning, 1 suggestion, 1 for visual review
Limitations: CSS cascade not resolved; JavaScript not executed; rendered output not inspected.
```

---

## 7. Proposed repository layout

Items marked ✅ exist after the Phase 1 spike; the rest are still to be created.

```
BiDi/
├── README.md                       ✅
├── pyproject.toml                  ✅
├── requirements-lock.txt           ✅
├── docs/                           ✅
├── spike/run_spike.py              ✅ spike evidence script
├── src/bidi_checker/
│   ├── __init__.py                 ✅
│   ├── sourcemap.py                ✅ attribute-level positions, find_text
│   ├── console.py                  ✅ UTF-8 output (FR-25)
│   ├── cli.py                      ✅
│   ├── loader.py                   ✅
│   ├── analyzer.py                 ✅ orchestration
│   ├── suppression.py              ✅ in-source suppression (FR-32)
│   ├── parsing/      html.py  css.py        (folded into context/ for now)
│   ├── context/      analysis.py              ✅
│   │                 language.py              ✅ lang -> direction
│   │                 unicode_bidi.py          ✅ bidi-class classification
│   │                 inline_css.py            ✅ CSS direction on html/:root/body
│   │                 templating.py            ✅ template interpolation syntaxes
│   │                 control_scan.py          ✅ bidi controls + markup regions
│   │                 direction.py             ✅ declaration placement + text share
│   │                 interpolation.py         ✅ placeholder locating + merging
│   │                 text_runs.py
│   ├── rules/        base.py                  ✅ rule protocol
│   │                 registry.py              ✅
│   │                 direction.py             ✅ BD-DIR-001, 002, 003, 004
│   │                 unicode_controls.py      ✅ BD-UNI-001, 002
│   │                 mixed.py                 ✅ BD-MIX-002
│   │                 inheritance.py
│   │                 physical_css.py
│   ├── model/        finding.py  report.py  severity.py   ✅
│   └── reporting/    json_report.py  text_report.py       ✅
├── tests/                          ✅ 1224 passing, 1 strict xfail
│   ├── conftest.py                 ✅
│   ├── test_parser_backends.py     ✅
│   ├── test_css_positions.py       ✅
│   ├── test_sourcemap.py           ✅
│   ├── test_console_encoding.py    ✅
│   ├── test_unicode_bidi.py        ✅
│   ├── test_language_direction.py  ✅
│   ├── test_rule_bd_dir_001.py     ✅
│   ├── test_rule_bd_dir_002.py     ✅
│   ├── test_rule_bd_dir_003.py     ✅
│   ├── test_control_scan.py        ✅
│   ├── test_rule_bd_uni_001.py     ✅
│   ├── test_rule_bd_uni_002.py     ✅
│   ├── test_context_direction.py   ✅
│   ├── test_rule_bd_dir_004.py     ✅
│   ├── test_interpolation.py       ✅
│   ├── test_rule_bd_mix_002.py     ✅
│   ├── test_selector_positions.py  ✅
│   ├── test_json_report.py         ✅
│   ├── test_cli.py                 ✅
│   ├── test_suppression.py         ✅
│   ├── test_docs_consistency.py    ✅
│   └── fixtures/clean/  fixtures/positive/   ✅
├── test_pages/                     ✅ exists; becomes integration fixtures
├── results/                        ✅ exists; report output directory
└── checker/checker.py              ✅ exists, empty; see note below
```

Note that `sourcemap.py` sits at the package root rather than under `parsing/`, because it maps raw
text and is used by both the HTML and CSS sides. HTML parsing currently lives in
`context/analysis.py` rather than a separate `parsing/` package: with one parser call and no CSS
rules yet, a dedicated package would be structure without content. It should be split out when the
CSS rules arrive.

**On `context/control_scan.py`, the second lexer.** The Unicode-control rules read raw source
through a small markup lexer of their own rather than through `AnalysisContext.soup`, and that
duplication is deliberate. BD-UNI-001 is specified to scan "the whole file including attribute
values and comments", and BD-UNI-002 fires only in positions — an attribute value, a comment, the
text of an `<a>` — so both need two things BeautifulSoup cannot give: a position for a comment, and
the question "what kind of markup is this offset inside?". BeautifulSoup records `sourceline` on
elements but on no string, so a control inside a comment is unreachable through the tree at any
position at all. The lexer answers the location question and nothing else: it tracks element
nesting only to the depth BD-UNI-002 needs, degrades to plain text on malformed markup rather than
raising (NFR-03), and never becomes the structural authority — `soup` stays that for every other
purpose. BD-UNI-003 and BD-UNI-004 will reuse it, and BD-UNI-003's per-text-node scoping is the
reason the lexer reports regions rather than a flat offset list.

**On `context/interpolation.py`, and why BD-MIX-002 reads both the tree and the lexer.** The rule
needs two things that live on opposite sides of that split: the `dir` and `<bdi>` chain above a
placeholder, which only `soup` knows, and a *position* for a text node, which the tree does not
have at all — BeautifulSoup records `sourceline` on elements and on no string. So the rule walks
`soup` for structure and locates each placeholder by searching the raw source
(`SourceMap.find_text`), checking every candidate offset against the lexer's regions so that an
identical placeholder in a comment, an attribute value or a `<script>` body is never the occurrence
reported. `SourceMap.find_text` is deliberately markup-blind and the filtering sits in
`context/interpolation.py`: keeping them apart is what stops `SourceMap` acquiring a second opinion
about HTML structure, and it needed no change to `Region` or `Occurrence`. The remaining BD-MIX
rules want exactly the same pairing, so the locator is shared infrastructure rather than part of
the rule.

**On `selector_for`, and the cost of naming an element.** Every finding carries a CSS path (FR-14),
built by walking from the element to the root and asking, at each step, which `:nth-of-type` position
the element holds among its same-name siblings. That question was answered per call, by rebuilding
the parent's same-name child list with `find_all(name, recursive=False)` and then locating the
element in it. Both halves are linear in the size of the group, so naming *N* findings in a parent
holding *N* same-name children cost O(N²) — and a parent holding thousands of same-name children is
not a contrived shape, it is what a templated list renders to.

This went unnoticed while every rule reported at most once or twice per document. BD-MIX-002 reports
once per placeholder, which made it visible immediately: on a 500 KB page of 4,700 templated rows,
`cProfile` attributed 35.5 of the run's 37.5 seconds to `selector_for`, 30.2 of them inside
BeautifulSoup's `_find_all`. The same page with the rule disabled took 0.36 seconds, which located
the cost outside the new rule.

The fix is to index the positions of one parent's same-name children **once** and cache the result
against `(id(parent), name)` on the context, alongside the `_same_line_tags` index that already works
this way and is safe for the same reason: the parsed tree is never modified during a run, and every
tag the cache keys stays reachable from `soup`, so no object is freed and no `id` is reused. Naming
*N* findings is now O(N) overall, and the 500 KB page analyses in **1.06 seconds** against NFR-04's
indicative two-second target, down from 5.40. `selector_for` fell from 35.5 s to 0.16 s of profiled
time and is no longer a hotspot; what remains is BD-MIX-002's own linear work.

**The positions are by identity — a correction made after the optimisation.** The original located
the element with `list.index`, which compares by `==`, and BeautifulSoup compares tags
*structurally*. So a row of byte-identical siblings all reported `:nth-of-type(1)`: each child took the
position of the first sibling equal to it. The optimisation kept that defect on purpose, so that a
performance change would not also change output (it grouped equal tags through a signature and
confirmed them with `==`). It was then corrected as a change of its own: `_index_siblings` now
enumerates the group once and records each child's own position against its `id`, which follows CSS
`:nth-of-type()` exactly (one plus the number of preceding element siblings with the same name). The
signature and `==` machinery went with it. The cache, its `(id(parent), name)` key and the single pass
per group are unchanged, so naming stays O(N).

This matters for finding locations, and not only in contrived input. Identical siblings are what a
templated list renders to, and BD-MIX-002 reports once per placeholder: on a page of 4,700 identical
rows, all 4,700 findings carried the *same* selector, which named a shape rather than an element. The
line and column were right, but the selector was the half a report reader or a future web interface
would use to find the element in the DOM. The selector string is display-only: deduplication keys on
rule, file, line and column, so no finding was gained or lost by the fix.

`tests/test_selector_positions.py` now checks the intended behaviour against two oracles, neither of
which shares code with the index. The first is a reference written straight from the CSS definition,
counting preceding same-name siblings per call. The second runs every produced selector through
soupsieve, BeautifulSoup's own CSS engine, and requires that it select exactly one element, the one
it was made for, compared by identity. Run against the old equality-based index, 44 of the module's 74
tests fail.

Measured after the fix (median of nine interleaved runs, old and new index on the same pages and the
same interpreter, Python 3.14.4):

| Page | End-to-end, before | After | `selector_for` over every element, before | After |
|---|---:|---:|---:|---:|
| 2,000 flat placeholders (91 KB) | 0.231 s | 0.216 s | 7.9 ms | 3.5 ms |
| 4,700 flat placeholders (215 KB) | 0.543 s | 0.506 s | 22.6 ms | 8.7 ms |
| 3,000 placeholders in sections of 10 (146 KB) | 0.363 s | 0.352 s | 16.4 ms | 8.5 ms |
| 4,700 identical rows (193 KB) | 0.506 s | 0.500 s | 22.3 ms | 8.4 ms |

The fix is slightly faster, not slower, because hashing each sibling's text and comparing subtrees
are no longer needed. These pages are synthetic and smaller than the 500 KB page measured above, so
their absolute times are not comparable with its 1.06 seconds. Only the before/after pairs are.

**On the existing files.** `checker/checker.py` is empty. Per the approved decision, it is superseded
by `src/bidi_checker/`, which now exists; `results/` is kept as the default `--output` directory.
Nothing has been moved or deleted — the empty `checker/checker.py` is still in place and can be
removed on request.

---

## 8. Data flow for one finding, end to end

Tracing `BD-DIR-002` on the file already in the repository makes the contract between components
concrete:

| Step | Component | Action |
|---|---|---|
| 1 | Loader | Reads `test_pages/incorrect.html`, decodes as UTF-8 |
| 2 | HTML parser | Builds the tree; `<html>` gets `sourceline = 3` |
| 3 | SourceMap | Locates `dir="ltr"` within line 3's raw text → columns 17–25 (measured) |
| 4 | Context builder | Records `lang="ar"`, `dir="ltr"` on the root; resolves base direction `ltr` |
| 5 | `BD-DIR-002` | Looks up `ar` → RTL script; compares against `ltr`; they disagree |
| 6 | Rule | Emits a Finding with severity `error`, confidence `0.95`, location, snippet, suggestion |
| 7 | Post-process | No duplicate, no override, no suppression → kept |
| 8 | Reporter | Projects to JSON (§6.3) and to the text line (§6.4) |
| 9 | CLI | Highest severity is `error` ≥ threshold → exit code 1 |

---

## 9. Extensibility: how Phase 3 attaches without a redesign

The renderer probe is additive by construction (G4):

1. Playwright loads the page and, for each element already named in a finding, reads
   `getComputedStyle().direction`, `.unicodeBidi`, `.textAlign`, and `getBoundingClientRect()`.
2. Those observations are written into the existing `evidence` field.
3. Confidence is adjusted: a `BD-CSS-001` finding whose element is confirmed to sit inside an
   `rtl` subtree with asymmetric spacing is upgraded; one inside an LTR-only region is downgraded or
   dropped.
4. New `BD-VIS-*` rules operate on geometry — horizontal overflow, clipping, elements outside the
   viewport under RTL — and emit findings through the same model.

No change to the schema, the reporters, or the clients. This is the reason for insisting on a single
canonical finding model in Phase 1 even though only one client exists at that point.

---

## 10. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| ~~Source positions unavailable or inaccurate from the chosen parser~~ | High | **Closed by the spike.** `html.parser` reports reliable lines; `SourceMap` supplies attribute columns from raw text. See [SPIKE_RESULTS.md §2](SPIKE_RESULTS.md) |
| Physical-CSS rules produce overwhelming noise | High — the tool gets dismissed | Grouped reporting, Suggestion severity, context-based confidence, rules off by default where appropriate |
| Scope creep into a full CSS cascade engine | High — the project never ships rules | Cascade resolution is explicitly excluded (X4) and stated in every report's limitations |
| Mixed-content rules cannot distinguish real misordering from safe mixing | Medium — moderate precision | Accepted for the MVP; a reference UBA implementation is identified as the highest-value future precision work |
| Phase 2/3 pulled forward at the expense of rule work | Medium — thin contribution | Phasing in §3; the static HTML report-viewer as the cheap alternative |
| ~~Windows console encoding breaks RTL output~~ | Medium | **Closed by the spike.** `console.configure_stdio()` implemented and tested (§4.3) |
| Caret underlines in the terminal reporter do not align visually on RTL lines | Low — cosmetic, text output only | Inherent to marking bidi text in a plain-text column; the Phase 2 web UI highlights by offset instead |
