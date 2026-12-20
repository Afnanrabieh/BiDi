# BiDi UI Checker — Test Plan

| Field | Value |
|---|---|
| Document | Initial testing strategy and test case catalogue |
| Version | 0.1 (draft) |
| Date | 2026-12-19 |
| Status | Proposed — no tests implemented yet |
| Audience | Project supervisor / examiner, and whoever implements the test suite |

Companion documents: [MVP_REQUIREMENTS.md](MVP_REQUIREMENTS.md),
[DETECTION_RULES.md](DETECTION_RULES.md), [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Testing objectives

Ordered by priority. The ordering matters: for a linter, **precision is the product**. A tool that
finds every problem and also reports forty non-problems will be switched off, which detects nothing.

| # | Objective | Primary mechanism |
|---|---|---|
| T1 | Every rule fires on code it is meant to catch | Per-rule positive fixtures |
| T2 | **No rule fires on correct code** | Per-rule negative fixtures + the clean corpus (§4.2) |
| T3 | Findings carry accurate locations | Location assertions with exact line/column |
| T4 | No input crashes the tool | Edge-case and malformed-input suite |
| T5 | The JSON report matches its schema and does not change silently | Schema validation + golden files |
| T6 | Results are deterministic and reproducible | Repeated-run comparison |
| T7 | RTL text survives the whole pipeline uncorrupted | Encoding tests (§7) |
| T8 | *(Phase 3)* Static findings correspond to real rendered defects | Playwright oracle (§8) |

---

## 2. Test levels

| Level | Scope | Tooling | Phase |
|---|---|---|---|
| **Unit** | Character classification, direction-chain resolution, text-run segmentation, SourceMap | pytest | 1 |
| **Rule** | One rule against one fixture; positive and negative | pytest, parametrised | 1 |
| **Integration** | Whole pipeline: file in → report out | pytest + golden JSON | 1 |
| **CLI** | Arguments, exit codes, stdout encoding, config loading | pytest + `subprocess` | 1 |
| **Corpus** | Aggregate behaviour over the clean and dirty corpora | pytest | 1 |
| **API** | Request validation, size limits, error responses | pytest + FastAPI `TestClient` | 2 |
| **Rendered** | Static findings vs real browser behaviour | Playwright | 3 |

---

## 3. Unit test cases for the shared context

These underpin every rule, so they are tested first and hardest. The expected values below were
**verified in this workspace** against the Python standard library's Unicode 16.0.0 data.

### 3.1 Character classification

| Case | Input | Expected bidi class | Expected "strong RTL"? |
|---|---|---|---|
| UC-01 | `ا` U+0627 Arabic alef | `AL` | Yes |
| UC-02 | `א` U+05D0 Hebrew alef | `R` | Yes |
| UC-03 | `A` | `L` | No |
| UC-04 | `5` European digit | `EN` | No |
| UC-05 | `٠` U+0660 Arabic-Indic digit zero | `AN` | No |
| UC-06 | `.` full stop | `CS` | No (neutral) |
| UC-07 | `@` | `ON` | No (neutral) |
| UC-08 | space | `WS` | No (neutral) |
| UC-09 | U+200F RLM | `R` | **No** — must be excluded as an invisible mark |
| UC-10 | U+061C ALM | `AL` | **No** — must be excluded as an invisible mark |
| UC-11 | U+202E RLO | `RLO` | No — control |
| UC-12 | U+2067 RLI | `RLI` | No — control |

**UC-09 and UC-10 are the important ones.** Both marks carry strong bidi classes, so a naive
"document contains RTL text" check fires on a page whose only RTL character is invisible. The
regression test is explicit: a document containing one RLM and otherwise only English must produce
**no** `BD-DIR-001` finding.

### 3.2 Direction-chain resolution

| Case | Markup | Expected resolved direction for the leaf |
|---|---|---|
| DC-01 | No `dir` anywhere | `ltr` (default), flagged as "not explicitly declared" |
| DC-02 | `<html dir="rtl">` → `<div>` → `<p>` | `rtl`, source: inherited from `html` |
| DC-03 | `<html dir="rtl">` → `<div dir="ltr">` → `<p>` | `ltr`, source: `div` |
| DC-04 | `<html dir="rtl">` → `<div dir="rtl">` | `rtl`, and `BD-INH-003` redundancy flagged |
| DC-05 | `dir="auto"` with Arabic first strong character | `rtl` |
| DC-06 | `dir="auto"` with English first strong character | `ltr` |
| DC-07 | `dir="auto"` with digits only, no strong character | `ltr` (falls back to inherited), marked low confidence |
| DC-08 | `dir="invalid"` | Ignored → inherited value, and `BD-DIR-003` raised |
| DC-09 | `dir="RTL"` (uppercase) | `rtl` — the attribute is ASCII case-insensitive; must **not** raise `BD-DIR-003` |
| DC-10 | `dir` attribute absent, CSS `direction: rtl` on `body` | `rtl` visually, `BD-INH-002` raised |

DC-09 is a deliberate trap for a naive implementation that compares the raw string against lowercase
values.

### 3.3 Text-run segmentation

| Case | Text | Expected runs |
|---|---|---|
| TR-01 | `Hello world` | one `L` run |
| TR-02 | `مرحبا بالعالم` | one `AL` run |
| TR-03 | `مرحبا John` | `AL`, `WS`, `L` |
| TR-04 | `المستخدم: John (مدير)` | `AL`, neutral, `L`, neutral(boundary), `AL` |
| TR-05 | `السعر 100 ريال` | `AL`, `EN`, `AL` — a digit run inside RTL is normal and must not be flagged as mixed direction |
| TR-06 | `السعر ١٠٠ ريال` (Arabic-Indic digits) | `AL`, `AN`, `AL` |
| TR-07 | `` (empty) | no runs, no findings |
| TR-08 | whitespace only | no strong runs |

TR-05 and TR-06 guard the most likely false positive in the mixed-content category: **European digits
inside Arabic text are not a direction conflict.** `EN` and `AN` are weak classes, not strong ones.
A rule that treats any non-`AL` character as an LTR run will flag every price, date, and quantity on
every Arabic page.

---

## 4. Test corpora

Two curated corpora, both under `tests/fixtures/`, serving opposite purposes.

### 4.1 The dirty corpus — `fixtures/positive/`

One file per rule (or per rule variant), containing that rule's problem and as little else as
possible. Naming: `BD-DIR-002_lang_dir_conflict.html`. Each file has a sibling
`.expected.json` listing the rule IDs and locations that must be reported.

### 4.2 The clean corpus — `fixtures/clean/`

Pages that are **correct** and must produce **zero Error findings** (NFR-02). This corpus is the
project's main defence against the failure mode that kills linters, and it should be *larger* than
the dirty corpus. It contains the cases that naive implementations get wrong:

| File | Content | Guards against |
|---|---|---|
| `clean_ar_basic.html` | Correct Arabic page, `lang="ar" dir="rtl"`, logical CSS | Baseline |
| `clean_he_basic.html` | Correct Hebrew page | Hebrew class `R` vs Arabic `AL` handling |
| `clean_en_basic.html` | Plain English LTR page | Rules firing on LTR-only pages |
| `clean_ar_with_numbers.html` | Arabic with European and Arabic-Indic digits, prices, dates, percentages | TR-05/TR-06: weak classes misread as an LTR run |
| `clean_ar_isolated_email.html` | Arabic page with `<bdi dir="ltr">` around addresses, URLs, phone numbers | `BD-MIX-004` not recognising valid isolation |
| `clean_ar_isolated_name.html` | Arabic with `<bdi>` around an interpolated name | `BD-MIX-002` not recognising `<bdi>` |
| `clean_en_quoting_arabic.html` | English LTR page quoting one Arabic phrase in an `<span dir="rtl">` | `BD-DIR-001` demanding `dir="rtl"` on a predominantly English root |
| `clean_rtl_scoped_css.html` | Physical CSS with full `[dir="rtl"]` counterpart overrides | `BD-CSS-*` ignoring the shared context analysis |
| `clean_physical_intentional.html` | Physical positioning that is deliberately physical, with comments | Physical-CSS rules emitting above Suggestion |
| `clean_component_redundant_dir.html` | A self-contained component repeating `dir="rtl"` deliberately | `BD-INH-003` over-reporting on component roots |
| `clean_bdo_deliberate.html` | `<bdo>` used correctly to demonstrate reversed order | `BD-MIX-005` false positive |
| `clean_isolate_css.html` | `unicode-bidi: isolate` (the recommended value) | `BD-INH-004` reporting `isolate` as if it were an override |
| `clean_dir_uppercase.html` | `dir="RTL"` | DC-09: case sensitivity |
| `clean_vertical_spacing.html` | `margin-top` / `padding-bottom` throughout | `BD-CSS-001` flagging block-axis properties |

The existing `test_pages/correct.html` belongs in this corpus with one qualification: it sets
`direction: rtl` and `text-align: right` in CSS *in addition to* `dir="rtl"` on `<html>`. So it must
assert **zero errors**, but it is also the right fixture for asserting that `BD-INH-002` does **not**
fire (the `dir` attribute is present) while `BD-CSS-002` *does* fire at Warning with a "redundant,
not wrong" message. That nuance is exactly what the fixture is for.

### 4.3 Mapping to the requested content categories

| Requested category | Clean fixtures | Dirty fixtures |
|---|---|---|
| Arabic RTL interfaces | `clean_ar_basic`, `clean_ar_with_numbers`, `test_pages/correct.html` | `BD-DIR-001_*`, `BD-DIR-002_*`, `BD-DIR-004_*`, `test_pages/incorrect.html` |
| Hebrew RTL interfaces | `clean_he_basic` | `BD-DIR-002_he_*`, `BD-MIX-001_he_*` |
| English LTR interfaces | `clean_en_basic`, `clean_vertical_spacing` | `BD-CSS-002_en_*` (an LTR page later localised) |
| Mixed Arabic/Hebrew + English | `clean_ar_isolated_name`, `clean_en_quoting_arabic` | `BD-MIX-001_*`, `BD-MIX-002_*`, `BD-MIX-005_*` |
| Numbers, punctuation, email, URL | `clean_ar_with_numbers`, `clean_ar_isolated_email` | `BD-MIX-003_*`, `BD-MIX-004_*` |
| Correct/problematic HTML & CSS | the whole clean corpus | the whole dirty corpus |

Additionally, an **Arabic + Hebrew in one page** fixture (two RTL scripts, classes `AL` and `R`)
verifies that the tool does not assume a single RTL script per document.

---

## 5. Rule test matrix

Each rule needs, at minimum:

| Required test | Assertion |
|---|---|
| **Positive** | Rule fires; rule ID, severity, and location (line, and column where supported) are exactly as expected |
| **Negative** | Rule does **not** fire on the corrected version of the same fixture |
| **Suppression** | Rule does not fire when disabled by config, and not on a suppression-commented line (FR-32) |
| **Severity override** | Config-specified severity is applied |

Rules with documented false-positive risks need a test per documented mitigation. For example,
`BD-DIR-001` requires:

| Test | Fixture | Expected |
|---|---|---|
| Fires on Arabic page with no `dir` | `BD-DIR-001_missing_dir_ar.html` | 1 error on the `<html>` element |
| Fires on Hebrew page with no `dir` | `BD-DIR-001_missing_dir_he.html` | 1 error |
| Does not fire when `dir="rtl"` present | `clean_ar_basic.html` | 0 findings |
| Does not fire on an English page quoting Arabic | `clean_en_quoting_arabic.html` | 0 findings |
| Does not fire on an invisible mark alone | `BD-DIR-001_rlm_only.html` | 0 findings (UC-09) |
| Does not fire when CSS sets `direction` on `:root` | `clean_css_direction_root.html` | 0 `BD-DIR-001`; `BD-INH-002` instead |

Writing the matrix this way means each documented limitation in
[DETECTION_RULES.md](DETECTION_RULES.md) has a corresponding executable test. A limitation without a
test is a claim, not a property.

---

## 6. Integration and golden-file tests

| Case | Input | Assertion |
|---|---|---|
| IT-01 | `test_pages/incorrect.html` | `BD-DIR-002` error reported at line 3; snapshot matches golden JSON |
| IT-02 | `test_pages/correct.html` | Zero `error` findings (NFR-02) |
| IT-03 | HTML + linked local `.css` | CSS findings carry the stylesheet's path, not the HTML's |
| IT-04 | HTML with a remote `<link>` | Recorded in `unresolvedReferences`; **no network request** (FR-08, asserted by blocking sockets in the test) |
| IT-05 | Directory input | All supported files analysed; ignore patterns honoured |
| IT-06 | Same input, run twice | Identical findings apart from `generatedAt` (NFR-05) |
| IT-07 | Report structure | Validates against the published JSON schema (T5) |
| IT-08 | Report metadata | `limitations` is non-empty and names cascade and JavaScript limitations (FR-23) |

**Golden-file policy.** Golden JSON is committed. A diff is a test failure requiring an explicit,
reviewed update — this is how the schema is prevented from drifting silently. `generatedAt` is
normalised before comparison.

---

## 7. Edge cases, robustness, and encoding

| Case | Input | Expected behaviour |
|---|---|---|
| EC-01 | Empty file | No findings, no crash |
| EC-02 | Unclosed tags, mismatched nesting | Best-effort analysis, no crash (NFR-03) |
| EC-03 | Binary file with `.html` extension | Clean "cannot decode" diagnostic, no crash (FR-05) |
| EC-04 | UTF-8 with BOM | BOM stripped; line numbers and columns unaffected |
| EC-05 | UTF-16 input | Clear error, or correct handling with `--encoding` |
| EC-06 | CRLF line endings | Line numbers match the file as an editor shows it |
| EC-07 | Deeply nested markup (1000 levels) | Completes without recursion error |
| EC-08 | Very long single line (1 MB, no newlines) | Column computation stays correct; no quadratic blow-up |
| EC-09 | Arabic text in attribute values (`title`, `alt`, `placeholder`) | Analysed; Unicode-control rules apply to attribute values too |
| EC-10 | HTML entities (`&#x202E;`, `&rlm;`) | Decoded before Unicode-control scanning (`BD-UNI-002`) |
| EC-11 | `<script>` / `<style>` containing Arabic string literals | Not treated as page text by `BD-DIR-001`; still scanned by `BD-UNI-002` |
| EC-12 | File with no HTML at all (bare CSS in a `.html` file) | Graceful; CSS rules still run |

### Encoding tests — T7

These exist because of a problem **verified in this workspace**: the default console codepage here is
`cp1252`, which cannot encode Arabic or Hebrew, so printing an Arabic snippet raises
`UnicodeEncodeError`.

| Case | Assertion |
|---|---|
| EN-01 | Arabic snippet printed to a `cp1252` stdout does not raise; it is written as UTF-8 or escaped (FR-25) |
| EN-02 | Arabic and Hebrew snippets round-trip through the JSON report byte-for-byte |
| EN-03 | JSON is written as UTF-8 without `\uXXXX` escaping of RTL text (`ensure_ascii=False`) |
| EN-04 | Column numbers are counted in characters, not bytes — an Arabic character is one column |
| EN-05 | CLI tests run under both `PYTHONIOENCODING=utf-8` and the platform default |

EN-04 is easy to get wrong and corrupts every column in every finding on an Arabic line.

---

## 8. Phase 3 — browser-based validation (Playwright)

Out of MVP scope, specified here so the MVP's design does not foreclose it.

Playwright's role is as an **oracle**: it answers whether a static finding corresponds to an actual
rendered defect, which is the one question static analysis cannot answer.

| Case | Method |
|---|---|
| PW-01 | For each finding, read the element's computed `direction`, `unicodeBidi`, `textAlign`; attach as `evidence` |
| PW-02 | Compare glyph order: render a flagged text node, extract the visual character order via `Range`-based client rects, compare against logical order |
| PW-03 | Detect horizontal overflow and clipping under `dir="rtl"` |
| PW-04 | Screenshot the same page in LTR and RTL for human comparison |
| PW-05 | **Precision measurement:** over the dirty corpus, record how many static findings are confirmed by rendered evidence — the project's strongest available quantitative result |

PW-05 is worth flagging to the supervisor. It is a legitimate, self-contained empirical result —
precision of the static rules against a browser oracle on a curated corpus — and it does not require
the labelled corpus of AI-generated pages that the broader hypothesis (Assumption A1) would need.

---

## 9. Coverage targets and quality gates

| Metric | MVP target | Note |
|---|---|---|
| Line coverage of `src/bidi_checker/` | ≥ 85% | Rule modules should approach 100% |
| Rules with a positive test | 100% | Gate: a rule without one is not implemented |
| Rules with a negative test | 100% | Gate: this is the precision guarantee |
| Documented limitations with a test | ≥ 80% | §5 |
| Error findings on the clean corpus | **0** | Hard gate (NFR-02) |
| Warning findings on the clean corpus | Tracked, with each one justified in a comment | Not zero, but never unexplained |

A documentation-completeness test should assert that the rule registry in code and the rule index in
`DETECTION_RULES.md` agree in both directions: no undocumented rule, no documented-and-unimplemented
rule that is not explicitly marked as deferred (success criterion 5 in
[MVP_REQUIREMENTS.md §8](MVP_REQUIREMENTS.md)).

---

## 10. Test implementation order

Matching the implementation order, so tests are never written long after the code:

1. Unit tests for character classification (§3.1) — before any rule exists.
2. Unit tests for direction-chain resolution (§3.2).
3. The clean corpus (§4.2) — **before** the dirty corpus, so precision is a constraint from the
   start rather than something retrofitted after the rules are written.
4. `BD-DIR-002` end to end, positive and negative, as the vertical slice that proves the pipeline.
5. Remaining rules, each with its positive, negative, and limitation tests.
6. Integration and golden-file tests.
7. Edge-case, robustness, and encoding tests.
8. CLI tests.

Step 3 before step 4 is the deliberate choice in this plan. It is also the one most likely to be
skipped under time pressure, which is why it is called out here.
