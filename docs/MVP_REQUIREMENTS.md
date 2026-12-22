# BiDi UI Checker — MVP Requirements

| Field | Value |
|---|---|
| Document | MVP Requirements Specification |
| Version | 0.1 (draft, pending supervisor review) |
| Date | 2026-12-19 |
| Status | Proposed — not approved, not implemented |
| Audience | Project supervisor / examiner, and future contributors to this repository |

> **Scope note.** This document specifies *what* the MVP must do. It deliberately contains no
> implementation. Rule definitions live in [DETECTION_RULES.md](DETECTION_RULES.md), the test
> strategy in [TEST_PLAN.md](TEST_PLAN.md), and the system design in
> [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Problem statement and objective

### 1.1 Context

Bidirectional (BiDi) text support is one of the most frequently mishandled areas of web interface
development. An interface that renders correctly in English can break in Arabic or Hebrew in ways
that are invisible to a developer who does not read those scripts: text aligned to the wrong edge,
punctuation jumping to the wrong end of a sentence, a phone number or URL appearing with its
segments reordered, an icon pointing the wrong way, or a layout whose spacing is mirrored
incorrectly.

AI code-generation tools make this more acute for two reasons:

1. **Volume.** More interface code is produced per unit of developer attention, so less of it is
   reviewed line by line.
2. **Training bias.** The large majority of publicly available HTML/CSS is LTR, so generated code
   tends to reproduce LTR-centric patterns — physical CSS properties, `text-align: left`, hard-coded
   `dir="ltr"` — even when the content language is Arabic or Hebrew.

> **Assumption A1.** The claim that AI-generated interfaces exhibit directionality problems at a
> higher rate than hand-written interfaces is the *motivating hypothesis* of this project. It is
> **not** established by this document and must not be presented as a finding. If the project
> intends to support it, that requires a measured comparison on a labelled corpus, which is listed
> as future work in §6.

### 1.2 Objective

Build a tool that accepts HTML (and its associated CSS) and reports concrete, located, explained
directionality problems, so that a developer who does not read Arabic or Hebrew can still find and
fix them.

### 1.3 Design stance

The tool is a **static advisory analyser**, not a correctness oracle. Three consequences follow, and
they shape every requirement below:

- **Static analysis cannot see rendered output.** It can see that `dir` is missing; it cannot see
  that the result looks wrong. Rules are therefore phrased as *risk signals*, not verdicts.
- **Severity must be honest.** A rule that cannot distinguish a definite bug from a stylistic choice
  must not emit an Error. Over-reporting is the main failure mode of linters in this space, and it
  is the reason developers disable them.
- **Every finding must be actionable.** A finding carries a location, an explanation of *why* it is
  a risk, and a concrete suggested fix — or it is not worth emitting.

---

## 2. Target users

| # | User | Context | What they need from the tool |
|---|---|---|---|
| U1 | **Developer who does not read RTL scripts** (primary) | Ships an Arabic/Hebrew interface generated or assisted by an AI tool; cannot visually validate it | A located list of likely problems in plain English, with a suggested fix for each |
| U2 | **Developer who does read RTL scripts** | Localising or reviewing an interface | A fast triage pass that flags mechanical issues (physical CSS, missing isolation) so review time goes to real design questions |
| U3 | **QA / accessibility reviewer** | Pre-release check | A machine-readable report that can be diffed between builds and attached to a ticket |
| U4 | **Researcher / the author of this project** | Evaluating AI-generated UI quality | Reproducible, rule-tagged output over a corpus of pages, suitable for aggregation |
| U5 | **Educator / student** | Learning BiDi concepts | Explanations and correct/incorrect examples attached to each finding |

U1 is the design target. Where a trade-off arises, resolve it in favour of U1 — clarity and
explanation over terseness and volume.

---

## 3. MVP features

The MVP is the smallest system that delivers end-to-end value: **file in → located, explained,
machine-readable findings out.**

| # | Feature | Included in MVP |
|---|---|---|
| F1 | Parse a standalone HTML file, including `<style>` blocks and inline `style` attributes | Yes |
| F2 | Parse separate `.css` files supplied alongside the HTML | Yes |
| F3 | Run the rule set in [DETECTION_RULES.md](DETECTION_RULES.md) marked *MVP* | Yes |
| F4 | Report each finding with rule ID, severity, message, source location, snippet, and suggested fix | Yes |
| F5 | Emit a JSON report with a documented, versioned schema | Yes |
| F6 | Emit a human-readable text summary to the terminal | Yes |
| F7 | Command-line interface (`bidi-check <path>`) | Yes |
| F8 | Per-rule enable/disable and severity override via a config file | Yes |
| F9 | HTTP API wrapping the analysis core | Phase 2 |
| F10 | Web UI: paste or upload code, see highlighted findings | Phase 2 |
| F11 | Browser-based visual/rendered analysis | Phase 3 |

**MVP = F1–F8.** The deliberate ordering — core library and CLI first, API second, UI third — is
justified in [ARCHITECTURE.md §3](ARCHITECTURE.md).

---

## 4. Functional requirements

Priorities use MoSCoW: **M** = must have for MVP, **S** = should have, **C** = could have,
**W** = won't have this version.

### 4.1 Input

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | Accept a path to a single `.html` / `.htm` file and analyse it. | M |
| FR-02 | Accept a path to a single `.css` file and run CSS-only rules against it. | M |
| FR-03 | Accept a directory path and analyse every supported file beneath it, excluding configured ignore patterns. | S |
| FR-04 | Accept HTML as a string on stdin, for editor and API integration. | S |
| FR-05 | Decode input as UTF-8 by default; honour an explicit `--encoding`; report a clear error, not a crash or mojibake, on a decoding failure. | M |
| FR-06 | Analyse `<style>` elements and inline `style` attributes found inside the HTML. | M |
| FR-07 | Resolve `<link rel="stylesheet">` to local files relative to the HTML file when the referenced file exists; record unresolved references as report metadata, not as findings. | S |
| FR-08 | Never fetch a remote URL during analysis. The MVP is offline and does not make network requests. | M |

### 4.2 Analysis

| ID | Requirement | Priority |
|---|---|---|
| FR-10 | Parse HTML with an error-tolerant parser; malformed HTML must produce findings where possible, never an unhandled exception. | M |
| FR-11 | Determine the effective direction of each element from the `dir` attribute chain and CSS `direction` declarations, and record how it was derived. | M |
| FR-12 | Classify text characters by **Unicode bidirectional class** (`L`, `R`, `AL`, `EN`, `AN`, `ON`, …), not by hard-coded codepoint ranges. | M |
| FR-13 | Apply each enabled rule and produce zero or more findings. A failure inside one rule must not abort the run; record it as a diagnostic and continue. | M |
| FR-14 | Attach to each finding: rule ID, category, severity, message, file, line, and — where the parser supports it — column, element path (CSS selector), and source snippet. | M |
| FR-15 | Attach a confidence value and a false-positive risk level to each finding, reflecting how much context the rule could actually use. | S |
| FR-16 | Perform no CSS cascade resolution, specificity computation, or media-query evaluation in the MVP; state this limitation in the report. | M |
| FR-17 | Deduplicate findings so the same rule firing at the same location is reported once. | S |

### 4.3 Output

| ID | Requirement | Priority |
|---|---|---|
| FR-20 | Emit a JSON report conforming to the schema in [ARCHITECTURE.md §6](ARCHITECTURE.md), carrying an explicit `schemaVersion`. | M |
| FR-21 | Emit a terminal summary: counts by severity, then findings grouped by file and ordered by line. | M |
| FR-22 | Write the report to a path given by `--output`, defaulting to stdout. | M |
| FR-23 | Include in every report the tool version, rule-set version, timestamp, analysed file list, and the known limitations that applied to that run. | M |
| FR-24 | Exit non-zero when findings at or above a configurable threshold severity are present, so the tool can gate CI. | S |
| FR-25 | Render Arabic and Hebrew snippets without corruption on a Windows terminal, or degrade to an escaped form rather than crashing. See §7, L5. | M |
| FR-26 | Emit SARIF or HTML reports. | W |

### 4.4 Configuration

| ID | Requirement | Priority |
|---|---|---|
| FR-30 | Read an optional config file (`bidi-check.toml`) from the working directory. | S |
| FR-31 | Allow any rule to be disabled, and its severity to be overridden, by rule ID. | S |
| FR-32 | Support an in-source suppression comment (`<!-- bidi-check-disable-next-line RULE-ID -->`) so a reviewed false positive can be silenced at its location. **Implemented** (`suppression.py`); a comment naming an unknown rule, or matching no finding, is reported as a diagnostic rather than silently ignored. | C |
| FR-33 | Run with zero configuration using documented defaults. | M |

---

## 5. Non-functional requirements

| ID | Category | Requirement | How it is verified |
|---|---|---|---|
| NFR-01 | Correctness | No rule emits **Error** severity unless its detection logic distinguishes a definite problem from a stylistic choice. Rules that cannot do so emit at most **Warning**. | Rule review in [DETECTION_RULES.md](DETECTION_RULES.md); a negative-case test per rule |
| NFR-02 | Precision | On the curated "correct" corpus ([TEST_PLAN.md §4](TEST_PLAN.md)), the tool emits **zero** Error findings. | Automated test `test_clean_corpus_has_no_errors` |
| NFR-03 | Robustness | No input — malformed, empty, binary, or truncated — causes an unhandled exception. | Fuzz/edge-case suite |
| NFR-04 | Performance | A single page under 500 KB is analysed in under 2 seconds on a typical laptop. | Benchmark test; indicative target, not a hard guarantee |
| NFR-05 | Determinism | The same input produces byte-identical findings (modulo the timestamp field) across runs. | Golden-file snapshot tests |
| NFR-06 | Explainability | Every rule has a documented description, rationale, incorrect example, correct example, and stated limitations. | Documentation completeness test over the rule registry |
| NFR-07 | Portability | Runs on Windows, macOS, and Linux on Python 3.11+. Development targets the Python 3.14.4 present in this workspace. | CI matrix (deferred to Phase 2) |
| NFR-08 | Extensibility | A new rule can be added without modifying the engine: register a rule object, add its documentation entry and its test fixtures. | Demonstrated by adding one rule after the core exists |
| NFR-09 | Privacy | Analysis is local and offline; no analysed content leaves the machine. | FR-08; code review |
| NFR-10 | Maintainability | Rule logic is separated from parsing, from reporting, and from the CLI. | Architecture review |
| NFR-11 | Reproducibility | Pinned dependency versions; rule-set version recorded in every report. | Lockfile; report metadata |
| NFR-12 | Internationalisation of the tool itself | Report messages are English-only in the MVP, but message text is held in the rule registry, not inlined at call sites, so translation is possible later. | Code review |

---

## 6. Explicitly out of scope for the MVP

Excluded, with the reason — each is a candidate for a later phase, not an oversight.

| # | Excluded | Reason |
|---|---|---|
| X1 | **Rendered / visual analysis** (actual glyph order, overflow, clipping, mirrored icons) | Requires a browser engine. Playwright is planned for Phase 3; the MVP's data model is designed so rendered evidence can be attached to findings later. |
| X2 | **Automatic fixing / rewriting of code** | Correct rewriting needs cascade resolution and design intent. The MVP suggests fixes in text only. |
| X3 | **JavaScript execution and client-rendered DOM** | The MVP analyses source HTML, so React/Vue components rendered at runtime are invisible to it. This is a significant and openly stated limitation. |
| X4 | **Full CSS cascade, specificity, and media-query resolution** | Substantial engineering; deferred. Findings are therefore per-declaration, not per-computed-style. |
| X5 | **CSS preprocessors (Sass/Less) and CSS-in-JS** | Compile to CSS first; analyse the output. |
| X6 | **Framework-aware analysis** (Tailwind `ml-4` vs `ms-4`, Bootstrap RTL, MUI) | High practical value and a strong Phase 2 candidate, but it multiplies the rule surface. |
| X7 | **Translation quality, spelling, or terminology** | Different problem domain. |
| X8 | **Font, shaping, and ligature analysis** (e.g. `letter-spacing` breaking Arabic cursive joining) | Needs font metrics and rendering; noted as a strong Phase 3 rule candidate. |
| X9 | **Accessibility auditing beyond directionality** | Use axe-core or similar; do not duplicate it. |
| X10 | **Multi-user accounts, persistence, CI integrations, authentication** | Not needed to demonstrate the core contribution. |
| X11 | **A measured claim that AI-generated UIs are worse than hand-written ones** | Requires a labelled corpus and a comparison study. See Assumption A1. |

---

## 7. Assumptions and limitations

### Assumptions

| ID | Assumption | Risk if wrong |
|---|---|---|
| A1 | AI-generated interfaces contain directionality problems at a rate worth tooling. | The tool still has value for localisation generally; the project's framing would need revision. |
| A2 | Input HTML is self-contained enough that static analysis is meaningful (server-rendered or static pages, not an empty SPA shell). | On SPA shells the tool finds almost nothing — the known limitation X3. |
| A3 | Users want explanation, not only detection. | Verbose output could be judged noisy; mitigated by a quiet mode. |
| A4 | Arabic and Hebrew cover the directionality behaviours the MVP needs to handle. | Persian, Urdu, Divehi, and N'Ko raise additional shaping and digit-form concerns; the bidi-class-based approach in FR-12 generalises, but the test corpus would need extending. |
| A5 | The Unicode bidi class data in the Python standard library (Unicode 16.0.0, verified in this workspace) is sufficient for character classification. | Verified in the workspace; low risk. |

### Known limitations of the approach

| ID | Limitation |
|---|---|
| L1 | Static analysis cannot confirm that a page *looks* wrong, only that it carries a known risk pattern. Some rules therefore carry the severity **Visual Review**: a prompt for a human to look, not a defect claim. |
| L2 | Without cascade resolution (X4), the tool can report that a physical property was declared, but not that it actually applied to a given element. |
| L3 | Physical CSS properties are legitimate in many cases — a chevron that must always point right, a brand logo offset, a direction-independent decoration. Any rule in that category necessarily produces false positives and must be priced accordingly (Suggestion, not Error). |
| L4 | Source positions depend on parser support. `BeautifulSoup` exposes `sourceline`/`sourcepos` with the `html.parser` and `html5lib` backends but not with `lxml`; attribute-level columns may need a secondary raw-text pass. This is a verified constraint on parser choice — see [ARCHITECTURE.md §4.2](ARCHITECTURE.md). |
| L5 | The default Windows console codepage in this workspace is `cp1252`, which cannot encode Arabic or Hebrew; writing RTL snippets to stdout raises `UnicodeEncodeError` unless the output encoding is forced. Verified in this workspace. FR-25 exists because of this. |
| L6 | Invisible characters carry strong bidi classes — U+200F RLM is class `R` and U+061C ALM is class `AL`, both verified here. A naive "this element contains RTL text" check will fire on a page containing only an invisible mark. Rules must exclude the control/mark block from strong-run detection. |

---

## 8. Success criteria for the MVP

The MVP is accepted when all of the following hold:

1. `bidi-check test_pages/incorrect.html` reports the direction mismatch on line 3 with a correct line number, an explanation, and a suggested fix.
2. `bidi-check test_pages/correct.html` reports **zero** Error findings.
3. Every MVP rule has at least one passing positive test and one passing negative test.
4. The JSON report validates against the published schema, and a golden-file test detects any change to it.
5. The four documents in `docs/` are consistent with the implemented behaviour — no rule exists in code that is undocumented, and none is documented but unimplemented without being marked as such.
6. A reader can add a new rule by following `docs/` alone.

---

## 9. Glossary

| Term | Meaning |
|---|---|
| **BiDi** | Bidirectional text: text mixing right-to-left and left-to-right runs. |
| **UBA / UAX #9** | The Unicode Bidirectional Algorithm, which defines how a browser orders such runs for display. |
| **Bidi class** | The per-character Unicode property driving the UBA (`L`, `R`, `AL`, `EN`, `AN`, `ON`, `WS`, …). |
| **Strong character** | One with an inherent direction: class `L`, `R`, or `AL`. |
| **Neutral character** | Punctuation, symbols, whitespace (`ON`, `WS`, `CS`, …) — direction inferred from surroundings. This inference is the source of most visible BiDi bugs. |
| **Isolation** | Marking a run so its direction cannot affect the ordering of neighbouring text (`<bdi>`, `dir="auto"`, `unicode-bidi: isolate`, U+2066–U+2069). |
| **Override** | Forcing character order regardless of inherent direction (`<bdo>`, `unicode-bidi: bidi-override`, U+202D/U+202E). Rarely correct; a security concern. |
| **Logical property** | A CSS property defined relative to text flow (`margin-inline-start`) rather than to the screen (`margin-left`). |
| **Base direction** | The paragraph-level direction against which neutrals and weak characters are resolved. |

---

## 10. Open questions for supervisor review

1. Is the CLI-and-core-first sequencing (F7 before F9/F10) acceptable, or is a visible web UI required earlier for assessment purposes?
2. Should framework-aware analysis (X6, Tailwind in particular) be pulled into scope, given how common Tailwind is in AI-generated UI?
3. Should the project attempt the comparative study in X11, or remain a tool-building project with the hypothesis stated as motivation only?
4. Is a curated corpus of AI-generated pages to be collected, and if so, under what sampling procedure? This determines whether any quantitative evaluation is possible.
