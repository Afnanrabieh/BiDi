"""Resolve the writing direction implied by a BCP 47 ``lang`` value.

Used by BD-DIR-002, and by the other direction-declaration rules once they
exist. Kept separate from the rule so the tables can be reviewed and extended
on their own.

Resolution order, following BD-DIR-002's documented detection logic:

1. An explicit script subtag decides, overriding the language default --
   ``az-Latn`` is left-to-right, ``az-Arab`` is right-to-left. An
   unrecognised script yields no direction.
2. A language routinely written in both a right-to-left and a left-to-right
   script, with no script subtag, is **ambiguous**: no direction is returned.
3. A language in :data:`RTL_LANGUAGES` is right-to-left.
4. A language in :data:`LTR_LANGUAGES` is left-to-right.
5. **Anything else is undetermined.** An unrecognised language is not assumed
   to be left-to-right.

Step 5 is the Phase 5 correction. Defaulting the unknown case to
left-to-right made the resolver answer confidently about languages it had
never heard of, so a genuinely right-to-left language missing from the table
-- ``syc`` (Classical Syriac) or the ISO 639-2 code ``heb`` -- was reported
as a direction conflict, and the finding's own message asserted the
falsehood that it was "a left-to-right language".

The trade-off is deliberate and it runs the safe way. An omission from
:data:`LTR_LANGUAGES` now costs a *missed* detection rather than a *wrong*
Error, which is the trade NFR-01 asks for: a rule that reports Error must be
trustworthy when it speaks. Both tables remain the extension point.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "RTL_LANGUAGES",
    "LTR_LANGUAGES",
    "RTL_SCRIPTS",
    "LTR_SCRIPTS",
    "AMBIGUOUS_LANGUAGES",
    "LANGUAGE_NAMES",
    "LanguageDirection",
    "direction_of_language",
]

# Languages customarily written right-to-left. The documented set from
# docs/DETECTION_RULES.md (ar, he, fa, ur, ps, sd, ug, yi, dv, ckb, nqo) plus
# further codes written in Arabic, Hebrew, Syriac, Thaana or N'Ko script, and
# the ISO 639-2/639-3 three-letter codes for the same languages.
RTL_LANGUAGES = frozenset(
    {
        # Arabic and its written varieties
        "ar", "ara", "arb", "arz", "ary", "arq", "apc", "ajp", "acm",
        "afb", "ars", "aeb",
        # Hebrew, Yiddish, Judeo-languages
        "he", "heb", "iw", "yi", "yid", "ji", "ydd", "jrb",
        # Iranian languages in Arabic script
        "fa", "fas", "per", "pes", "prs", "prd", "ps", "pus", "pbu", "pst",
        "ckb", "lrc", "mzn", "glk", "bqi", "lki", "haz", "bal", "bgn",
        # South Azerbaijani is specifically the Arabic-script variety
        "azb",
        # Indo-Aryan languages in Arabic script
        "ur", "urd", "sd", "snd", "skr", "pnb", "khw", "lah", "bft",
        # Turkic languages in Arabic script
        "ug", "uig",
        # Other scripts
        "dv", "div",     # Divehi (Thaana)
        "nqo",           # N'Ko
        "syr", "syc", "aii", "cld", "arc", "tmr", "sam",  # Aramaic/Syriac
        "rhg",           # Rohingya (Hanifi Rohingya)
    }
)

# Written in both a right-to-left and a left-to-right script, where the
# right-to-left variety is routinely tagged *without* a script subtag. These
# stay undetermined, so BD-DIR-002 says nothing it cannot justify:
#
#   az / aze  Azerbaijani   Latin in Azerbaijan, Arabic in Iran
#   ku / kur  Kurdish       Latin for Kurmanji, Arabic for Sorani
#   pa / pan  Punjabi       Gurmukhi in India, Shahmukhi (Arabic) in Pakistan
#   ks / kas  Kashmiri      Perso-Arabic and Devanagari, both official
#   lad       Ladino        historically Hebrew script, now mostly Latin
#   men       Mende         Latin today, Kikakui historically
#
# Where the right-to-left variety is normally tagged with a script or region
# subtag (ms-Arab, uz-AF, kk-CN) the bare tag is treated as left-to-right;
# the script-subtag path then resolves the Arabic-script form correctly.
AMBIGUOUS_LANGUAGES = frozenset(
    {"az", "aze", "ku", "kur", "pa", "pan", "ks", "kas", "lad", "men"}
)

# Every ISO 639-1 two-letter code, plus the legacy codes still seen in the
# wild (in, iw, ji, mo, sh). Codes that name a right-to-left or ambiguous
# language are removed below, so this set is only a starting point.
_ISO_639_1 = frozenset(
    """
    aa ab ae af ak am an ar as av ay az
    ba be bg bh bi bm bn bo br bs
    ca ce ch co cr cs cu cv cy
    da de dv dz
    ee el en eo es et eu
    fa ff fi fj fo fr fy
    ga gd gl gn gu gv
    ha he hi ho hr ht hu hy hz
    ia id ie ig ii ik io is it iu
    ja jv
    ka kg ki kj kk kl km kn ko kr ks ku kv kw ky
    la lb lg li ln lo lt lu lv
    mg mh mi mk ml mn mr ms mt my
    na nb nd ne ng nl nn no nr nv ny
    oc oj om or os
    pa pi pl ps pt
    qu
    rm rn ro ru rw
    sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw
    ta te tg th ti tk tl tn to tr ts tt tw ty
    ug uk ur uz
    ve vi vo
    wa wo
    xh
    yi yo
    za zh zu
    in iw ji mo sh
    """.split()
)

# Three-letter codes for widely used left-to-right languages. Not
# exhaustive, and it does not need to be: a code that is absent resolves to
# "undetermined", which produces no finding.
_EXTRA_LTR = frozenset(
    """
    eng fra fre deu ger spa por ita nld dut rus ron rum pol ces cze slk slo
    ukr bel bul mkd srp hrv bos slv sqi alb ell gre hun fin est lav lit isl
    ice gle gla cym wel cat eus baq glg bre ltz nor nob nno dan swe afr
    zho chi cmn yue nan hak wuu jpn kor hin ben tam tel mar guj kan mal
    asm ori sin nep mya bur bod tib tha lao khm vie ind msa zsm fil tgl ceb
    ilo jav sun mad min bug ban nia tet mri haw smo ton fij mlg kat geo hye
    arm aze azj kmr kaz uzb kir tuk mon tur swa amh orm som hau yor ibo zul
    xho sot tsn nso ven tso ssw nbl kin run nya sna lug kik luo wol ful bam
    aka ewe twi tir epo lat san grn que aym hat crs mfe pap srn jam
    """.split()
)

# Languages known to read left-to-right. Derived, so the three tables cannot
# silently disagree; a test asserts they stay disjoint.
LTR_LANGUAGES = (
    _ISO_639_1 - RTL_LANGUAGES - AMBIGUOUS_LANGUAGES
) | (_EXTRA_LTR - RTL_LANGUAGES - AMBIGUOUS_LANGUAGES)

# Scripts written right-to-left, as BCP 47 script subtags (lowercased).
RTL_SCRIPTS = frozenset(
    {
        "arab", "aran", "hebr", "thaa", "syrc", "syre", "syrj", "syrn",
        "nkoo", "samr", "mand", "mend", "adlm", "rohg", "yezi",
        "armi", "phli", "phlp", "prti", "avst", "cprt", "hatr", "elym",
        "narb", "nbat", "palm", "phnx", "sarb", "sogd", "sogo", "ougr",
        "chrs", "orkh", "merc", "mero",
    }
)

# Scripts written left-to-right. Only the common ones are needed: an
# unrecognised script subtag yields no direction rather than a guess.
LTR_SCRIPTS = frozenset(
    {
        "latn", "latf", "latg", "cyrl", "cyrs", "grek", "armn", "geor",
        "deva", "beng", "guru", "gujr", "orya", "taml", "telu", "knda",
        "mlym", "sinh", "thai", "laoo", "tibt", "mymr", "ethi", "khmr",
        "hani", "hans", "hant", "hira", "kana", "jpan", "kore", "hang",
        "cher", "cans", "tfng", "vaii", "bamu", "olck", "mtei",
    }
)

# Names used in finding messages. Falls back to the subtag when absent.
LANGUAGE_NAMES = {
    "ar": "Arabic",
    "ara": "Arabic",
    "arb": "Arabic",
    "arc": "Aramaic",
    "azb": "South Azerbaijani",
    "ckb": "Central Kurdish",
    "de": "German",
    "div": "Divehi",
    "dv": "Divehi",
    "en": "English",
    "es": "Spanish",
    "fa": "Persian",
    "fas": "Persian",
    "fr": "French",
    "he": "Hebrew",
    "heb": "Hebrew",
    "iw": "Hebrew",
    "nqo": "N'Ko",
    "pes": "Persian",
    "ps": "Pashto",
    "pus": "Pashto",
    "sd": "Sindhi",
    "snd": "Sindhi",
    "syc": "Classical Syriac",
    "syr": "Syriac",
    "ug": "Uyghur",
    "uig": "Uyghur",
    "ur": "Urdu",
    "urd": "Urdu",
    "yi": "Yiddish",
    "yid": "Yiddish",
}


@dataclass(frozen=True)
class LanguageDirection:
    """What a ``lang`` value says about writing direction.

    ``direction`` is ``"rtl"``, ``"ltr"``, or ``None`` when undetermined.
    ``source`` records how it was decided, which goes into a finding's
    evidence so the reasoning is auditable.
    """

    primary: str
    direction: str | None
    source: str
    script: str | None = None

    @property
    def is_determined(self) -> bool:
        return self.direction is not None

    @property
    def language_name(self) -> str:
        return LANGUAGE_NAMES.get(self.primary, self.primary)


def direction_of_language(lang: str) -> LanguageDirection:
    """Resolve a BCP 47 language tag to a writing direction.

    Returns a direction only when the tag establishes one. An unrecognised
    language, an unrecognised script, and a bi-script language with no
    script subtag all yield ``direction=None``.
    """
    subtags = [part for part in lang.strip().lower().split("-") if part]
    if not subtags:
        return LanguageDirection(primary="", direction=None, source="empty")

    primary = subtags[0]
    script = _script_subtag(subtags[1:])

    # 1. An explicit script subtag overrides the language default.
    if script is not None:
        if script in RTL_SCRIPTS:
            return LanguageDirection(primary, "rtl", "script-subtag", script)
        if script in LTR_SCRIPTS:
            return LanguageDirection(primary, "ltr", "script-subtag", script)
        return LanguageDirection(primary, None, "unknown-script", script)

    # 2. Bi-script language with no script subtag: undetermined on purpose.
    if primary in AMBIGUOUS_LANGUAGES:
        return LanguageDirection(primary, None, "ambiguous-language")

    # 3. Known right-to-left language.
    if primary in RTL_LANGUAGES:
        return LanguageDirection(primary, "rtl", "language-table")

    # 4. Known left-to-right language.
    if primary in LTR_LANGUAGES:
        return LanguageDirection(primary, "ltr", "language-table")

    # 5. Unrecognised. Say nothing rather than assume left-to-right.
    return LanguageDirection(primary, None, "unknown-language")


def _script_subtag(subtags: list[str]) -> str | None:
    """Return the BCP 47 script subtag, if the tag carries one.

    A script subtag is exactly four alphabetic characters, and in BCP 47 it
    comes directly after the primary language (optionally after extended
    language subtags). A four-letter subtag later in the tag is a variant,
    not a script, so only the first position is considered.
    """
    for subtag in subtags[:1]:
        if len(subtag) == 4 and subtag.isalpha():
            return subtag
    return None
