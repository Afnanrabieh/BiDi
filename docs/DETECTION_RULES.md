# BiDi UI Checker — Detection Rules (v0.1)

| Field | Value |
|---|---|
| Document | Initial detection rule specification |
| Rule-set version | 0.1 |
| Date | 2026-12-19 |
| Status | Partly implemented — BD-DIR-001, BD-DIR-002, BD-DIR-003, BD-DIR-004, BD-UNI-001, BD-UNI-002 and BD-MIX-002 are built; the remaining 18 are specified, not implemented |
| Audience | Project supervisor / examiner, and whoever implements or extends the rule engine |

See [MVP_REQUIREMENTS.md](MVP_REQUIREMENTS.md) for scope and [TEST_PLAN.md](TEST_PLAN.md) for the
fixtures that must accompany each rule.

---

## 1. Severity model

Severity answers one question: **how certain is the tool that a human must act?**

| Severity | Meaning | Required confidence | Blocks CI by default |
|---|---|---|---|
| **Error** | A definite defect or a specification violation. A reasonable developer would call this a bug without further context. | High — the rule can rule out legitimate uses | Yes |
| **Warning** | A likely defect. Correct in some contexts, but the pattern is wrong far more often than right. | Medium | No |
| **Suggestion** | A maintainability or robustness improvement. The code may be perfectly correct today. | Low — context-dependent by nature | No |
| **Visual Review** | The tool cannot decide. A human should look at the rendered output. | Not a defect claim | No |

**Severity discipline (NFR-01).** A rule may only be an Error if its logic can distinguish a defect
from a deliberate choice. Everything in the physical-CSS category is therefore a Suggestion or a
Warning, never an Error — physical properties are legitimate in many designs. Pricing rules honestly
is the single most important decision in this document; a linter that cries wolf gets switched off.

### Confidence and false-positive risk

Beyond severity, each finding carries two further fields (FR-15), because two findings from the same
rule can deserve different trust:

- `confidence`: `0.0–1.0`, how strongly the evidence supports the finding.
- `falsePositiveRisk`: `low` | `medium` | `high`, from the rule's documented limitations.

Example: `BD-CSS-001` fires on `margin-left` in a stylesheet. If the same stylesheet contains no
`[dir="rtl"]` or `:dir()` counterpart rules anywhere, confidence is higher than if it does.

---

## 2. Rule index

| ID | Name | Severity | In MVP |
|---|---|---|---|
| **Direction declaration** | | | |
| [BD-DIR-001](#bd-dir-001) | Missing `dir` on `<html>` with RTL content | Error | Yes |
| [BD-DIR-002](#bd-dir-002) | `dir` contradicts `lang` | Error | Yes |
| [BD-DIR-003](#bd-dir-003) | Invalid `dir` value | Error | Yes |
| [BD-DIR-004](#bd-dir-004) | Direction declared below `<html>` only | Warning | Yes |
| [BD-DIR-005](#bd-dir-005) | Missing `lang` attribute | Suggestion | Yes |
| **Inheritance** | | | |
| [BD-INH-001](#bd-inh-001) | CSS `direction` contradicts the `dir` attribute | Warning | Yes |
| [BD-INH-002](#bd-inh-002) | Direction set in CSS only, not via `dir` | Warning | Yes |
| [BD-INH-003](#bd-inh-003) | Direction re-declared redundantly on a descendant | Suggestion | Yes |
| [BD-INH-004](#bd-inh-004) | `unicode-bidi` override or plaintext in use | Visual Review | Yes |
| **Mixed content and isolation** | | | |
| [BD-MIX-001](#bd-mix-001) | Opposite-direction runs in one element without isolation | Warning | Yes |
| [BD-MIX-002](#bd-mix-002) | Unknown-direction interpolated value not isolated | Warning | Yes |
| [BD-MIX-003](#bd-mix-003) | Neutral characters at a direction boundary | Visual Review | Yes |
| [BD-MIX-004](#bd-mix-004) | Email, URL, or path in RTL context without isolation | Warning | Yes |
| [BD-MIX-005](#bd-mix-005) | `<bdo>` used where `<bdi>` was likely intended | Warning | Yes |
| **Physical CSS** | | | |
| [BD-CSS-001](#bd-css-001) | Physical margin/padding on an inline-axis side | Suggestion | Yes |
| [BD-CSS-002](#bd-css-002) | `text-align: left` / `right` instead of `start` / `end` | Warning | Yes |
| [BD-CSS-003](#bd-css-003) | Physical `left` / `right` offsets on a positioned element | Warning | Yes |
| [BD-CSS-004](#bd-css-004) | `float: left` / `right` | Suggestion | Yes |
| [BD-CSS-005](#bd-css-005) | One-sided physical border or border-radius | Suggestion | Yes |
| [BD-CSS-006](#bd-css-006) | Logical and physical properties mixed on the same axis | Warning | Yes |
| [BD-CSS-007](#bd-css-007) | Direction-dependent transform or shadow | Visual Review | Yes |
| **Unicode controls** | | | |
| [BD-UNI-001](#bd-uni-001) | Deprecated embedding/override control characters | Warning | Yes |
| [BD-UNI-002](#bd-uni-002) | Override controls spoofing display order | Error | Yes |
| [BD-UNI-003](#bd-uni-003) | Unbalanced isolate controls | Error | Yes |
| [BD-UNI-004](#bd-uni-004) | Stray invisible directional marks | Suggestion | Yes |

Deferred rules are listed in §8.

---

## 3. Direction declaration rules

<a id="bd-dir-001"></a>
### BD-DIR-001 — Missing `dir` on `<html>` with RTL content

- **Severity:** Error · **Confidence:** high · **False-positive risk:** low
- **Category:** `direction-declaration`
- **Status: implemented** — `rules/direction.py` (`MissingRootDir`), 80 tests in
  `tests/test_rule_bd_dir_001.py`
- Both documented mitigations are implemented: an absolute threshold **and** a share of all strong
  characters. One condition was tightened beyond the specification — see
  "text that declares its own direction" below.
- **The predominance measure was investigated experimentally** and the findings are recorded under
  "Limitations and false positives" below, with the full comparison in
  [EXPERIMENT_BD-DIR-001.md](EXPERIMENT_BD-DIR-001.md). **No production behaviour changed as a
  result**: the rule still counts characters, and both thresholds are unchanged.

**Description.** The document contains strong right-to-left text but the root `<html>` element has no
`dir` attribute. Absent `dir`, the base direction defaults to `ltr`, so RTL paragraphs are aligned to
the wrong edge, neutral punctuation resolves against the LTR base, and scrollbar and UI affordance
placement is wrong.

**Detection logic.**
1. Extract all visible text nodes, excluding `<script>`, `<style>`, and comments.
2. Classify each character by Unicode bidi class. Count characters of class `R` or `AL`, **excluding
   the invisible directional marks and controls** (U+200E–U+200F, U+061C, U+202A–U+202E,
   U+2066–U+2069) — see limitation below.
3. If the strong-RTL count is at least `N` (default 3) **and** `<html>` carries no `dir` attribute
   **and** no CSS rule sets `direction` on `html`, `:root`, or `body`, emit a finding on the `<html>`
   element.

**As implemented.** The thresholds are `MIN_STRONG_RTL = 3` and `MIN_RTL_SHARE = 0.5`: the strong-RTL
count must reach 3 *and* exceed half of all strong characters, which is the mitigation this
document's own limitations section asks for. Two refinements were needed to make the rule
trustworthy at Error severity:

- **Text that declares its own direction is not counted.** The specification's condition names only
  `<html>` for the attribute but names `body` for CSS, which is an asymmetry: a `dir="rtl"` on
  `<body>` and a CSS `direction: rtl` on `body` declare the same thing. Characters inside any
  element carrying a valid `dir` (or a templated one) are therefore excluded from both counts. The
  misplaced-`dir` case is [BD-DIR-004](#bd-dir-004)'s to report, at Warning, and reporting it here
  as an Error would assert something false — that no base direction is declared.
- **A `dir` present but invalid does not silence the rule's sibling.** `<html>` *carrying* `dir` in
  any form, valid or not, stops this rule; an unusable value is reported by
  [BD-DIR-003](#bd-dir-003) rather than by both rules at once.

The CSS condition is evaluated against the HTML file's own `<style>` elements and the `style`
attribute of `<html>` and `<body>`, parsed with tinycss2
(`context/inline_css.py`). Stylesheets referenced by `<link>` are not loaded — see the limitations.

**Incorrect**

```html
<!DOCTYPE html>
<html lang="ar">
  <body>
    <h1>حجز موعد</h1>
  </body>
</html>
```

**Correct**

```html
<!DOCTYPE html>
<html lang="ar" dir="rtl">
  <body>
    <h1>حجز موعد</h1>
  </body>
</html>
```

**Does not trigger when.**
- `<html>` carries a `dir` attribute of any kind, including `dir="auto"`, `dir=""` and an invalid
  value. Only the *absent* attribute is this rule's defect.
- The strong-RTL character count is below 3, or is not a strict majority of all strong characters.
  An English page quoting one Arabic phrase keeps an `ltr` root, which is correct.
- Every right-to-left run sits inside an element that declares its own `dir`, including a `dir` on
  `<body>` or on a wrapper element.
- A `<style>` element or a `style` attribute sets CSS `direction` on `html`, `:root`, or `body`.
- The right-to-left characters are only invisible directional marks or controls (U+200E–U+200F,
  U+061C, U+202A–U+202E, U+2066–U+2069).
- The right-to-left text is only inside `<script>`, `<style>`, a comment, or an attribute value.
- The file is a fragment with no `<html>` element: there is no root to carry `dir`, and a fragment
  is normally embedded in a document whose root does.

**Limitations and false positives.**
- A page that is predominantly English but quotes a short Arabic phrase should **not** have
  `dir="rtl"` on the root. ~~The threshold `N` and a proportion check mitigate this~~ — **both are
  now implemented**, and the stronger protection is the exclusion of text that declares its own
  direction, since a deliberately quoted phrase is normally wrapped in `<span dir="rtl">`. The
  residual case is an Arabic phrase quoted in an English page with *no* markup around it and enough
  characters to form a majority of the page's strong text, which a very short English page can
  reach — and it is **measured, and a real false positive**: see "A false positive of the same
  origin" below. Fixture `clean_en_quoting_arabic.html` pins the well-formed case.
- **Stylesheets referenced by `<link>` are not loaded** (standing limitation 1: the cascade is not
  resolved). A page that declares its base direction only in an external stylesheet is reported.
  This is the main false positive the unresolved cascade causes, and the MVP cannot remove it
  without the CSS loading that Phase 2 brings. The in-document cases — `<style>` and `style` — are
  covered.
- **The rule's main false negative, measured.** An ordinary Arabic page carrying Latin brand names,
  product names or URLs can fall below the share threshold and be missed. A page of three Arabic
  phrases plus `Google Maps, WhatsApp, iPhone 15 Pro Max` counts 21 strong RTL characters against
  30 strong LTR ones — a share of `0.41` — and produces nothing, although it plainly needs
  `dir="rtl"`. Two further pages of the same shape measure `0.28` (Arabic headings against four
  Latin product names in a list) and `0.38` (the Hebrew counterpart). The behaviour is pinned by
  `test_an_arabic_page_full_of_latin_brand_names_is_missed`, which fails if it changes unnoticed.
- **A false positive of the same origin, measured.** A *short English* page carrying Arabic personal
  names is reported when it should not be. A three-item English attendee list with one Arabic name
  per item counts 30 strong RTL characters against 28 strong LTR ones — a share of `0.52` — and the
  rule speaks, although the page is English and needs no `dir="rtl"`; the Arabic names need
  *isolation* ([BD-MIX-001](#bd-mix-001), [BD-MIX-004](#bd-mix-004)), not a right-to-left root. The
  same effect makes the "English quoting Arabic" case above a measured false positive rather than a
  theoretical one: a two-element English page whose only other content is an Arabic proverb measures
  `0.68`. Both are pinned in `tests/test_experiment_bd_dir_001.py`.
- **Why the character count fails in *both* directions.** The share is computed over *characters*,
  so it weighs each language by how much room its text takes rather than by how much of the page is
  written in it. Arabic and Hebrew words are shorter in characters than their English glosses, and
  Latin brand names are long — so a handful of Latin names outvotes the Arabic prose around them
  (the false negative), while on a short page a few Arabic names outvote the English labels beside
  them (the false positive). The two failures are one failure: **character length is not what makes
  a page's direction.** Changing the threshold cannot fix this, because the error is in the unit,
  not in the tolerance.
- **The threshold is deliberately not loosened.** NFR-01 asks that a rule reporting Error be
  trustworthy when it speaks, and this project states that the missed detection is the better
  failure. A share of `0.3` would catch the brand-name page, and the measured case *against* making
  that change is recorded in [EXPERIMENT_BD-DIR-001.md](EXPERIMENT_BD-DIR-001.md) §2: on the
  experimental corpus a `0.3` threshold leaves two English pages that must not be reported sitting
  within `0.05` of the boundary (`0.257` and `0.275`), so its clean precision there is a margin of a
  few characters rather than a property of the measure.
- **Experimental evidence for a better measure — not adopted.** Six candidate measures were scored
  against a 30-page labelled corpus; the full comparison, corpus and threats to validity are in
  [EXPERIMENT_BD-DIR-001.md](EXPERIMENT_BD-DIR-001.md), reproduced by
  `python experiments/run_bd_dir_001.py`. Measuring the share by **text run** — one vote per maximal
  stretch of same-direction strong text, so `Google Maps, WhatsApp, iPhone 15 Pro Max` counts once
  rather than 30 times — measured as follows **on that corpus only**:

  | Measure | TP | FP | TN | FN | Precision | Recall | F1 |
  |---|---|---|---|---|---|---|---|
  | Character share, 0.50 — **what production does** | 9 | 1 | 16 | 4 | 0.900 | 0.692 | 0.783 |
  | Text-run share, 0.50 — **experimental, not adopted** | 11 | 0 | 17 | 2 | 1.000 | 0.846 | 0.917 |

  The run measure also separates the two classes about four times more widely (an overlap of `0.10`
  against `0.40`), which is the finding that matters: a measure whose classes overlap by `0.40`
  cannot be fixed by choosing a different threshold. **These numbers describe 30 hand-written pages
  and nothing else.** They rank the measures; they are not an estimate of accuracy on real web
  pages, the corpus and the candidate measures share an author, and roughly ±0.2 is the interval on
  a proportion drawn from 13 positive examples. **Recommendation: investigate text-run analysis
  further**, on a pre-registered corpus of **at least 100 labelled pages including real web pages**,
  before any production change. Two residual facts stand whichever measure is chosen: the Arabic
  page whose longest blocks are Latin product names is missed by *all six* measures, and a
  threshold change must not be bundled with a unit change, or a later regression cannot be
  attributed to either.
- An **exactly even** split of strong characters (share `0.5`) produces nothing, so a genuinely
  half-Arabic, half-English document with no `dir` is missed, for the same reason.
- RTL content injected by JavaScript at runtime is invisible to the analyser (limitation X3), so the
  rule under-reports on client-rendered pages.
- **Verified pitfall:** U+200F RIGHT-TO-LEFT MARK has bidi class `R` and U+061C ARABIC LETTER MARK has
  class `AL`. Without the exclusion in step 2, a page containing a single invisible mark and no
  Arabic at all is reported as RTL content. Fixture `clean_rlm_only_no_root_dir.html` is the
  regression test, and `context/unicode_bidi.py` performs the exclusion.
- Suppressible with `<!-- bidi-check-disable-next-line BD-DIR-001 -->` on the line before `<html>`.

---

<a id="bd-dir-002"></a>
### BD-DIR-002 — `dir` contradicts `lang`

- **Severity:** Error · **Confidence:** high · **False-positive risk:** low
- **Category:** `direction-declaration`
- **Status: implemented** — `rules/direction.py`, 61 tests in `tests/test_rule_bd_dir_002.py`
- **Reviewed and hardened in Phase 5.** See the limitations below: the language table no longer
  defaults to LTR, and `<bdo>` is out of scope.

**Description.** An element declares a language written right-to-left (`ar`, `he`, `fa`, `ur`, `ps`,
`sd`, `ug`, `yi`, `dv`, `ckb`, `nqo`, and their regional subtags) while declaring `dir="ltr"`, or the
reverse. The two attributes make contradictory claims about the same content. This is the single
highest-value rule in the set: it is nearly always a genuine bug, and it is exactly the pattern an AI
generator produces when it copies an LTR template and swaps the language.

**Detection logic.**
1. For each element carrying both `lang` and `dir`, take the primary language subtag of `lang`,
   lowercased. Skip `<bdo>`, whose purpose is overriding direction (see below).
2. Resolve its direction. Where `lang` carries an explicit script subtag (`az-Latn`, `ku-Arab`),
   the script subtag decides and overrides the language default. Otherwise look the primary
   subtag up in the RTL table, then the LTR table.
3. If the direction cannot be established — an unrecognised language, an unrecognised script,
   or a bi-script language with no script subtag — **emit nothing**. The rule reports Error, so
   it must stay silent wherever it cannot distinguish a defect from a deliberate choice.
4. If the resolved direction and the `dir` value disagree, emit a finding on the `dir` attribute.

**Incorrect**

```html
<html lang="ar" dir="ltr">
  <h1>حجز موعد</h1>
</html>
```

**Correct**

```html
<html lang="ar" dir="rtl">
  <h1>حجز موعد</h1>
</html>
```

**Limitations and false positives.**
- Legitimately mixed-script languages need the script subtag to disambiguate. `lang="az"` can be
  Latin or Arabic script; `lang="ku"` likewise. Treat these as *ambiguous* and emit at most a
  Suggestion rather than an Error, or require the script subtag.
  **Implemented as: require the script subtag.** `lang="az"` with no script subtag yields no
  finding at all, because neither `dir` value can be shown wrong — `az-Latn` is genuinely LTR and
  `az-Arab` genuinely RTL, so a Suggestion either way would be a false positive. With a script
  subtag present the rule fires normally at Error.
- ~~A right-to-left language **missing from the table** in `context/language.py` resolves to LTR
  by default, so `lang="<unlisted-rtl>" dir="rtl"` would be reported wrongly.~~
  **Fixed in Phase 5.** Resolution is now three-way: known RTL, known LTR, or *undetermined*. An
  unrecognised language yields no direction and therefore no finding. The defect was real and
  measured — `lang="syc"` (Classical Syriac) and the ISO 639-2 code `lang="heb"` were both
  reported as conflicts, with the finding's own message asserting the falsehood that they were
  "a left-to-right language". Three-letter ISO 639-2/639-3 codes for the RTL languages were added
  at the same time.
  The residual risk now runs the **safe** way: a left-to-right language missing from
  `LTR_LANGUAGES` costs a *missed* detection rather than a *wrong* Error, which is the trade
  NFR-01 asks for. Both tables remain the extension point.
- **`<bdo>` is out of scope** (Phase 5). `<bdo>` means "bidirectional override": a `dir` on it is
  an instruction about character order, not a claim about the language of its content, so a `dir`
  that disagrees with `lang` is what the element is *for*. This document already says as much
  under [BD-MIX-005](#bd-mix-005): "`<bdo>` is genuinely correct for demonstrating or forcing raw
  order." `<bdi>` is deliberately **not** excluded — it isolates a run without overriding it,
  and an explicit `dir` on it still declares that run's base direction, so a contradiction there
  is as real as on a `<span>`.
- `dir="auto"` is never treated as a contradiction: it defers to the content, so it makes no
  directional claim to contradict. An invalid `dir` value is left to BD-DIR-003.
- An element can legitimately declare an RTL `lang` with `dir="ltr"` when the content is a
  transliteration into Latin characters. This is rare; it justifies the suppression mechanism
  (FR-32) rather than weakening the rule. **In practice the script-subtag rule already covers the
  well-formed case**: `lang="ar-Latn" dir="ltr"` resolves to LTR and produces no finding. Only a
  transliteration tagged as bare `lang="ar"` still needs suppression, and since Phase 5 that
  suppression exists:

  ```html
  <!-- bidi-check-disable-next-line BD-DIR-002 -->
  <p lang="ar" dir="ltr">Ahlan wa sahlan</p>
  ```
- This rule triggers on `test_pages/incorrect.html` at line 3, which is the MVP acceptance case.

---

<a id="bd-dir-003"></a>
### BD-DIR-003 — Invalid `dir` value

- **Severity:** Error · **Confidence:** high · **False-positive risk:** low
- **Category:** `direction-declaration`
- **Status: implemented** — `rules/direction.py` (`InvalidDirValue`), 102 tests in
  `tests/test_rule_bd_dir_003.py`

**Description.** The `dir` attribute accepts only `ltr`, `rtl`, and `auto` (ASCII
case-insensitively). Any other value is ignored by the browser, which silently falls back to
inheritance — so the author believes direction is set when it is not. An empty `dir=""` is also
invalid.

**Why it matters.** Nothing in the rendered page reports the mistake. The element simply inherits
its parent's base direction, which on most pages is `ltr`, so an author who wrote `dir="right"` to
make an Arabic block read correctly sees exactly the layout they were trying to fix, with no error
anywhere to explain it. The defect also survives review, because the attribute *looks* present.

**Detection logic.** For every `dir` attribute, lowercase the value and compare against
`{ltr, rtl, auto}`. Report a mismatch, and include a suggestion for the nearest valid value when the
intent is obvious (`right` → `rtl`, `left` → `ltr`).

**As implemented.** The comparison is on the value exactly as the parser decodes it, lowercased and
not trimmed, because `dir` is an enumerated attribute and HTML matches its keywords exactly apart
from ASCII case — ` rtl ` really is invalid in a browser. When the trimmed value *is* a keyword the
finding says so explicitly, so the report does not read like a tool bug. The nearest-valid-value
table (`_NEAREST_VALID_DIR`) is deliberately small: `right`, `right-to-left`, `righttoleft`, `rl`,
`left`, `left-to-right`, `lefttoright`, `lr`, `automatic`. A wrong guess about intent is worse than
no guess, so anything else gets the three keywords listed instead.

**Incorrect**

```html
<div dir="right">نص عربي</div>
<div dir="">نص عربي</div>
```

**Correct**

```html
<div dir="rtl">نص عربي</div>
```

**Does not trigger when.**
- The value is `ltr`, `rtl`, or `auto` in any ASCII case — `dir="RTL"`, `dir="Auto"` (test plan
  DC-09, fixture `clean_dir_uppercase.html`).
- The value holds a template placeholder in any of the syntaxes listed under
  [BD-MIX-002](#bd-mix-002) — `{{ … }}`, `{% … %}`, `${ … }`, `<%= … %>`, `{ … }`, `%s`,
  `%(name)s`. The value a browser sees is substituted server-side and the tool cannot read it
  (`context/templating.py`, fixture `clean_dir_templated.html`).
- The element carries no `dir` attribute at all. A missing base direction is
  [BD-DIR-001](#bd-dir-001)'s concern.
- The attribute could not be located in the raw source. A finding with no position would be worse
  than none; the gap is recorded as a run diagnostic.

**Limitations.** None material. Four worth stating:
- A **template placeholder is exempt whatever it interpolates to**, so `dir="{{ x }}"` where `x` is
  always `"right"` is never reported. Exempting is the safe way to be wrong for an Error rule, and
  the tool genuinely cannot see the substituted value.
- The exemption patterns are generous by design, so a literal value that merely *looks* like a
  placeholder — `dir="{weird}"` — is also exempt. A false negative, not a false positive.
- `dir=" rtl "` is reported here *and*, where `lang` disagrees with the trimmed keyword, by
  BD-DIR-002, which trims before comparing. Both findings are true — the value is unusable, and the
  direction it was meant to express contradicts `lang` — but a reader sees two findings for one
  typo. Vanishingly rare in practice; recorded rather than papered over.
- A tag carrying the same attribute twice (`<p dir="rtl" dir="right">`) is read by the parser as
  the first value only, so the second is not examined.

---

<a id="bd-dir-004"></a>
### BD-DIR-004 — Direction declared below `<html>` only

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `direction-declaration`
- **Status: implemented** — `rules/direction.py` (`DirectionBelowRoot`), 83 tests in
  `tests/test_rule_bd_dir_004.py`, over the structural helpers in `context/direction.py`
  (34 further tests in `tests/test_context_direction.py`)
- **The gap below is now closed.** The markup this rule reports previously produced no finding at
  all. That paragraph is kept as the record of why BD-DIR-001 is shaped the way it is.

**Description.** Base direction is set on `<body>` or on a wrapper `<div>` rather than on `<html>`.
Content inside is ordered correctly, but anything outside that subtree is not: the viewport scrollbar
side, the default alignment of elements rendered outside the wrapper, and user-agent-rendered UI such
as dialogs and form controls at the document level. HTML's own guidance is to set base direction on
the root element.

**Detection logic.** If `<html>` has no `dir` and no CSS `direction` on `html`/`:root`, but a `dir`
attribute or a CSS `direction` declaration exists on `body` or on a descendant that contains the
majority of the document's text, emit a finding and suggest hoisting it to `<html>`.

**How [BD-DIR-001](#bd-dir-001) leaves room for it.** BD-DIR-001 excludes text that declares its own
direction from its counts, precisely so that a `dir` in the wrong place is reported here at Warning
rather than there as an Error. Before this rule existed that markup produced **no finding at all** —
the deliberate trade of silence rather than a wrong Error. That silence is now filled.

**Incorrect**

```html
<html lang="ar">
  <body dir="rtl">…</body>
</html>
```

**Correct**

```html
<html lang="ar" dir="rtl">
  <body>…</body>
</html>
```

**Limitations and false positives.** A deliberately LTR document containing one RTL region should set
`dir` on the region, not the root — that is correct and this rule must not fire. Distinguish the two
by checking whether the directed subtree holds most of the document's strong text. This heuristic is
the reason the rule is a Warning.

**Implementation notes.**

- **Four conditions, all required.** The root carries no `dir` *and* no CSS `direction` via `html`
  or `:root`; the document is predominantly right-to-left; a declaration below the root resolves to
  `rtl`; and that declaration's subtree holds more than half the document's strong text.
- **"Predominantly right-to-left" reuses BD-DIR-001's constants** — `MIN_STRONG_RTL = 3` and
  `MIN_RTL_SHARE = 0.5`, imported rather than restated — so the two rules share one definition and
  the hand-off between them is exact. The detection logic above does not name an RTL condition; it
  is taken from the rule's purpose, since without it every LTR page carrying `<body dir="ltr">`
  would earn a Warning.
- **Share is measured in strong characters**, over the same text nodes BD-DIR-001 reads, so
  `<script>` and `<style>` are excluded as code (EC-11) and the numerator and denominator agree.
  A nested run that overrides the direction still counts toward its ancestor's subtree: the
  question is what the outer declaration is the *base* direction for.
- **Several sibling declarations are summed**, and one finding is emitted at the first. This
  generalises "a descendant that contains the majority": two wrappers that between them cover the
  page are the same mistake as one that covers it, and neither holds a majority alone. The others
  appear as related locations, and `declarationCount` records how many there were.
- **Only the outermost declaration is a candidate.** A `dir` inside an already-directed subtree is
  a nested override, not a misplaced root declaration — [BD-INH-003](#bd-inh-003)'s concern — so
  `dir` sprayed onto every element yields one finding, not many.
- **Location.** At the misplaced `dir` attribute, which is the thing to move, with a related
  location on `<html>` where it belongs. For the CSS case there is no attribute to point at, so the
  finding sits on the `<body>` tag; locating the CSS declaration itself needs the style-block offset
  mapping that does not exist yet.
- **An invalid value is not a declaration.** `<body dir="right">` leaves the text undirected, so
  BD-DIR-001 reports it as an Error and [BD-DIR-003](#bd-dir-003) reports the value. This rule stays
  silent, and a test asserts that hand-off.

**Known false negatives.**

- **`dir="auto"` below the root is not reported.** `auto` makes no directional claim of its own —
  [BD-DIR-002](#bd-dir-002) skips it for the same reason — and it is chosen deliberately for content
  whose direction the author cannot know. But a predominantly RTL page using `<body dir="auto">`
  has exactly the root-level defect this rule describes, and it goes unreported. Decided before
  implementation and pinned by `test_dir_auto_below_the_root_is_silent_across_every_rule`, so the
  gap cannot close by accident.
- **CSS on a descendant other than `body`.** The detection logic allows a CSS `direction` on any
  majority-text descendant, but matching a class or id selector to an element needs the static
  selector matcher [BD-INH-001](#bd-inh-001) will bring, and cascade resolution is out of scope
  (X4). Only `body` as a selector subject, and `style` attributes, are covered. `body > div` is
  correctly *not* matched: its subject is the div.
- **Linked stylesheets are not loaded**, so a page declaring its direction only in an external
  stylesheet is invisible to both halves of this rule.

**Interaction with BD-DIR-001.** Where the misplaced declaration governs all of the page's RTL text,
BD-DIR-001 is silent and only this rule reports — the intended hand-off. Where RTL text sits
*outside* the directed subtree, most commonly an Arabic or Hebrew `<title>` in `<head>`, that text
really is undirected under an undeclared root, so BD-DIR-001 reports it as an Error and this rule
reports the misplaced declaration as a Warning. Both findings are true and name different defects:
the title is a concrete example of the text the misplaced `dir` fails to govern. Not duplication,
by the same reasoning as [BD-DIR-002](#bd-dir-002) and [BD-DIR-003](#bd-dir-003) co-firing on one
attribute.

**Overlap with BD-INH-002, which is not yet built.** A page declaring direction only through
`body { direction: rtl }` satisfies this rule *and* [BD-INH-002](#bd-inh-002) ("direction set in CSS
only, not via `dir`"). They make different points — below the root, versus in CSS rather than markup
— and both are true. When BD-INH-002 lands, the pair should be reviewed together to confirm the two
messages read as one story rather than as a repetition.

---

<a id="bd-dir-005"></a>
### BD-DIR-005 — Missing `lang` attribute

- **Severity:** Suggestion · **Confidence:** high · **False-positive risk:** low
- **Category:** `direction-declaration`

**Description.** `<html>` has no `lang`. This is an accessibility issue in its own right, but for
this tool it matters because `lang` is the primary signal for BD-DIR-002 and for several contextual
checks. Without it, the analyser must infer the expected direction from content alone and its
confidence drops across the board.

**Detection logic.** `<html>` lacks a non-empty `lang` attribute.

**Incorrect** → `<html dir="rtl">` **Correct** → `<html lang="ar" dir="rtl">`

**Limitations.** Reported once per document. Overlaps with general accessibility linters (X9); kept
because of its effect on this tool's own analysis, and reported as a Suggestion rather than a
Warning for that reason.

---

## 4. Inheritance rules

<a id="bd-inh-001"></a>
### BD-INH-001 — CSS `direction` contradicts the `dir` attribute

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `direction-inheritance`

**Description.** An element has `dir="rtl"` while a CSS rule that plausibly matches it sets
`direction: ltr`, or vice versa. Visually, CSS wins (the `dir` attribute maps to a presentational
hint that author CSS overrides), but `dir` is what the DOM, `:dir()` selectors, `<bdi>` resolution,
and assistive technology read. The two then disagree, which is how a page comes to *look* right and
*behave* wrong.

**Detection logic.**
1. Collect CSS `direction` declarations with their selectors.
2. Match selectors against elements using a static selector matcher, limited to simple selectors the
   MVP can evaluate without cascade resolution (tag, class, id, descendant, attribute).
3. Where a matched element also carries a contradicting `dir`, emit a finding on both locations.

**Incorrect**

```html
<div dir="rtl" class="panel">نص عربي</div>
<style>.panel { direction: ltr; }</style>
```

**Correct**

```html
<div dir="rtl" class="panel">نص عربي</div>
<style>.panel { /* direction inherited from dir="rtl" */ }</style>
```

**Limitations and false positives.** Without cascade resolution (X4) the tool does not know which
declaration actually wins, nor whether the rule sits inside an unmatched media query or a
`[dir="ltr"]`-scoped block that correctly applies only in the LTR case. Selectors beyond the
supported subset are skipped rather than guessed. This is a Warning, not an Error, for exactly these
reasons.

---

<a id="bd-inh-002"></a>
### BD-INH-002 — Direction set in CSS only, not via `dir`

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `direction-inheritance`

**Description.** Base direction is established with `direction: rtl` in CSS and nowhere expressed as
a `dir` attribute. The page renders correctly with styles applied, but the direction is invisible to
anything that reads the DOM: `:dir()` selectors, `<bdi>`/`dir="auto"` resolution, assistive
technology, copy-paste behaviour, and the page itself if CSS fails to load. HTML's guidance is
explicit that base direction belongs in markup, with CSS used for presentation.

**Detection logic.** A `direction` declaration exists for `html`, `:root`, or `body`, while the
corresponding element has no `dir` attribute. Emit one finding per document.

**Incorrect**

```html
<html lang="ar">
  <head><style>body { direction: rtl; text-align: right; }</style></head>
```

**Correct**

```html
<html lang="ar" dir="rtl">
  <head><style>/* direction comes from the markup */</style></head>
```

**Note.** This rule fires on `test_pages/correct.html`, which sets `direction: rtl` in CSS *and*
`dir="rtl"` on `<html>`. Because the attribute is present, the rule must **not** fire there — that
file is a negative-case fixture for this rule and the test suite must assert so.

**Limitations.** A component library that ships direction only through CSS may be doing so
deliberately. Reported as a Warning.

---

<a id="bd-inh-003"></a>
### BD-INH-003 — Direction re-declared redundantly on a descendant

- **Severity:** Suggestion · **Confidence:** high · **False-positive risk:** medium
- **Category:** `direction-inheritance`

**Description.** A descendant repeats the direction it already inherits (`dir="rtl"` inside an
`dir="rtl"` subtree, or `direction: rtl` on children of an RTL root). Harmless in itself, but it is
a maintenance hazard: when the ancestor's direction changes, these stale declarations silently keep
the old value. In AI-generated code this pattern appears as `dir="rtl"` sprayed onto every element.

**Detection logic.** Walk the `dir` chain. Report an element whose `dir` equals its nearest directed
ancestor's `dir`, where neither value is `auto`.

**Incorrect**

```html
<body dir="rtl">
  <div dir="rtl"><p dir="rtl">نص</p></div>
</body>
```

**Correct**

```html
<body dir="rtl">
  <div><p>نص</p></div>
</body>
```

**Limitations and false positives.** Redundancy is deliberate and *correct* in a reusable component
that must not depend on its host's direction, and in HTML fragments that may be embedded anywhere.
This is why the rule is a Suggestion. It should be suppressed by default inside elements that look
like component roots (e.g. custom elements, `[data-component]`) — a refinement to decide during
implementation.

---

<a id="bd-inh-004"></a>
### BD-INH-004 — `unicode-bidi` override or plaintext in use

- **Severity:** Visual Review · **Confidence:** high (detection) · **False-positive risk:** low
- **Category:** `direction-inheritance`

**Description.** The stylesheet uses `unicode-bidi: bidi-override`, `isolate-override`, or
`plaintext`. These change how the Unicode Bidirectional Algorithm treats the element's content and
are correct only in narrow cases (a code viewer, a deliberate reversal demo, a text editor rendering
raw order). Used casually — often to "fix" a reordering symptom — they break ordering for any other
content.

**Detection logic.** Report any `unicode-bidi` declaration whose value is `bidi-override`,
`isolate-override`, or `plaintext`. Do **not** report `isolate` or `embed`: `isolate` is the modern
recommended value and is usually the right answer.

**Incorrect (as a general fix)**

```css
.user-name { unicode-bidi: bidi-override; }
```

**Correct (isolation, not override)**

```css
.user-name { unicode-bidi: isolate; }
```

**Limitations.** The tool cannot judge intent, so this is a Visual Review prompt, not a defect claim.
`plaintext` in particular is legitimate and useful for displaying user-authored text of unknown
direction — the message should say so rather than imply a bug.

---

## 5. Mixed content and isolation rules

<a id="bd-mix-001"></a>
### BD-MIX-001 — Opposite-direction runs in one element without isolation

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `mixed-content`

**Description.** An element's text contains both strong LTR (`L`) and strong RTL (`R`/`AL`) runs with
no isolation around the minority run. The Unicode Bidirectional Algorithm resolves neutral characters
at the boundary against the base direction, so punctuation, brackets, and spaces adjacent to the
embedded run can move to the wrong end of it.

**Detection logic.**
1. For each element whose text content is a leaf (no element children with their own text), segment
   the text into runs by bidi class.
2. If both an `L` run and an `R`/`AL` run are present, and the minority run is not wrapped in `<bdi>`,
   `<span dir="…">`, an element with `unicode-bidi: isolate`, or isolate controls (U+2066–U+2069),
   emit a finding.
3. Raise confidence when a neutral character sits directly on the boundary between the two runs
   (which is the condition that actually produces visible misordering) — this is the overlap with
   BD-MIX-003.

**Incorrect**

```html
<p dir="rtl">المستخدم: John Smith (مدير)</p>
```

**Correct**

```html
<p dir="rtl">المستخدم: <bdi>John Smith</bdi> (مدير)</p>
```

**Limitations and false positives.** Many mixed strings render correctly without isolation — a single
embedded Latin word in the middle of an Arabic sentence, with no adjacent neutrals, is fine. Without
running the UBA the tool cannot tell which. Two mitigations: implement step 3 so boundary-adjacent
neutrals drive confidence, and consider implementing a reference UBA pass in a later phase so the
rule can report *predicted* reordering rather than a risk pattern. That would be the single largest
precision gain available to this project.

---

<a id="bd-mix-002"></a>
### BD-MIX-002 — Unknown-direction interpolated value not isolated

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** low
- **Category:** `mixed-content`
- **Status: implemented** — `rules/mixed.py` (`UnisolatedInterpolation`), 142 tests in
  `tests/test_rule_bd_mix_002.py` and 68 in `tests/test_interpolation.py`, over the placeholder
  locator in `context/interpolation.py` and `SourceMap.find_text`

**Description.** A template placeholder sits in a text node without isolation. The direction of what
gets substituted is unknown at authoring time — a user name, a city, a product title — so it may be
LTR or RTL. Unisolated, a user-supplied RTL name inside an LTR sentence (or the reverse) reorders the
surrounding punctuation. This is the canonical case `<bdi>` was added to HTML for, and it is a common
real-world defect class because it only manifests for some users' data.

**Detection logic.** Match common interpolation syntaxes in text nodes — `{{ … }}`, `{ … }`,
`${ … }`, `%s`, `%(name)s`, `<%= … %>`, `{% … %}` — and report any occurrence not enclosed by
`<bdi>`, an element with an explicit `dir` (including `dir="auto"`), or isolate controls.

*As implemented*, in the order the checks run:

1. **Match and merge.** The syntaxes are the ones `context/templating.py` already holds, shared with
   BD-DIR-003's attribute exemption. They overlap by construction — the generous `{ … }` form
   matches *inside* the others, so `{{ userName }}` matches twice and `{% … %}` matches twice at the
   same offsets. Matches are sorted by start offset, longest first at equal starts, and any match
   **fully contained** in one already accepted is discarded, so one placeholder yields one finding.
2. **Isolate controls first.** A placeholder counts as isolated when an isolate initiator
   (U+2066 LRI, U+2067 RLI, U+2068 FSI) is open where it starts and does not close before it ends.
   The check is **per offset, inside the placeholder's own text node**: an isolate that closes
   earlier in the node, one that opens later, a lone U+2069 PDI, or a control in a sibling text node
   does not silence anything.
3. **Then a wrapper element.** The nearest ancestor that is `<bdi>`, or that carries a usable
   explicit `dir`, is the candidate. `<bdi>` needs no `dir`; `ltr`, `rtl` and `auto` count in any
   ASCII case; a value the tool cannot read because it is itself templated counts, since suppressing
   is the safe way to be wrong; an **invalid** value does not count, because HTML's user-agent
   stylesheet maps only `[dir=ltr i]`, `[dir=rtl i]` and `[dir=auto i]` to `unicode-bidi: isolate`
   and a browser ignores the rest. A `<bdo>` carrying a valid `dir` **is** a boundary: it isolates
   its content from the surroundings, and choosing it where `<bdi>` was meant is
   [BD-MIX-005](#bd-mix-005)'s finding, not this rule's.
4. **The wrapper must not be carrying the sentence.** Read literally, "not enclosed by … an element
   with an explicit `dir`" exempts this rule's own Incorrect example, whose `<p>` carries
   `dir="rtl"`. That `dir` isolates the paragraph from its *siblings*; it does nothing for the
   Arabic sentence sharing the paragraph with the placeholder. So the candidate's whole **isolation
   scope** is measured: every text node in its subtree, minus the text of any descendant that is
   itself a boundary (that text belongs to the nested scope), minus every placeholder span. If any
   strong directional character remains, the candidate is carrying a sentence and the placeholder is
   **not** isolated.
5. **Confidence, not a gate.** The rule runs on left-to-right pages too — an RTL name inside an LTR
   sentence is half of the defect the description names — so there is no base-direction
   precondition. Confidence is `0.60` where the document holds strong right-to-left text or an
   ancestor declares `dir="rtl"`, and `0.40` where it holds neither; `0.20` is subtracted when the
   placeholder names direction-neutral-looking data (next paragraph).

**Direction-neutral names.** A placeholder is read as naming neutral data when any of its identifier
*words* is one of `count`, `total`, `num`, `qty`, `index`, `id`. The tokenisation is: take every run
matching `[A-Za-z_][A-Za-z0-9_]*` (everything else — the delimiters of all seven syntaxes, `.`, `|`,
parentheses, whitespace — separates), split each run at underscores, split each part at camel-case
boundaries, and lower-case the result. So `{{ account_id }}` → `account`, `id` and `{{ itemCount }}`
→ `item`, `count` are both neutral, while `{{ idiom }}` → `idiom` is not: the match is by word, not
by substring. It **lowers confidence and never exempts** — the specification says "lower confidence",
and the tool cannot read the substituted value's type.

**Where the finding points.** At the placeholder itself, not at the element. No parser backend
records a position for a *string* — only for elements — so the placeholder is located by searching
the raw source for it (`SourceMap.find_text`), with every candidate offset checked against the
regions `context/control_scan.py` lexes so that an identical placeholder in a comment, an attribute
value or a `<script>` body is never the occurrence reported. A monotonic cursor over the
document-ordered text nodes gives two identical placeholders on one line two distinct columns.

**Incorrect**

```html
<p dir="rtl">أهلاً، {{ userName }}! لديك 3 رسائل.</p>
```

**Correct**

```html
<p dir="rtl">أهلاً، <bdi>{{ userName }}</bdi>! لديك 3 رسائل.</p>
```

`dir="auto"` on the wrapper is an acceptable alternative: it sets the wrapper's direction from the
first strong character of the substituted value.

**Limitations and false positives.**

- A placeholder known to hold direction-neutral data — an integer count, an ISO date, an enum —
  needs no isolation, and the tool cannot know the value's type. A neutral-looking *name* lowers
  confidence, as above, but the finding is still made.
- **Literal braces in prose** (`use {braces} like this`) are misread as interpolation. Named by this
  rule's specification, and a consequence of sharing the pattern list with BD-DIR-003: narrowing the
  `{ … }` form to quieten a Warning rule would move an Error rule's exemption boundary, which is the
  worse trade. Pinned by `test_prose_with_literal_braces_is_reported`.
- **`<bdi>Hello {{ name }}</bdi>` is reported**, because `Hello` is strong text sharing the
  wrapper's isolation scope. The `<bdi>` does isolate the whole run from the surrounding sentence,
  so this is a true false positive; it is the cost of the step-4 discriminator that makes the rule
  fire on its own Incorrect example at all, and the markup is one authors rarely write (`Hello
  <bdi>{{ name }}</bdi>` is the ordinary form). Pinned by
  `test_a_bdi_carrying_other_strong_text_does_not_isolate`.
- **Placeholders in attribute values are not reported** — `alt`, `title`, `placeholder`,
  `aria-label`. The specification scopes the rule to text nodes. A false negative, and `dir="…"` is
  separately BD-DIR-003's exemption, so the two rules do not disagree.
- **CSS `unicode-bidi: isolate` is not recognised as isolation.** This rule's detection logic names
  three mechanisms and that is not among them, and the MVP resolves no per-element CSS in any case
  (standing limitation 1). A page isolating in CSS alone is reported.
- **A `<bdo dir="…">` around a placeholder is not reported**, by design, until BD-MIX-005 exists to
  report it properly. A known false negative with a named owner.
- **A placeholder whose source form differs from its parsed form is skipped**, not reported at an
  approximate position. BeautifulSoup decodes entities, so `{{ a &amp; b }}` in the file is
  `{{ a & b }}` in the tree and no literal search can place it. A rule has no channel for a
  diagnostic — `Rule.check` yields findings only — and a finding with no position would be worse
  than none, which is the precedent BD-DIR-003 set.
- **`<title>`, `<textarea>` and `<option>` are in scope but cannot take a wrapper**, since they
  admit no child elements. The finding is still actionable: its suggestion names `dir` on the
  element itself for `<textarea>` and `<option>`, and the isolate controls U+2068 FSI / U+2069 PDI
  for `<title>`, where no markup is possible at all.
- **Volume on templated left-to-right pages.** With no base-direction gate, an ordinary English
  template yields one Warning per placeholder. Priced at `0.40` confidence rather than suppressed;
  if a measured corpus shows the volume is unacceptable, the answer is the grouped reporting
  [BD-CSS-001](#bd-css-001) already uses, not a silent change of scope.

---

<a id="bd-mix-003"></a>
### BD-MIX-003 — Neutral characters at a direction boundary

- **Severity:** Visual Review · **Confidence:** low–medium · **False-positive risk:** high
- **Category:** `mixed-content`

**Description.** A neutral character — `.`, `,`, `:`, `!`, `?`, `(`, `)`, `-`, `"` — sits between runs
of opposite direction, or at the start or end of a run whose direction differs from the base. The
UBA resolves it against the base direction, so it is displayed at the opposite end from where the
author wrote it. This is the "the exclamation mark moved to the front of the sentence" class of bug
and it is the hardest for a non-RTL-reading developer to spot.

**Detection logic.** Within a text node, locate maximal neutral sequences (classes `ON`, `CS`, `ET`,
`ES`, `WS`) whose preceding and following strong characters have different directions, **or** which
are at a text-node edge where the adjacent strong direction differs from the element's resolved base
direction. Report the position with the exact characters involved.

**Incorrect**

```html
<p dir="rtl">هل أنت متأكد؟ (yes/no)</p>
```

Here the parentheses surround an LTR run inside an RTL paragraph; their rendered positions are
resolved against the RTL base, and the group can appear reversed relative to the author's intent.

**Correct**

```html
<p dir="rtl">هل أنت متأكد؟ <bdi>(yes/no)</bdi></p>
```

**Limitations and false positives.** This is the noisiest rule in the set. A great many
boundary-adjacent neutrals render exactly as intended. It exists as **Visual Review** precisely so it
never blocks anything, and it should be **off by default** in the MVP, enabled by `--strict`. Its real
purpose is to produce a reviewable list of places to eyeball, and to serve as evidence for whether a
future UBA-simulation pass is worth building.

---

<a id="bd-mix-004"></a>
### BD-MIX-004 — Email, URL, or path in RTL context without isolation

- **Severity:** Warning · **Confidence:** medium–high · **False-positive risk:** medium
- **Category:** `mixed-content`

**Description.** An email address, URL, file path, phone number, or version string appears in RTL
context without isolation. These strings are dense in neutral and weak characters — `@`, `.`, `/`,
`:`, `-`, `+`, digits — and their segments reorder against an RTL base. The result is a
visually mangled, sometimes unusable, address: a URL whose path appears before its host, or a phone
number whose `+` prefix jumps to the trailing end.

**Detection logic.** In any text node whose resolved base direction is `rtl`, match:
- email: `\S+@\S+\.\S+`
- URL: `(https?://|www\.)\S+`
- path: `(/[\w.-]+){2,}` or a Windows drive path
- phone: `\+?[\d][\d\s\-().]{6,}`
- version: `\bv?\d+\.\d+(\.\d+)*\b`

Report matches not enclosed by `<bdi>`, `<code>`/`<kbd>`/`<samp>` carrying an explicit `dir="ltr"`,
an element with `dir`, or isolate controls. A bare `<code>` does **not** isolate — it has no
directional behaviour of its own — so it must not count as mitigation.

**Incorrect**

```html
<p dir="rtl">راسلنا على support@example.com للمساعدة.</p>
<p dir="rtl">الهاتف: +972-3-1234567</p>
```

**Correct**

```html
<p dir="rtl">راسلنا على <bdi dir="ltr">support@example.com</bdi> للمساعدة.</p>
<p dir="rtl">الهاتف: <bdi dir="ltr">+972-3-1234567</bdi></p>
```

**Limitations and false positives.** The regexes will match non-addresses — a sentence containing
`@mention`, a decimal number read as a version, an Arabic-digit phone number that is correctly
RTL-ordered. Numbers written in Arabic-Indic digits (class `AN`, verified: U+0660 is `AN`) behave
differently from European digits (class `EN`) and should lower confidence rather than raise it.

---

<a id="bd-mix-005"></a>
### BD-MIX-005 — `<bdo>` used where `<bdi>` was likely intended

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `mixed-content`

**Description.** `<bdo>` **overrides** character order; `<bdi>` **isolates** a run while leaving its
internal order to the algorithm. The names are similar and the wrong one is chosen frequently.
`<bdo>` around user-supplied or mixed content forces every character into one direction, which
visibly reverses text.

**Detection logic.** Report a `<bdo>` whose content contains strong characters of both directions, or
contains an interpolation placeholder (BD-MIX-002), and suggest `<bdi>`.

**Incorrect**

```html
<span>المستخدم: <bdo dir="ltr">{{ userName }}</bdo></span>
```

**Correct**

```html
<span>المستخدم: <bdi>{{ userName }}</bdi></span>
```

**Limitations.** `<bdo>` is genuinely correct for demonstrating or forcing raw order. A `<bdo>` over
single-direction static content is not reported.

---

## 6. Physical CSS rules

> **Framing for the whole category.** A physical property is not a bug. `margin-left` on an element
> that must sit left in every language is correct. These rules detect *direction-sensitive* physical
> properties and are priced as Suggestions and Warnings accordingly, per NFR-01.

### Shared context analysis

Before emitting any finding in this category, the analyser computes two context signals that modify
confidence:

| Signal | Effect |
|---|---|
| The stylesheet contains `[dir="rtl"]`, `[dir=rtl]`, `:dir(rtl)`, `html[dir]`, or an RTL-scoped block | **Lower** confidence substantially — the author is handling RTL explicitly, possibly for this very declaration |
| A counterpart declaration for the mirrored side exists under an RTL-scoped selector | **Suppress** the finding — the physical property is being mirrored deliberately |
| The document has no RTL content and no `dir="rtl"` anywhere | **Lower** confidence — this may be an LTR-only page where the concern is hypothetical |
| The declaration sets a direction-sensitive side and the document *is* RTL | **Raise** confidence |

<a id="bd-css-001"></a>
### BD-CSS-001 — Physical margin/padding on an inline-axis side

- **Severity:** Suggestion · **Confidence:** low–medium · **False-positive risk:** high
- **Category:** `physical-css`

**Description.** `margin-left`, `margin-right`, `padding-left`, `padding-right` are defined relative
to the screen, not to text flow. In an RTL layout the spacing they create appears on the wrong side —
an avatar's gap, a list indent, an icon's offset. The logical equivalents
(`margin-inline-start`/`-end`, `padding-inline-start`/`-end`) flip automatically with direction.

**Detection logic.** Report declarations whose property is one of the four, applying the shared
context analysis above. Do **not** report `margin-top`/`-bottom` or `padding-top`/`-bottom`: the block
axis is unaffected by horizontal direction. Do **not** report the shorthands `margin`/`padding` — in
a four-value shorthand the horizontal components are physical too, but reporting every shorthand in
every stylesheet is unacceptably noisy; that refinement is deferred (§8).

**Incorrect (for a direction-sensitive gap)**

```css
.avatar { margin-right: 12px; }
.list-item { padding-left: 24px; }
```

**Correct**

```css
.avatar { margin-inline-end: 12px; }
.list-item { padding-inline-start: 24px; }
```

**Limitations and false positives.** This rule *will* fire on correct code — spacing that is meant to
be physical, decorative offsets, and elements positioned against a fixed viewport edge. It is a
Suggestion and must never gate CI. Report it grouped and counted ("14 physical inline-axis
declarations") rather than as 14 separate top-level findings, so it informs rather than floods.

---

<a id="bd-css-002"></a>
### BD-CSS-002 — `text-align: left` / `right` instead of `start` / `end`

- **Severity:** Warning · **Confidence:** medium–high · **False-positive risk:** low
- **Category:** `physical-css`

**Description.** `text-align: left` pins text to the screen's left edge regardless of direction, so
RTL text is aligned away from its reading edge — one of the most immediately visible RTL defects.
`start` and `end` follow the text direction. This rule is priced above BD-CSS-001 because
`text-align` is almost always *intended* to follow reading direction; the physical value is far more
often an oversight than a decision.

**Detection logic.** Report `text-align` declarations with value `left` or `right`, applying the
shared context analysis. `center` and `justify` are direction-independent and are not reported.

**Incorrect**

```css
body { direction: rtl; text-align: right; }
.caption { text-align: left; }
```

**Correct**

```css
body { text-align: start; }
.caption { text-align: start; }
```

**Limitations and false positives.** Right-aligning a numeric table column is correct and physical by
intent. `text-align: right` inside an already-RTL block is *redundant* rather than wrong, which is a
weaker finding — the message should distinguish "wrong side" from "redundant", as in
`test_pages/correct.html`, where `text-align: right` under `direction: rtl` is redundant but harmless.

---

<a id="bd-css-003"></a>
### BD-CSS-003 — Physical `left` / `right` offsets on a positioned element

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `physical-css`

**Description.** `left` / `right` on a positioned element, and physical `inset` components, place it
against a screen edge. Badges, close buttons, dropdown arrows, tooltips, and drawer panels placed
this way stay on the same screen side in RTL, where they belong on the mirrored side.
`inset-inline-start` / `-end` flip correctly.

**Detection logic.** Report `left`/`right` declarations in a rule block that also establishes
positioning (`position: absolute|fixed|relative|sticky`), or where positioning cannot be determined.
Lower confidence when positioning is absent from the block, since `left`/`right` on a static element
has no effect.

**Incorrect**

```css
.close-button { position: absolute; right: 8px; top: 8px; }
```

**Correct**

```css
.close-button { position: absolute; inset-inline-end: 8px; top: 8px; }
```

**Limitations.** Elements anchored to a physical viewport edge — a cookie banner, a
scroll-to-top button — may legitimately be physical. Without cascade resolution, the positioning
check sees only the same rule block, not inherited or other-block declarations.

---

<a id="bd-css-004"></a>
### BD-CSS-004 — `float: left` / `right`

- **Severity:** Suggestion · **Confidence:** low–medium · **False-positive risk:** high
- **Category:** `physical-css`

**Description.** `float: left|right` is physical. `inline-start` / `inline-end` are the logical
values. Floats are also often a sign of pre-flexbox layout, in which case the surrounding layout is
likely to have other mirroring problems worth a look.

**Incorrect** → `.sidebar { float: left; }` **Correct** → `.sidebar { float: inline-start; }`

**Limitations and false positives.** Browser support for logical `float` values is good in current
browsers but thinner than for logical margins; a project with wide legacy support requirements may
deliberately keep physical floats with an RTL override. Combined with the high legitimate-use rate,
this stays a Suggestion. Verify current support before asserting it in the finding message.

---

<a id="bd-css-005"></a>
### BD-CSS-005 — One-sided physical border or border-radius

- **Severity:** Suggestion · **Confidence:** low · **False-positive risk:** high
- **Category:** `physical-css`

**Description.** `border-left`, `border-right`, `border-top-left-radius` and friends produce
asymmetric decoration — an accent bar on a quote, a tab's rounded leading corners, a
segmented-control end cap. These read as "leading" and "trailing" and should mirror.
`border-inline-start`, `border-start-start-radius`, etc. do so.

**Incorrect** → `.quote { border-left: 4px solid; }`
**Correct** → `.quote { border-inline-start: 4px solid; }`

**Limitations.** Purely decorative asymmetry may be intentional. The logical border-radius longhands
(`border-start-start-radius` and siblings) are less widely known and their naming is confusing; the
finding message must spell the mapping out rather than just naming the property.

---

<a id="bd-css-006"></a>
### BD-CSS-006 — Logical and physical properties mixed on the same axis

- **Severity:** Warning · **Confidence:** high · **False-positive risk:** low
- **Category:** `physical-css`

**Description.** The same rule block sets both a logical and a physical property on the inline axis —
`margin-inline-start` together with `margin-left`, say. Which wins depends on source order and
specificity, and the outcome differs between LTR and RTL, so the element's spacing is inconsistent
across directions. This is a strong signal of a partially completed RTL migration, and unlike the
other rules in this category it points at a genuine inconsistency rather than a stylistic choice —
hence the higher severity.

**Detection logic.** Within one declaration block, detect a logical inline-axis property and a
physical property that can resolve to the same side (`margin-inline-start` with `margin-left` or
`margin-right`, and so on). Report both declarations with their line numbers.

**Incorrect**

```css
.card { margin-inline-start: 16px; margin-left: 8px; }
```

**Correct**

```css
.card { margin-inline-start: 16px; }
```

**Limitations.** A physical declaration may be a deliberate fallback for an old browser that does not
understand the logical property. In that case the physical one must come **first**; if the physical
declaration follows the logical one, the fallback reading is not available and confidence should be
raised.

---

<a id="bd-css-007"></a>
### BD-CSS-007 — Direction-dependent transform or shadow

- **Severity:** Visual Review · **Confidence:** low · **False-positive risk:** high
- **Category:** `physical-css`

**Description.** `transform: translateX()`, `rotate()`, `scaleX(-1)`, horizontal `box-shadow` and
`text-shadow` offsets, and horizontal `background-position` are all expressed in screen coordinates
and do not mirror with direction. A chevron rotated to point "forward", a shadow cast from the
leading edge, or a sprite offset will be wrong in RTL.

**Detection logic.** Report `transform` values containing `translateX`, `translate(` with a non-zero
first argument, `rotate`, `skewX`, or `scaleX`; `box-shadow`/`text-shadow` with a non-zero horizontal
offset; and `background-position` with a horizontal keyword or non-centre percentage. Report as a
grouped review list, not as individual findings.

**Incorrect (as a forward-pointing chevron)**

```css
.chevron-next { transform: rotate(0deg); }
```

**Correct**

```css
.chevron-next { transform: rotate(0deg); }
[dir="rtl"] .chevron-next { transform: rotate(180deg); }
```

**Limitations and false positives.** The great majority of transforms are direction-independent —
hover lifts, scale animations, vertical translations. The tool cannot tell which convey direction.
This rule is **off by default** and exists to generate a review checklist. Correct icon mirroring is
genuinely a visual question and belongs to the Phase 3 browser-based analysis (X1).

---

## 7. Unicode bidirectional control character rules

> Character classes in this section were verified against the Unicode 16.0.0 data in the Python
> standard library present in this workspace.

<a id="bd-uni-001"></a>
### BD-UNI-001 — Deprecated embedding/override control characters

- **Severity:** Warning · **Confidence:** high · **False-positive risk:** low
- **Category:** `unicode-controls`
- **Status: implemented** — `rules/unicode_controls.py` (`LegacyBidiControls`), 71 tests in
  `tests/test_rule_bd_uni_001.py`, over the shared scanner in `context/control_scan.py`
  (87 further tests in `tests/test_control_scan.py`)
- **Literal codepoints only.** The escaped forms (`&#x202E;`, CSS `\202e`) are
  [BD-UNI-002](#bd-uni-002)'s, whose limitations require them and which test plan EC-10 names as the
  entity-decoding rule. This rule's own detection logic is specified against "raw file bytes,
  decoded", so it is implemented against the decoded characters and nothing else.

**Description.** The source contains U+202A LRE, U+202B RLE, U+202D LRO, U+202E RLO, or U+202C PDF.
These are the legacy embedding and override controls; Unicode now directs authors to the isolate
controls (U+2066 LRI, U+2067 RLI, U+2068 FSI, U+2069 PDI), which do not let an embedded run affect
the ordering of text around it. Embeddings also nest fragilely and are invisible in an editor, so an
unbalanced one silently breaks every following paragraph.

**Detection logic.** Scan raw file bytes, decoded, for the five codepoints. Report each with its line,
column, and codepoint name. Scan the whole file including attribute values and comments.

**Incorrect** — `<p>النص\u202Breversed text\u202C</p>`
**Correct** — `<p>النص<bdi>embedded text</bdi></p>`, or isolate controls if markup is unavailable

**Limitations.** Legitimate in plain-text data not under the author's control. Content loaded from a
database may carry them; in that case the finding is still informative but the fix is upstream.

**Implementation notes.**

- One finding per occurrence, located at the character itself, with its line, column, codepoint,
  Unicode name and abbreviation — the three pieces of identity the detection logic asks for. The
  abbreviation is read from the character's Unicode bidirectional class rather than a hand-kept
  table: for U+202A–U+202E the class *is* the abbreviation (`LRE`, `RLE`, `PDF`, `LRO`, `RLO`).
- Attribute values, comments, and `<script>`/`<style>` bodies are all scanned, as the detection
  logic requires and test plan EC-11 confirms. This is why the rule reads raw source through
  `context/control_scan.py` rather than the parse tree, which records no position for any string
  and so cannot locate a control inside a comment.
- Where the same character is also reported by [BD-UNI-002](#bd-uni-002), the finding's evidence
  carries `escalatedByBdUni002: true` and the explanation says so, so the pair reads as one story
  rather than two unexplained findings at one column. See the note under BD-UNI-002 on why both
  rules report.

---

<a id="bd-uni-002"></a>
### BD-UNI-002 — Override controls spoofing display order

- **Severity:** Error · **Confidence:** high · **False-positive risk:** low
- **Category:** `unicode-controls` · **Security-relevant**
- **Status: implemented** — `rules/unicode_controls.py` (`OverrideSpoofing`), 83 tests in
  `tests/test_rule_bd_uni_002.py`, over the shared scanner in `context/control_scan.py`
- **Both rules report a literal override.** BD-UNI-001 reports the occurrence at Warning and this
  rule escalates the position at Error, so one U+202E in an `href` produces two findings with two
  rule IDs. That is not duplication: FR-17 defines a duplicate as *the same rule* at one location,
  and [BD-DIR-002](#bd-dir-002) and [BD-DIR-003](#bd-dir-003) already co-fire on a single `dir`
  attribute where "both findings are true". Silencing BD-UNI-001 here would mean that disabling
  BD-UNI-002 (FR-31) left the dangerous case reported by nobody. The two findings cross-reference
  each other in their evidence.

**Description.** U+202E RLO or U+202D LRO appears where it can make displayed text differ from the
underlying text: inside an attribute value such as `href`, `src`, or `download`, inside a filename or
a link label, or inside a comment. This is the mechanism behind filename-spoofing and the
"Trojan Source" class of attacks, where what a reviewer reads is not what the machine executes. It is
reported as an Error because the risk does not depend on design intent.

**Detection logic.** Report U+202E or U+202D when it occurs in an attribute value, inside the text of
an `<a>`, inside a comment, or anywhere in a file with no other balanced bidi controls. The plain
occurrence is already covered by BD-UNI-001; this rule escalates the dangerous positions.

**Incorrect**

```html
<a href="/files/invoice\u202Efdp.exe">invoice\u202Efdp.exe</a>
```

(displays as `invoice.pdf`, downloads an executable)

**Correct** — remove the control; if a reversed display is genuinely required, use `<bdo dir="rtl">`
so the intent is visible in the markup.

**Limitations.** Escaped forms such as `&#x202E;` must also be matched, both in markup and in CSS
`content` strings. False positives are conceivable in documentation *about* this attack — this
document is itself a case in point, which the test corpus must account for by using escaped
representations rather than literal controls where possible.

**Implementation notes.**

- **The four reporting contexts** are implemented as the detection logic lists them, most specific
  first, and the chosen one is recorded as `reason` in the finding's evidence:
  `attribute-value`, `comment`, `anchor-text`, `unbalanced-file`. So an override in an `href` is
  reported as the attribute case even in a file that would also satisfy the catch-all.
- **"An attribute value" means any attribute**, not only `href`, `src` and `download`. The
  description introduces those three with "such as", and the detection logic is unqualified.
- **"No other balanced bidi controls" — the fallback clause.** Stated in the order the code applies
  it, because the negation is easy to invert when reading:

  1. `has_balanced_controls()` calls a file **balanced** when all three hold: at least one
     initiator/terminator pair matched, no initiator left open at the end, and no terminator seen
     with nothing open. Isolates (U+2066–U+2068 ↔ U+2069) and embeddings (U+202A/B/D/E ↔ U+202C)
     are counted on separate stacks, because they nest independently. A file with no bidi controls
     at all is therefore **not** balanced — there is no matched pair.
  2. The fallback fires on the **negation**: when the file is *not* balanced by that test, every
     U+202E and U+202D in it is reported, whatever its position. A balanced file is judged by
     position alone — attribute value, link label or comment — and an override elsewhere in it is
     not reported.

  So a lone unterminated override is reported wherever it sits, because it has no legitimate scope
  to close; a terminated one in a file that is otherwise orderly is left alone.

- **"Other" is read as whole-file, not as "excluding this override".** Balance is computed over the
  entire file *including* the override being judged, which is the reading this implementation
  follows and which was approved explicitly after an audit. The literal word "other" admits a second
  reading — exclude the override under judgement and test only the rest of the file — and the two
  disagree on exactly two cases:

  | Case | Whole-file (implemented) | Excluding the override |
  |---|---|---|
  | Unterminated RLO **plus** a balanced RLI/PDI pair elsewhere | Reported — the RLO is still unclosed | Silent — another balanced pair exists |
  | `RLO … PDF` balanced, alone, in plain text | Silent — deliberate, scoped use | Reported at **Error** |

  The whole-file reading was chosen for two reasons. Reporting a correctly terminated `RLO … PDF`
  in body text at Error would contravene NFR-01, which permits Error only where the logic can tell
  a defect from a deliberate choice, and a terminated override in plain text is the textbook
  deliberate choice. And an unrelated isolate pair elsewhere in a file must not excuse an unclosed
  override, whose effect leaks to the end of its paragraph. Both cases are pinned by name in
  `tests/test_rule_bd_uni_002.py`.
- **Escaped forms matched:** `&#x202E;` / `&#X202E;` / `&#8238;` (and the U+202D equivalents)
  anywhere in the file, and CSS `\202e` escapes inside a `<style>` body or a `style` attribute. A
  backslash sequence anywhere else is a literal character, not an escape, and is not reported.
- **Known limitation — balance is file-level, so one bad override contaminates the good ones.**
  The fallback clause is written file-scoped ("in a *file* with no other balanced bidi controls"),
  so the balance test is a property of the whole file and is applied uniformly to every override in
  it. A file holding one correctly terminated `RLO … PDF` pair **and** one lone unterminated RLO is
  not balanced, so *both* overrides are reported, including the deliberate one. The finding on the
  terminated pair is a false positive, and the fix the report suggests — remove the control — is
  wrong for it; the real fix is to terminate the other override. This follows from the
  specification's own granularity rather than from the implementation, and it holds under either
  reading of "other". Narrowing balance to a per-paragraph or per-text-node scope would fix it, and
  is the natural thing to settle when [BD-UNI-003](#bd-uni-003) arrives, since that rule is
  specified to count per scope for exactly this reason. Pinned by
  `test_one_unbalanced_override_contaminates_a_balanced_one` so the behaviour cannot change
  silently.
- **Known false negative — CSS `content` in a balanced file.** The limitations above ask for
  escapes in CSS `content` strings to be matched, and they are; but a `<style>` body is not one of
  the four contexts the detection logic lists, so an escape there is reported only through the
  catch-all clause. In a file that *does* use balanced controls elsewhere, an override escaped into
  a `content` string is therefore missed. Adding a fifth context for rendered CSS strings would fix
  it and is a candidate for the CSS-analysis phase; it is not added here because the detection
  logic does not list it and this rule is an Error.

---

<a id="bd-uni-003"></a>
### BD-UNI-003 — Unbalanced isolate controls

- **Severity:** Error · **Confidence:** high · **False-positive risk:** low
- **Category:** `unicode-controls`

**Description.** The isolate initiators U+2066 LRI, U+2067 RLI, and U+2068 FSI must each be
terminated by U+2069 PDI. An unterminated isolate leaks: its effect continues to the end of the
paragraph, reordering text the author never intended to touch. Because the characters are invisible,
the symptom appears far from the cause — a paragraph that renders wrongly for no visible reason. The
same applies to embeddings (U+202A/B/D/E) and their terminator U+202C PDF.

**Detection logic.** Per text node and per attribute value, maintain a counter: increment on an
initiator, decrement on its terminator. Report a non-zero count at the end of the scope, and report
any terminator encountered with the counter already at zero. Track isolates and embeddings as
separate stacks, since they nest independently.

**Incorrect** — `<p dir="rtl">الاسم \u2066John Smith والعنوان هنا</p>` (LRI, no PDI)
**Correct** — `<p dir="rtl">الاسم \u2066John Smith\u2069 والعنوان هنا</p>`, or `<bdi>John Smith</bdi>`

**Limitations.** A balanced pair split across two text nodes by an intervening element is legal in
character terms but is almost certainly a bug, since the HTML element boundary does not align with the
control scope; report it with a distinct message. Counting across the whole document rather than per
node would hide genuine per-paragraph leaks, so per-scope counting is the right granularity.

---

<a id="bd-uni-004"></a>
### BD-UNI-004 — Stray invisible directional marks

- **Severity:** Suggestion · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `unicode-controls`

**Description.** U+200E LRM, U+200F RLM, or U+061C ALM appears in the source. These zero-width marks
nudge the ordering of neighbouring neutrals and are a legitimate, if blunt, tool. They are also
routinely introduced by accident through copy-paste from a word processor or a translation tool,
where they do nothing useful and make strings hard to compare, search, and test.

**Detection logic.** Report each occurrence with its line, column, and name. Lower severity further
when a mark sits directly adjacent to a direction boundary, where it is plausibly deliberate; raise
it when a mark sits inside an otherwise single-direction run, where it has no function.

**Incorrect** — `<p>Price: 100\u200F USD</p>` (RLM in otherwise LTR text, no effect but a hidden diff)
**Correct** — `<p>Price: 100 USD</p>`, or `<bdi>` if isolation was the goal

**Limitations and false positives.** A mark placed deliberately to fix a specific boundary is correct
and will be reported. This is why the rule is a Suggestion. **Verified:** U+200F has bidi class `R`
and U+061C has class `AL`, so these characters must be excluded from strong-run counting in
BD-DIR-001 and BD-MIX-001 or they will trigger those rules as though they were Arabic or Hebrew
letters.

---

## 8. Deferred rules

Considered and intentionally not in the MVP. Recorded so the reasoning is not lost.

| ID | Name | Why deferred |
|---|---|---|
| BD-CSS-008 | Horizontal components of `margin`/`padding`/`inset` shorthands | Correct but extremely noisy; needs the grouped-reporting design first |
| BD-CSS-009 | Framework utility classes (`ml-4` vs `ms-4`, `pl-2` vs `ps-2`) | Needs framework detection (X6); high practical value, strong Phase 2 candidate |
| BD-CSS-010 | `letter-spacing` / `word-spacing` on Arabic text breaking cursive joining | Needs font and shaping analysis (X8) |
| BD-CSS-011 | `direction` on `<table>` and column-order effects | Needs table-model reasoning |
| BD-VIS-001 | Icons that should mirror (chevrons, arrows, send, undo) | Requires rendered analysis (X1) |
| BD-VIS-002 | Horizontal overflow or clipping under RTL | Requires rendered analysis (X1) |
| BD-DOM-001 | `dir` set via JavaScript at runtime | Requires JS execution (X3) |
| BD-FORM-001 | Input fields holding opposite-direction data without `dir="auto"` | Needs input-type semantics; good Phase 2 candidate |
| BD-A11Y-001 | ARIA labels whose direction conflicts with their content | Overlaps accessibility tooling (X9) |

---

## 9. Rule authoring checklist

Every new rule must supply all of the following before it is merged:

1. A unique ID in the `BD-<CATEGORY>-<NNN>` scheme.
2. An entry in §2 and a full section in this document.
3. A severity justified against §1 — in particular, an argument for why it is or is not an Error.
4. Detection logic stated precisely enough to implement without re-deriving it.
5. An incorrect example **and** a correct example.
6. An honest limitations section naming the false positives the rule will produce.
7. At least one positive and one negative fixture in [TEST_PLAN.md](TEST_PLAN.md).
8. A one-line `suggestion` string for the report.

A rule missing item 6 is not ready. Every rule here produces false positives; the ones that claim
otherwise have simply not been thought through yet.
