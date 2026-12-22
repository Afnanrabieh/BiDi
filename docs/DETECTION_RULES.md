# BiDi UI Checker — Detection Rules (v0.1)

| Field | Value |
|---|---|
| Document | Initial detection rule specification |
| Rule-set version | 0.1 |
| Date | 2026-12-19 |
| Status | Proposed — under review, not implemented |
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

**Limitations and false positives.**
- A page that is predominantly English but quotes a short Arabic phrase should **not** have
  `dir="rtl"` on the root. The threshold `N` and a proportion check mitigate this, but any threshold
  is a heuristic; a document whose only RTL content is one quoted word may still be flagged. Consider
  requiring strong-RTL characters to exceed both an absolute count and a share of all strong
  characters.
- RTL content injected by JavaScript at runtime is invisible to the analyser (limitation X3), so the
  rule under-reports on client-rendered pages.
- **Verified pitfall:** U+200F RIGHT-TO-LEFT MARK has bidi class `R` and U+061C ARABIC LETTER MARK has
  class `AL`. Without the exclusion in step 2, a page containing a single invisible mark and no
  Arabic at all is reported as RTL content.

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

**Description.** The `dir` attribute accepts only `ltr`, `rtl`, and `auto` (ASCII
case-insensitively). Any other value is ignored by the browser, which silently falls back to
inheritance — so the author believes direction is set when it is not. An empty `dir=""` is also
invalid.

**Detection logic.** For every `dir` attribute, lowercase the value and compare against
`{ltr, rtl, auto}`. Report a mismatch, and include a suggestion for the nearest valid value when the
intent is obvious (`right` → `rtl`, `left` → `ltr`).

**Incorrect**

```html
<div dir="right">نص عربي</div>
<div dir="">نص عربي</div>
```

**Correct**

```html
<div dir="rtl">نص عربي</div>
```

**Limitations.** None material. Note that unknown values on a *template* attribute
(`dir="{{ direction }}"`) are server-side interpolation, not errors — detect the interpolation
syntaxes listed under BD-MIX-002 and exempt them.

---

<a id="bd-dir-004"></a>
### BD-DIR-004 — Direction declared below `<html>` only

- **Severity:** Warning · **Confidence:** medium · **False-positive risk:** medium
- **Category:** `direction-declaration`

**Description.** Base direction is set on `<body>` or on a wrapper `<div>` rather than on `<html>`.
Content inside is ordered correctly, but anything outside that subtree is not: the viewport scrollbar
side, the default alignment of elements rendered outside the wrapper, and user-agent-rendered UI such
as dialogs and form controls at the document level. HTML's own guidance is to set base direction on
the root element.

**Detection logic.** If `<html>` has no `dir` and no CSS `direction` on `html`/`:root`, but a `dir`
attribute or a CSS `direction` declaration exists on `body` or on a descendant that contains the
majority of the document's text, emit a finding and suggest hoisting it to `<html>`.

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

**Description.** A template placeholder sits in a text node without isolation. The direction of what
gets substituted is unknown at authoring time — a user name, a city, a product title — so it may be
LTR or RTL. Unisolated, a user-supplied RTL name inside an LTR sentence (or the reverse) reorders the
surrounding punctuation. This is the canonical case `<bdi>` was added to HTML for, and it is a common
real-world defect class because it only manifests for some users' data.

**Detection logic.** Match common interpolation syntaxes in text nodes — `{{ … }}`, `{ … }`,
`${ … }`, `%s`, `%(name)s`, `<%= … %>`, `{% … %}` — and report any occurrence not enclosed by
`<bdi>`, an element with an explicit `dir` (including `dir="auto"`), or isolate controls.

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

**Limitations and false positives.** A placeholder known to hold direction-neutral data — an integer
count, an ISO date, an enum — needs no isolation, and the tool cannot know the value's type. A
placeholder name matching `count|total|num|qty|index|id` may reasonably lower confidence. Literal
braces in prose (`use {braces} like this`) will be misread as interpolation.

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

---

<a id="bd-uni-002"></a>
### BD-UNI-002 — Override controls spoofing display order

- **Severity:** Error · **Confidence:** high · **False-positive risk:** low
- **Category:** `unicode-controls` · **Security-relevant**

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
