# Technical Spike Results — Parsers, Source Positions, Encoding

| Field | Value |
|---|---|
| Document | Phase 1 technical spike findings |
| Date | 2026-12-19 |
| Status | Complete — awaiting review before rule implementation begins |
| Audience | Project supervisor / examiner, and whoever implements the rule engine |
| Reproduce with | `python spike/run_spike.py` and `python -m pytest` |

**Purpose.** Before 25 detection rules are written, confirm that the chosen libraries can report
*where* a problem is. A finding without a correct line number is not actionable, so this question
gates everything else. The spike also closes the two open technical risks recorded in
[ARCHITECTURE.md §10](ARCHITECTURE.md).

**Verdict: the proposed stack works, with three concrete constraints that are now pinned by tests.**

---

## 1. Environment and dependencies

| Component | Version |
|---|---|
| Python | 3.14.4 |
| Unicode database (`unicodedata`) | 16.0.0 |
| beautifulsoup4 | 4.15.0 |
| tinycss2 | 1.5.1 |
| html5lib | 1.1 *(optional backend)* |
| lxml | 6.2.1 *(spike comparison only — not a production dependency)* |
| pytest | 9.2.0 |
| flake8 | 7.5.0 *(added during the spike; see §7)* |

Installed into `.venv/` at the repository root. Full freeze in `requirements-lock.txt` (NFR-11).

**Deviation from the brief, stated explicitly.** You asked for BeautifulSoup and tinycss2 only. Four
more packages were installed because the spike tasks cannot be done without them:

- `html5lib` and `lxml` — task 3 is *"test BeautifulSoup with the available parser backends"*, which
  requires having those backends installed to test. `lxml` in particular is the one the architecture
  document flagged as suspect, and that suspicion is now confirmed (§2).
- `pytest` — task 8 asks for automated tests.
- `flake8` — added to verify code style after your editor reported style errors on the new files.

`lxml` is marked in `pyproject.toml` as a `spike` extra, **not** a runtime dependency, with a comment
recording that it must not be used as the production backend. Production needs only
`beautifulsoup4` + `tinycss2`.

---

## 2. Parser backend comparison (task 3)

Measured on `test_pages/incorrect.html`, whose `<html>` element is on line 3.

| Backend | Reports `sourceline`? | `sourcepos` value | What `sourcepos` means | Verdict |
|---|---|---|---|---|
| **`html.parser`** | **Yes** — 3 | 0 | Offset of the opening `<` | **Default backend** |
| `html5lib` | Yes — 3 | 25 | Offset of the closing `>` | Optional, with a caveat |
| `lxml` | **No** — `None` | `None` | — | **Must not be used** |

### Finding 2.1 — lxml discards source positions entirely (confirmed)

The caveat recorded in [ARCHITECTURE.md §4.2](ARCHITECTURE.md) from documentation is now verified
against lxml 6.2.1. It parses the document correctly but returns `sourceline is None` and
`sourcepos is None` for every element. Choosing it for speed would silently strip the location from
every finding the tool produces. Pinned by `test_lxml_backend_reports_no_source_positions`.

### Finding 2.2 — the two working backends disagree about `sourcepos` (new)

This was **not** anticipated in the architecture document, and it is the single most useful thing the
spike found.

```
line 3:  <html lang="ar" dir="ltr">
         ^                        ^
         |                        └── html5lib reports sourcepos = 25
         └── html.parser reports sourcepos = 0
```

`html.parser` points at the **start** of the tag; `html5lib` points at the **end**. Any code that
treated `sourcepos` as "the element's column" would be correct with one backend and wrong with the
other, and the error would be invisible — a plausible-looking column, silently pointing at the wrong
place.

**Consequence for the design:** `SourceMap` uses `sourceline` **only** and never reads `sourcepos`.
This is enforced in `attribute_of()` and documented in the module docstring. Pinned by three tests,
including `test_the_two_backends_disagree_about_sourcepos`, which fails loudly if a future version
makes them agree.

### Finding 2.3 — neither backend reports attribute positions (confirmed)

The only position-related attributes on a `Tag` are `sourceline` and `sourcepos`. There is no API for
"where is this element's `dir` attribute". Since BD-DIR-002, BD-DIR-003, and BD-UNI-002 all need to
point *inside* a tag, the `SourceMap` module is necessary rather than a nicety. Pinned by
`test_no_backend_exposes_attribute_positions`.

### Finding 2.4 — html5lib miscounts the first line when a BOM is present (new)

| Input | `html.parser` | `html5lib` |
|---|---|---|
| `incorrect.html` | line 3 ✅ | line 3 ✅ |
| `incorrect.html` with a UTF-8 BOM | line 3 ✅ | **line 2** ❌ |

With a leading `\ufeff`, html5lib reports the `<html>` element one line early. Files saved by Windows
editors frequently carry a BOM, so this would produce off-by-one line numbers on a realistic input
class. `html.parser` is unaffected.

Recorded as a **strict xfail** test (`test_html5lib_is_affected_by_a_utf8_bom`) rather than deleted:
if a future html5lib fixes the bug, the test fails and tells us the caveat can be removed.

### Finding 2.5 — both working backends are robust (confirmed)

| Input | `html.parser` | `html5lib` |
|---|---|---|
| Unclosed tags, bad nesting | No exception, correct line | No exception, correct line |
| CRLF line endings | Line 3 ✅ | Line 3 ✅ |

### Decision

**`html.parser` is the default backend.** It needs no third-party dependency, handles the BOM
correctly, is error-tolerant, and its `sourcepos` convention (tag start) is the more useful of the
two. `html5lib` stays available as an optional extra for cases needing strictly spec-conformant tree
construction, with the BOM caveat documented. `lxml` is excluded from production use.

---

## 3. tinycss2 verification (task 4)

**Result: fully adequate, with one implementation trap.**

| Question | Answer |
|---|---|
| Do qualified rules report a line? | Yes — `source_line` |
| Do declarations report line *and* column? | Yes — `source_line`, `source_column` |
| Are columns 1-based? | **Yes** — verified as `str.index(name) + 1` |
| Are columns counted in characters, not bytes? | **Yes** — an Arabic string earlier on the line does not shift later columns |
| Can logical and physical declarations be told apart with separate lines? | Yes — the data BD-CSS-006 needs |
| Does malformed CSS raise? | No — it yields `error` nodes that still carry `source_line` |
| Can inline `style=""` attributes be parsed? | Yes — `parse_blocks_contents` |

tinycss2's 1-based column convention was adopted for `SourceMap` too, so HTML and CSS findings are
consistent.

### Finding 3.1 — re-serialising an at-rule destroys its positions (new)

For `.avatar` nested inside a `@media` block, where the true file line is 12:

| Approach | Reported line |
|---|---|
| `parse_rule_list(at_rule.content, ...)` — reuse the token list | **12** ✅ |
| `parse_stylesheet(serialize(at_rule.content))` — serialise, re-parse | **2** ❌ |

Serialising resets positions to be relative to the fragment. The second form is the more obvious one
to write, and it produces plausible-looking but wrong line numbers for every declaration inside every
media query. Since responsive stylesheets are full of media queries, this would have been a
widespread, hard-to-notice defect.

**Consequence:** the CSS rules must descend into at-rules by passing the token list directly. Pinned
by `test_at_rule_contents_keep_original_positions_when_token_list_is_reused`, which asserts both the
right answer and the wrong one.

---

## 4. SourceMap prototype (tasks 5 and 6)

`src/bidi_checker/sourcemap.py`, ~210 lines, no dependencies beyond the standard library.

### API

| Member | Purpose |
|---|---|
| `Span` | A source region: `line`, `column`, `end_line`, `end_column` (1-based, inclusive end), `text` |
| `Attribute` | `name`, `full` (`dir="ltr"`), `name_span` (`dir`), `value` (`ltr`, or `None` if valueless) |
| `SourceMap(text)` | Built once per file from the raw decoded source |
| `.line_text(n)` / `.offset_of()` / `.position_of()` | Position conversions |
| `.find_tag(name, from_line)` | Locate an opening tag, which may span lines |
| `.attributes(tag_span)` | Parse all attributes of a tag, in order |
| `.find_attribute(tag, attr, from_line)` | The common case |
| `.attribute_of(bs4_tag, attr)` | The integration point — uses `tag.sourceline` only |
| `.snippet(span)` | Source line plus a caret underline |

### Acceptance case (task 6)

`test_pages/incorrect.html` line 3 — the BD-DIR-002 `lang`/`dir` conflict:

```
<html lang="ar" dir="ltr">
                ^^^^^^^^^
```

| Measurement | Result |
|---|---|
| BeautifulSoup locates `<html>` | line 3 |
| `dir` attribute, full span | line 3, columns **17–25**, text `dir="ltr"` |
| `dir` attribute, value span | line 3, columns **22–24**, text `ltr` |
| `lang` attribute, full span | line 3, columns **7–15**, value `ar` |
| `correct.html` (negative half) | `dir` value is `rtl` — no conflict |

Both halves of the conflict are locatable, which is what the rule needs to report a finding with
`relatedLocations`.

### Correction to ARCHITECTURE.md

The JSON example in [ARCHITECTURE.md §6.3](ARCHITECTURE.md) carried illustrative, unmeasured values
of `"column": 18, "endColumn": 27` for this attribute. The measured values are **17 and 25**. The
document has been corrected. No detection logic changed — only the example's numbers, which are now
measured rather than estimated and are asserted by a test.

### Edge cases handled (24 tests)

| Case | Handled |
|---|---|
| Attribute name appearing inside another attribute's *value* (`title='dir="rtl"' dir="ltr"`) | Finds the real one at column 22, not the decoy at 11 |
| Opening tag spanning several lines | Yes |
| `>` inside a quoted attribute value | Does not end the tag |
| Single-quoted, double-quoted, and unquoted values | Yes |
| Valueless attributes (`disabled`) | `value is None` |
| Whitespace around `=` | Yes |
| Uppercase `DIR="RTL"` | Matched case-insensitively; value case preserved (test plan DC-09) |
| Prefix collisions (`<p>` must not match `<picture>`) | Yes |
| Unterminated tag / unterminated quote | Returns a result; does not hang or raise |
| Arabic or Hebrew earlier on the same line | Columns still correct — characters, not bytes |
| CRLF vs LF | Identical columns |

### Known limitation of `snippet()`

The caret row is aligned by character count, which is correct arithmetically but **will not line up
visually** in a terminal when the line contains RTL text: the glyphs are laid out right-to-left while
the caret row runs left-to-right. The column numbers remain correct. This is inherent to marking
bidirectional text in a plain-text column, and it affects the terminal reporter only — the planned
web UI can highlight by character offset instead. Documented in the method's docstring. Worth
reporting to you because it is a real limitation of the Phase 1 text output that the Phase 2 React
UI will resolve.

---

## 5. UTF-8 output verification (task 7)

**The problem is real and was reproduced on this machine.**

```
$ python -c "print('حجز موعد')"
stdout encoding: cp1252
UnicodeEncodeError: 'charmap' codec can't encode characters in position 0-2:
character maps to <undefined>
```

Without a fix, the tool crashes when printing the very text it exists to analyse.

### The fix

`src/bidi_checker/console.py` — `configure_stdio()` reconfigures stdout and stderr to UTF-8 with
`errors="replace"`, so an un-encodable character degrades to a replacement character rather than
raising (NFR-03). `safe_text()` is the fallback for streams that cannot be reconfigured.

```
before: cp1252
after : utf-8
Arabic: حجز موعد
Hebrew: שלום
```

### Test results

| Case | Test | Result |
|---|---|---|
| A cp1252 stream genuinely cannot encode Arabic or Hebrew | `test_cp1252_stream_really_cannot_encode_rtl_text` | Pass — the premise holds |
| EN-01 — after `configure_stdio`, RTL text writes as UTF-8 | `test_configure_stdio_makes_rtl_output_writable` | Pass, for Arabic and Hebrew |
| Failure is reported for an unreconfigurable stream | `test_configure_stdio_reports_failure_it_cannot_change` | Pass |
| Fallback escapes rather than raising | `test_safe_text_escapes_when_the_stream_cannot_encode` | Pass |
| EN-02/EN-03 — JSON round-trips RTL unescaped (`ensure_ascii=False`) | `test_json_report_round_trips_rtl_text_unescaped` | Pass |
| EN-04 — columns count characters, not bytes | 3 tests in `test_sourcemap.py` and 1 in `test_css_positions.py` | Pass |
| Arabic in `test_pages/incorrect.html` loads uncorrupted | `test_rtl_text_survives_the_source_file_read` | Pass |

---

## 6. Test suite (task 8)

```
61 passed, 1 xfailed
```

| File | Tests | Covers |
|---|---|---|
| `tests/test_parser_backends.py` | 14 | Backend positions, `sourcepos` semantics, BOM, CRLF, malformed markup |
| `tests/test_css_positions.py` | 8 | tinycss2 lines/columns, at-rule nesting, malformed CSS, inline styles |
| `tests/test_sourcemap.py` | 24 | Acceptance case, position maths, tag/attribute parsing, Unicode columns |
| `tests/test_console_encoding.py` | 15 | cp1252 reproduction, the fix, the fallback, JSON round-trip |

Every finding in this document is pinned by at least one test, so a dependency upgrade that changes
the behaviour will fail the suite rather than silently alter line numbers.

The single `xfail` is the html5lib BOM bug (§2.4), marked `strict=True` so it fails if upstream fixes
it.

---

## 7. Problems encountered

| # | Problem | Resolution |
|---|---|---|
| 1 | **`sourcepos` means different things per backend** (§2.2) | `SourceMap` never reads `sourcepos`; pinned by tests |
| 2 | **html5lib off-by-one with a BOM** (§2.4) | `html.parser` chosen as default; recorded as a strict xfail |
| 3 | **Re-serialising an at-rule resets CSS positions** (§3.1) | Documented rule: pass the token list directly; pinned by a test asserting both behaviours |
| 4 | Default console cannot encode Arabic (§5) | `console.configure_stdio()`; reproduced and tested |
| 5 | One of my own tests asserted the wrong expected column for the decoy-attribute case | The implementation was correct; the assertion was fixed and made explicit about decoy vs real column |
| 6 | `pytest`'s `tmp_path` fixture fails with `PermissionError` on the system temp directory in this sandboxed environment | The one affected test now round-trips through an in-memory stream. Real-file reading is still covered by reading `test_pages/incorrect.html`. **Not a code defect** — worth re-testing with `tmp_path` when running outside the sandbox |
| 7 | Your editor reported ~40 `E501` line-too-long errors on the new files | `flake8` installed; all files reflowed to 79 columns; `flake8 src tests spike` is clean |

---

## 8. Limitations discovered or confirmed

| # | Limitation | Impact |
|---|---|---|
| L-S1 | Attribute positions must be recovered from raw text; a parser that normalises markup cannot provide them | `SourceMap` is a permanent component, not a stopgap |
| L-S2 | `SourceMap` re-scans raw text per lookup, so a pathological file with thousands of findings could be slow | Not measured; if it matters, cache per element. Deliberately not optimised yet |
| L-S3 | `SourceMap.attributes()` is a pragmatic scanner, not a spec-conformant HTML tokeniser | It handles the quoting cases that matter and never raises; exotic markup may give approximate columns. Consistent with limitation L4 already documented |
| L-S4 | Caret alignment in `snippet()` is visually wrong for RTL lines (§4) | Phase 1 text output only; the Phase 2 web UI resolves it |
| L-S5 | html5lib's BOM off-by-one | Avoid html5lib, or strip the BOM before parsing if it is ever used |
| L-S6 | Nothing here resolves the CSS cascade | Unchanged from X4; still stated in every report |

---

## 9. Files created and modified

### Created

| Path | Purpose |
|---|---|
| `pyproject.toml` | Package metadata, dependencies, pytest config (`pythonpath = ["src"]`) |
| `requirements-lock.txt` | Frozen versions (NFR-11) |
| `.gitignore` | Excludes `.venv/`, caches, generated reports |
| `src/bidi_checker/__init__.py` | Package root, exports `SourceMap`, `Span`, `Attribute` |
| `src/bidi_checker/sourcemap.py` | The SourceMap prototype |
| `src/bidi_checker/console.py` | UTF-8 console configuration (FR-25) |
| `spike/run_spike.py` | Runnable evidence script for this document |
| `tests/conftest.py` | Shared fixtures |
| `tests/test_parser_backends.py` | Backend comparison as assertions |
| `tests/test_css_positions.py` | tinycss2 verification |
| `tests/test_sourcemap.py` | SourceMap tests, including the acceptance case |
| `tests/test_console_encoding.py` | Encoding tests |
| `results/.gitkeep` | Keeps the existing output directory tracked |
| `docs/SPIKE_RESULTS.md` | This document |

### Modified

| Path | Change |
|---|---|
| `docs/ARCHITECTURE.md` | Spike findings folded in; the §6.3 example's column values corrected from estimated to measured |

### Untouched

`README.md`, `test_pages/correct.html`, `test_pages/incorrect.html`, `checker/checker.py`,
`docs/MVP_REQUIREMENTS.md`, `docs/DETECTION_RULES.md`, `docs/TEST_PLAN.md`. Nothing was deleted.

`checker/checker.py` (empty) is still in place. Per your decision 4, `src/bidi_checker/` is now the
package. The empty file can be deleted whenever you confirm — this spike did not remove it.

---

## 10. Recommended next step

**Implement the BD-DIR-002 vertical slice**, exactly as scheduled in
[TEST_PLAN.md §10](TEST_PLAN.md) step 4, now that steps 1–3's foundations are verified.

Concretely, the next increment is the smallest thing that turns located positions into a report:

1. `model/` — the `Finding`, `Severity`, and `Report` dataclasses from
   [ARCHITECTURE.md §6](ARCHITECTURE.md).
2. `context/unicode_bidi.py` — character classification over `unicodedata.bidirectional`, with the
   invisible-mark exclusion from test-plan cases UC-09/UC-10.
3. `rules/base.py` + `rules/registry.py` — the minimal rule protocol.
4. `rules/direction.py` — **BD-DIR-002 only**, plus its RTL-language table.
5. `reporting/json_report.py` and `reporting/text_report.py`.
6. `cli.py` — calling `configure_stdio()` first.

Done when `bidi-check test_pages/incorrect.html` prints the line-3 finding, emits schema-valid JSON,
exits non-zero, and `bidi-check test_pages/correct.html` reports zero errors and exits zero — MVP
success criteria 1 and 2.

Only then add the remaining 24 rules, building the clean corpus
([TEST_PLAN.md §4.2](TEST_PLAN.md)) ahead of each batch so precision stays a constraint rather than a
retrofit.
