# BiDi UI Checker — Test Plan

| Field | Value |
|---|---|
| Document | Initial testing strategy and test case catalogue |
| Version | 0.1 (draft) |
| Date | 2026-12-19 |
| Status | Partly implemented — BD-DIR-001, BD-DIR-002, BD-DIR-003, BD-DIR-004, BD-UNI-001, BD-UNI-002 and BD-MIX-002 are covered end to end |
| Suite as of this revision | 1224 passing, 1 strict xfail, Flake8 clean |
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
| **Unit** | Character classification, direction-chain resolution, text-run segmentation, SourceMap, selector paths | pytest | 1 |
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

Full direction-chain resolution (FR-11) is still unbuilt, so this table remains a specification
rather than a test list. What exists is the narrower ancestry question BD-DIR-004 needed:
`src/bidi_checker/context/direction.py` answers "does any ancestor of this element declare a
direction, and how much of the document's strong text does that declaration govern", covered by the
34 tests listed in §5.5. It does not resolve `auto` (DC-05 to DC-07) and does not cascade CSS
(DC-10); both still await FR-11.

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

**Implemented so far.** The fixtures below exist in `tests/fixtures/clean/`; the remainder of the
table above is still to be written as the rules that need them are built.

| File | Content | Guards against |
|---|---|---|
| `clean_ar_basic.html` | Correct Arabic page | Baseline |
| `clean_he_basic.html` | Correct Hebrew page | Hebrew class `R` vs Arabic `AL` |
| `clean_en_basic.html` | Plain English LTR page | Rules firing on LTR-only pages |
| `clean_mixed_ar_he_en.html` | Arabic, Hebrew and English, each region declared | Assuming one RTL script per document |
| `clean_dir_auto.html` | `dir="auto"` on both an Arabic and an English region | `auto` read as a directional claim |
| `clean_ar_latn_transliteration.html` | `lang="ar-Latn" dir="ltr"` | `BD-DIR-002` ignoring the script subtag |
| `clean_invisible_marks_only.html` | RLM and ALM in an English page with `dir="ltr"` | UC-09/UC-10 in the classifier |
| `clean_rlm_only_no_root_dir.html` | RLM and ALM in an English page with **no** root `dir` | **UC-09/UC-10 in `BD-DIR-001`** — the regression the test plan calls out |
| `clean_en_quoting_arabic.html` | English page quoting Arabic and Hebrew in `<span dir="rtl">` | `BD-DIR-001` demanding `dir="rtl"` on a predominantly English root |
| `clean_css_direction_root.html` | Arabic page, no `dir`, `:root { direction: rtl }` | `BD-DIR-001` ignoring a CSS-declared base direction |
| `clean_css_direction_body.html` | Hebrew page, no `dir`, `body { direction: rtl }` | The same, via the `body` selector |
| `clean_ar_script_literals.html` | Arabic only inside `<script>` and a CSS comment | EC-11: code read as page content |
| `clean_dir_uppercase.html` | `dir="RTL"`, `dir="Auto"`, `dir="LTR"` | DC-09: case-sensitive comparison |
| `clean_dir_templated.html` | `dir="{{ direction }}"` and four other template syntaxes | `BD-DIR-003` reporting server-side interpolation |
| `clean_dir_on_root_ar.html` | Arabic page with `dir="rtl"` on `<html>` | `BD-DIR-004` firing on a correctly declared root |
| `clean_ltr_page_rtl_region.html` | English page marking one Arabic phrase with `<span dir="rtl">` | `BD-DIR-004` reporting a correctly marked RTL region |
| `clean_isolate_controls.html` | Balanced LRI/RLI/FSI with PDI around embedded runs | `BD-UNI-001` reporting the controls it recommends |
| `clean_bdo_markup_no_controls.html` | `<bdo>` and `<bdi>` markup, no control characters at all | `BD-UNI-002` firing on the documented correct fix |
| `clean_ar_isolated_name.html` | Arabic with `<bdi>` around three interpolated values | `BD-MIX-002` not recognising `<bdi>` or a `dir` wrapper |
| `clean_ar_dir_auto_wrapper.html` | `dir="auto"`, `dir="AUTO"` and `<bdo dir="ltr">` around placeholders | `BD-MIX-002` ignoring the `dir` mitigations its specification names |
| `clean_ar_isolated_controls_placeholder.html` | FSI/LRI with PDI around placeholders, including in `<title>` | `BD-MIX-002` not accepting isolate controls as isolation |

As of this revision the clean corpus produces **one** finding in total, the warning §9 requires to
be tracked and justified: `clean_css_direction_body.html` declares its base direction in CSS on
`body`, which is genuinely below the root, so `BD-DIR-004` reports it correctly. The fixture is
clean of the defect it was written for — `BD-DIR-001` honouring a CSS-declared direction — and NFR-02
forbids *errors* here, which a Warning is not.
`test_the_clean_corpus_fires_this_rule_only_where_expected` pins that it is the only one, so a new
warning anywhere else in the corpus fails the suite rather than accumulating quietly.

The dirty corpus holds `BD-DIR-001_missing_dir_ar.html`, `BD-DIR-001_missing_dir_he.html`,
`BD-DIR-001_missing_dir_ar_he.html`, the three `BD-DIR-002_*` files,
`BD-DIR-003_invalid_values.html` and `BD-DIR-003_invalid_value_he.html`, the three
`BD-UNI-001_*` files (`legacy_embedding`, `all_five_controls`, `same_line_controls`) and the four
`BD-UNI-002_*` files (`href_spoofing`, `comment_override`, `escaped_forms`,
`unbalanced_lone_override`), the five `BD-DIR-004_*` files (`dir_on_body_ar`, `dir_on_body_he`,
`dir_on_wrapper`, `split_wrappers`, `css_on_body`) and the four `BD-MIX-002_*` files
(`unisolated_name_ar`, `unisolated_name_he`, `multiple_syntaxes`, `bare_span_no_dir`). The sibling
`.expected.json` convention of section 4.1 is **not** implemented: expectations live in the test
modules, where the line and column assertions are, and the golden-file work of section 6 is still
outstanding.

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

| Test | Fixture | Expected | Status |
|---|---|---|---|
| Fires on Arabic page with no `dir` | `BD-DIR-001_missing_dir_ar.html` | 1 error on the `<html>` element | Done |
| Fires on Hebrew page with no `dir` | `BD-DIR-001_missing_dir_he.html` | 1 error | Done |
| Fires on a page mixing Arabic and Hebrew | `BD-DIR-001_missing_dir_ar_he.html` | 1 error | Done |
| Does not fire when `dir="rtl"` present | `clean_ar_basic.html` | 0 findings | Done |
| Does not fire on an English page quoting Arabic | `clean_en_quoting_arabic.html` | 0 findings | Done |
| Does not fire on an invisible mark alone | `clean_rlm_only_no_root_dir.html` | 0 findings (UC-09) | Done (renamed: a zero-finding file belongs in the clean corpus) |
| Does not fire when CSS sets `direction` on `:root` | `clean_css_direction_root.html` | 0 `BD-DIR-001`; `BD-INH-002` instead | Done for `BD-DIR-001`; `BD-INH-002` not yet built |
| Does not fire when `dir` sits on `<body>` or a wrapper | inline sources | 0 `BD-DIR-001`; `BD-DIR-004` instead | Done, both halves |
| Does not fire on a fragment with no `<html>` | inline sources | 0 findings | Done |

### 5.2 BD-DIR-003 test matrix

| Test | Fixture | Expected | Status |
|---|---|---|---|
| Fires on `dir="right"` | `BD-DIR-003_invalid_values.html` | 1 error per invalid value, at the `dir` attribute | Done |
| Fires on `dir=""` and on a valueless `dir` | `BD-DIR-003_invalid_values.html`, inline | 1 error each | Done |
| Fires on a Hebrew page's `dir="Right-To-Left"` | `BD-DIR-003_invalid_value_he.html` | 1 error, suggesting `rtl` | Done |
| Does not fire on `ltr`, `rtl`, `auto` in any case | `clean_dir_uppercase.html` | 0 findings (DC-09) | Done |
| Does not fire on a template placeholder | `clean_dir_templated.html` | 0 findings | Done |
| Suggests the nearest valid value when obvious | inline sources | `right` → `rtl`, `left` → `ltr`, `automatic` → `auto` | Done |
| Makes no guess when intent is unclear | inline sources | the three keywords listed, no `nearestValidValue` | Done |
| Reports `dir=" rtl "` as invalid | inline sources | 1 error naming the whitespace | Done |
| Locates same-line twins separately | inline sources | each finding at its own column | Done |

### 5.3 Coverage added for these two rules

Counts are the collected test count per section of each module, parametrised cases included.

**`tests/test_rule_bd_dir_001.py` — 80 tests**

| Section | Tests |
|---|---|
| Positive, Arabic | 3 |
| Positive, Hebrew | 2 |
| Positive, mixed Arabic and Hebrew | 3 |
| The finding: message, explanation, suggestion, metadata, evidence, locations | 8 |
| Thresholds: count of 3, share above 0.5, the even split, the measured false negative | 7 |
| `dir` already present on `<html>` (valid, invalid, empty, valueless) | 10 |
| Direction declared below the root (`<body>`, a wrapper, `auto`) | 5 |
| CSS declares it instead (`<style>`, `style`, `@media`, near misses) | 13 |
| Invisible marks and controls (UC-09 to UC-12) | 7 |
| Weak classes are not strong (TR-05, TR-06) | 3 |
| Text that is not page content (EC-11, comments, attributes, `<title>`) | 4 |
| Fragments and edge cases (no `<html>`, empty, malformed, uppercase, multi-line tag) | 7 |
| Configuration and suppression | 4 |
| Corpora, dedupe and determinism | 4 |

**`tests/test_rule_bd_dir_003.py` — 102 tests**

| Section | Tests |
|---|---|
| Positive cases, including every element kind and `<bdo>` | 17 |
| Location: columns, quoting styles, multi-line tags, decoys, Arabic columns | 8 |
| Several invalid values on one source line | 3 |
| Valid values only, in every ASCII case (DC-09) | 14 |
| Template interpolation exempt | 14 |
| The correction: nearest valid value, and no guess when unclear | 15 |
| Whitespace around a correct keyword | 5 |
| Message and metadata | 7 |
| Arabic, Hebrew and mixed content | 5 |
| Interaction with BD-DIR-001 and BD-DIR-002 | 3 |
| Configuration and suppression | 4 |
| Edge cases and robustness | 7 |

Negative cases — markup the rule must *not* report — outnumber positive ones in the BD-DIR-001
module and fill five of BD-DIR-003's twelve sections, which is the balance objective T2 asks for:
for a linter, precision is the product.

Both modules assert the documented behaviour rather than the implementation: every threshold the
specification names, every condition it says must hold, and every limitation it claims has an
executable test. The two whole-report assertions in `tests/test_rule_bd_dir_002.py` that said
"no findings at all" where the fixture's real defect is an *invalid* value were narrowed to that
rule and now also assert the hand-off to BD-DIR-003 — the behaviour those tests always described in
their names.

Writing the matrix this way means each documented limitation in
[DETECTION_RULES.md](DETECTION_RULES.md) has a corresponding executable test. A limitation without a
test is a claim, not a property.

### 5.4 BD-DIR-004 test matrix

| Case | Fixture | Expected | Status |
|---|---|---|---|
| Fires on the specification's incorrect example (`<body dir="rtl">`) | `BD-DIR-004_dir_on_body_ar.html` | 1 warning at the `dir` attribute | Done |
| Fires on a Hebrew page | `BD-DIR-004_dir_on_body_he.html` | 1 warning | Done |
| Fires on a wrapper `<div>` holding the page | `BD-DIR-004_dir_on_wrapper.html` | 1 warning, `declaredOn: div` | Done |
| Fires on sibling wrappers that between them cover the page | `BD-DIR-004_split_wrappers.html` | 1 warning, `declarationCount: 2` | Done |
| Fires on a CSS `direction` on `body` | `BD-DIR-004_css_on_body.html` | 1 warning, `declaredVia: css` | Done |
| Reports only the outermost of nested declarations | inline sources | 1 warning naming `<body>` | Done |
| Does not fire when the root carries any `dir` | inline sources | 0 findings, for all of `rtl`/`ltr`/`auto`/templated | Done |
| Does not fire when CSS declares direction on `html` or `:root` | inline sources | 0 findings | Done |
| Does not fire on an LTR page marking one RTL region | `clean_ltr_page_rtl_region.html` | 0 findings — the documented limitations case | Done |
| Does not fire when the directed subtree holds a minority | inline sources | 0 findings; `BD-DIR-001` instead | Done |
| Does not fire on an even split | inline sources | 0 findings — the share must exceed one half | Done |
| Does not fire below BD-DIR-001's absolute threshold | inline sources | 0 findings for 0, 1 and 2 strong RTL characters | Done |
| Does not treat an invalid `dir` as a declaration | inline sources | 0 findings; `BD-DIR-001` + `BD-DIR-003` instead | Done |
| Does not fire on `dir="auto"` below the root | inline sources | 0 findings from **every** rule — the documented gap | Done |
| Does not match a CSS selector whose subject is not `body` | inline sources | 0 findings for `body > div` | Done |
| Locates a multi-line and a same-line declaration correctly | inline sources | line and column of the `dir` attribute | Done |
| Produces zero errors on the clean corpus (NFR-02) | clean corpus | 0 errors | Done |

### 5.5 Coverage added for BD-DIR-004

**`tests/test_rule_bd_dir_004.py` — 83 tests**

| Section | Tests |
|---|---|
| Positive cases | 5 |
| Multiple declarations: nested, sibling, outermost-only | 4 |
| CSS declares the direction instead | 4 |
| The root already declares it (`dir`, CSS, templated, invalid) | 10 |
| The page is not RTL-dominant | 8 |
| Values that do not count as a declaration | 9 |
| Boundary cases: fragments, empty, short text, no `<body>` | 7 |
| Positioning: same line, multi-line tag, quoting styles, Arabic columns | 7 |
| The finding: message, explanation, suggestion, metadata, evidence | 11 |
| Interaction with BD-DIR-001, BD-DIR-002 and BD-DIR-003 | 5 |
| Fixtures | 9 |
| Corpora, dedupe and determinism | 3 |
| Suppression | 1 |

**`tests/test_context_direction.py` — 34 tests** for the structural helpers the rule needed:

| Section | Tests |
|---|---|
| `is_within` — ancestry by identity, not equality | 7 |
| `declaring_ancestor` | 4 |
| `outermost_declarations` | 8 |
| `document_strong_counts` and `strong_counts_within` | 8 |
| `subtree_share`, including overlapping subtrees counted once | 7 |

Twenty-seven of the eighty-three rule tests sit under the module's explicit negative-cases banner,
and all seven boundary cases are negative as well: thirty-four assertions that the rule stays
silent, against five positive fixtures and eight more positive cases across the declaration and CSS
sections. That balance is the shape a Medium false-positive risk calls for.

Several negative cases assert both halves of a hand-off — that BD-DIR-004 is silent *and* which rule
speaks instead — so a change that lets either rule drop a case cannot leave the page unreported: the
minority wrapper and the even split hand back to BD-DIR-001, the invalid `dir` to BD-DIR-001 plus
BD-DIR-003, and a root `dir` contradicting `lang` to BD-DIR-002. `dir="auto"` below the root is the
one case asserted to produce no finding from any rule at all; it is recorded as a gap in
[DETECTION_RULES.md](DETECTION_RULES.md), and the test exists so that closing it has to be a
deliberate act with a failing test to prove it.

One test in `tests/test_rule_bd_dir_001.py` was narrowed: `test_css_direction_on_body_stops_the_rule`
asserted that the whole report was empty where its name — and the behaviour it was written for —
claimed only that *that rule* was silent. It now filters on `BD-DIR-001`, and a new
`test_css_direction_on_body_hands_off_to_bd_dir_004` asserts the warning that fills the silence.
This is the same narrowing, for the same reason, as the two BD-DIR-002 assertions recorded in §5.3.

### 5.6 BD-UNI-001 test matrix

| Case | Fixture | Expected | Status |
|---|---|---|---|
| Fires on the specification's own incorrect example | inline sources | 2 findings (RLE and PDF) | Done |
| Fires on each of the five codepoints | inline sources | 1 warning each, named and abbreviated | Done |
| Fires inside an attribute value | inline sources | 1 warning, `context: attribute-value` | Done |
| Fires inside a comment | inline sources | 1 warning, `context: comment` | Done |
| Fires inside `<script>` and `<style>` (EC-11) | inline sources | 1 warning each, `context: raw-text` | Done |
| Does not fire on the isolate controls | inline sources | 0 findings | Done |
| Does not fire on LRM, RLM or ALM (UC-09, UC-10) | inline sources | 0 findings | Done |
| Does not fire on escaped forms | inline sources | 0 findings; BD-UNI-002's scope | Done |
| Does not fire on prose naming the controls | inline sources | 0 findings | Done |
| Locates same-line occurrences separately | `BD-UNI-001_same_line_controls.html` | 4 findings, 4 distinct columns | Done |
| Counts columns in characters, not bytes | inline sources | column after Arabic text is correct | Done |
| Still fires when BD-UNI-002 is disabled (FR-31) | inline sources | the warning survives alone | Done |

### 5.7 BD-UNI-002 test matrix

| Case | Fixture | Expected | Status |
|---|---|---|---|
| Fires on the specification's own incorrect example | `BD-UNI-002_href_spoofing.html` | 2 errors: `attribute-value`, `anchor-text` | Done |
| Fires in `href`, `src`, `download` and any other attribute | inline sources | 1 error each | Done |
| Fires in a link label, including a nested element | inline sources | 1 error, `anchor-text` | Done |
| Fires in a comment, even in a balanced file | `BD-UNI-002_comment_override.html` | 1 error, `comment` | Done |
| Fires on a lone override in body text | `BD-UNI-002_unbalanced_lone_override.html` | 1 error, `unbalanced-file` | Done |
| Does **not** fire on a balanced override in plain text | inline sources | 0 findings | Done |
| Fires on an unterminated override despite a balanced RLI/PDI pair elsewhere | inline sources | 1 error, `unbalanced-file` | Done |
| Reports a balanced override too when another is unterminated (documented limitation) | inline sources | 2 errors, both `unbalanced-file` | Done |
| Does not fire on embeddings (LRE, RLE, PDF) | inline sources | 0 findings | Done |
| Fires on `&#x202E;`, `&#X202E;`, `&#8238;` and the LRO forms | `BD-UNI-002_escaped_forms.html` | 1 error each, `form: html-entity` | Done |
| Fires on a CSS `\202e` escape in `<style>` or `style` | `BD-UNI-002_escaped_forms.html` | 1 error, `form: css-escape` | Done |
| Does not read a backslash in ordinary text as an escape | inline sources | 0 findings | Done |
| Reports the most specific reason when several apply | inline sources | `attribute-value` outranks the catch-all | Done |
| Produces zero errors on the clean corpus (NFR-02) | clean corpus | 0 errors | Done |

### 5.8 Coverage added for the two Unicode rules

**`tests/test_rule_bd_uni_001.py` — 71 tests**

| Section | Tests |
|---|---|
| Positive cases, all five codepoints and their names | 13 |
| Source contexts: attributes, comments, `<script>`, `<style>`, `<head>` | 7 |
| Negative: isolates, invisible marks, escaped forms, prose | 16 |
| Boundary: offset 0, end of file, unterminated comment and tag, malformed | 6 |
| Positioning: same-line twins, separate lines, Arabic columns, snippet | 6 |
| Finding metadata, message, explanation, suggestion, serialisation | 9 |
| Interaction with BD-UNI-002, including FR-31 independence | 5 |
| Fixtures | 4 |
| Corpora and the existing acceptance pages | 4 |
| Suppression | 1 |

**`tests/test_rule_bd_uni_002.py` — 83 tests**

| Section | Tests |
|---|---|
| Context 1, attribute values, including "any attribute, not only three" | 11 |
| Context 2, link labels, nested and closed | 3 |
| Context 3, comments, balanced and unterminated | 3 |
| Context 4, the catch-all clause, its balance test, and both readings of "other" | 8 |
| Reason precedence between the four contexts | 3 |
| Escaped forms: HTML entities, CSS escapes, and what is *not* an escape | 12 |
| Negative: embeddings, isolates, prose, empty and control-free documents | 9 |
| Boundary: offset 0, end of file, same line, malformed, script bodies | 8 |
| Finding metadata, message, explanation, suggestion, snippet | 10 |
| Interaction with BD-UNI-001, including FR-31 independence | 6 |
| Fixtures | 5 |
| Corpora and the existing acceptance pages | 3 |
| Suppression, including per-rule-id isolation | 2 |

**`tests/test_control_scan.py` — 87 tests** for the shared scanner: the character vocabulary, the
markup region lexer (comments, attribute values, raw-text elements, void and self-closing
elements, doctypes, malformed input), occurrence positions, the escaped forms, and the balance
test.

For BD-UNI-002 the negative cases outnumber the positive ones in every context, which is the
deliberate consequence of it being an Error rule: NFR-01 permits Error severity only where the
logic distinguishes a defect from a deliberate choice, so "a balanced override in plain text is not
reported" carries as much weight as any positive case. Following the specification's own warning
that documentation *about* this attack is a false-positive risk, no test source in either module
contains a literal control character: they are written as Python escapes or HTML entities.

### 5.9 BD-MIX-002 test matrix

| Case | Fixture | Expected | Status |
|---|---|---|---|
| Fires on the specification's incorrect example | inline sources | 1 warning at the placeholder, although the `<p>` carries `dir="rtl"` | Done |
| Fires on each of the seven documented syntaxes | `BD-MIX-002_multiple_syntaxes.html`, inline | 1 warning each, never two for one placeholder | Done |
| Fires on Arabic and on Hebrew pages | `BD-MIX-002_unisolated_name_ar.html`, `_he.html` | 2 warnings each | Done |
| Fires when the wrapper is a bare `<span>` or `<em>` | `BD-MIX-002_bare_span_no_dir.html` | 2 warnings — neither element isolates | Done |
| Fires on a left-to-right-only page | inline sources | 1 warning at confidence `0.40` | Done |
| Does not fire on the specification's correct example | `clean_ar_isolated_name.html` | 0 findings | Done |
| Does not fire for a `dir` wrapper in any ASCII case | inline sources | 0 findings for `ltr`/`rtl`/`auto`, upper and mixed case | Done |
| Does not fire for `dir="auto"` or a templated `dir` | `clean_ar_dir_auto_wrapper.html` | 0 findings | Done |
| Does not fire when isolate controls enclose the placeholder | `clean_ar_isolated_controls_placeholder.html` | 0 findings from **any** rule | Done |
| Does fire when an isolate closes before, opens after, or sits in another node | inline sources | 1 warning each — the per-offset depth check | Done |
| Does not treat an invalid `dir` as isolation | inline sources | 1 warning; `BD-DIR-003` also speaks | Done |
| Treats `<bdo dir="…">` as isolation, `<bdo>` alone as none | inline sources | 0 and 1 findings — the BD-MIX-005 hand-off | Done |
| Excludes an independently isolated descendant from the scope | inline sources | 0 findings | Done |
| Measures the whole subtree, not only the wrapper's direct text | inline sources | 1 warning | Done |
| Ignores placeholders in attributes, comments, `<script>`, `<style>` | inline sources | 0 findings | Done |
| Reports the page-text occurrence, not a comment decoy on the same line | inline sources | column of the second occurrence | Done |
| Gives two identical placeholders on one line distinct columns | inline sources | 2 warnings, different columns | Done |
| Skips a placeholder it cannot map to the source | inline sources (`{{ a &amp; b }}`) | 0 findings, no mislocated finding | Done |
| Lowers confidence for a neutral identifier without exempting | inline sources | `0.40` / `0.20`, `neutralIdentifier: true` | Done |
| Does not read `idiom` as `id` | inline sources | `0.60`, `neutralIdentifier: false` | Done |
| Suggests isolate controls in `<title>`, `dir` in `<textarea>`/`<option>` | inline sources | the suggestion names what can actually be applied | Done |
| Produces zero errors and zero findings on the clean corpus | clean corpus | 0 errors, 0 `BD-MIX-002` | Done |

### 5.10 Coverage added for BD-MIX-002

**`tests/test_rule_bd_mix_002.py` — 142 tests**

| Section | Tests |
|---|---|
| Positive cases, including all seven syntaxes and both scripts | 21 |
| Isolation by `<bdi>` | 6 |
| Isolation by an explicit `dir`, and the values that do not count | 20 |
| The isolation-scope discriminator | 11 |
| Isolate controls, enclosing and not | 10 |
| Out of scope: attributes, comments, `<script>`, `<style>`, decoys | 10 |
| `<title>`, `<textarea>` and `<option>`, and their suggestions | 5 |
| Confidence tiers | 5 |
| Neutral identifiers | 14 |
| Location: columns, twins, multi-line nodes, snippets, Arabic columns | 7 |
| The finding: message, explanation, element, evidence, JSON | 7 |
| Interaction with the six rules already built | 7 |
| Configuration and suppression | 4 |
| Corpora, dedupe and determinism | 5 |
| Edge cases and robustness | 10 |

**`tests/test_interpolation.py` — 68 tests** for the locator the rule needed: overlap merging (14),
placeholder stripping (3), identifier normalisation and neutral-word recognition (32), and locating
against the lexed regions (19) — the comment, attribute and `<script>` decoys, the monotonic cursor,
the entity-decoded miss, and the ERB placeholder that opens with a bare `<`. Seven further cases
were added to `tests/test_sourcemap.py` for `find_text` itself, including the one asserting that it
is deliberately markup-blind so that filtering stays the caller's job.

Negative cases outnumber positive ones roughly two to one, which is what a rule whose own
specification names two false-positive sources needs. Two of those sources are pinned as tests
rather than papered over: prose containing literal braces **is** reported
(`test_prose_with_literal_braces_is_reported`), and a `<bdi>` carrying other strong text **is**
reported (`test_a_bdi_carrying_other_strong_text_does_not_isolate`). Both would otherwise be
discovered as surprises by a reader of the output.

### 5.11 Selector paths — `tests/test_selector_positions.py`, 74 tests

Not a rule's tests: `selector_for` names the element in every finding. It was rewritten for speed
after BD-MIX-002 made its O(N²) behaviour visible, and later corrected to number siblings by
identity (see [ARCHITECTURE.md §7](ARCHITECTURE.md)). The original located each element with
`list.index`, which compares by BeautifulSoup's structural `==`, so identical siblings all reported
`:nth-of-type(1)`. The module used to pin that defect against a transcription of the original
algorithm. It now checks the **intended** behaviour against two independent oracles: a reference
written from the CSS `:nth-of-type()` definition, and a round trip through soupsieve requiring each
selector to select exactly the element it was produced for, by identity.

| Section | Tests |
|---|---|
| Agreement with both oracles, over 22 well-formed shapes, 1 malformed shape (reference only), and the count guard | 24 |
| Agreement as the sibling count grows, distinct and identical | 10 |
| Every same-tag sibling gets its own position: 4 row shapes × 4 counts, each round-tripped | 16 |
| Sibling positions: document order, four identical rows, different text, nested structure, first/middle/last, a repeated group among distinct rows, a lone child, root elements, mixed tag names, scoping per parent, nested and deeply nested repetition, ids and classes, text and comments, attribute order | 16 |
| Cache behaviour: repeated calls, two contexts over one source, interleaved contexts over different documents, cold against warm | 6 |
| The complexity-class regression guard, distinct and identical rows | 2 |

The shapes are the ones the indexing has to get right. They include identical same-tag siblings,
identical attributes over nested structure, nested identical lists, identical siblings repeated at
every level of 25-deep nesting, identical templated placeholders, and void elements (`<br><br>` was
among the inputs the old sweep had silently accepted with duplicate positions). Malformed nesting is
checked against the reference only: `html.parser`'s recovery can build a tree in which a correct path
is not unique, so a round trip proves nothing there.

`test_four_identical_siblings_each_get_their_own_position` is the direct regression for the defect.
`test_every_same_tag_sibling_in_a_parent_gets_its_own_position` generalises it: no two same-name
children of one parent share a position. Run against the old equality-based index, 44 of the 74
tests fail.

The performance guard asserts a *complexity class*, not a wall-clock budget — ten times the rows
must cost well under a hundred times the time — so it catches a return of the quadratic without
becoming a flaky timing test.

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
   **Done.**
5. Remaining rules, each with its positive, negative, and limitation tests. **`BD-DIR-001`,
   `BD-DIR-003`, `BD-DIR-004`, `BD-UNI-001`, `BD-UNI-002` and `BD-MIX-002` done**; `BD-DIR-005`
   and the other 16 rules outstanding.
6. Integration and golden-file tests.
7. Edge-case, robustness, and encoding tests.
8. CLI tests.

Step 3 before step 4 is the deliberate choice in this plan. It is also the one most likely to be
skipped under time pressure, which is why it is called out here.
