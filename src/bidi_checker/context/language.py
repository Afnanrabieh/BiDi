"""Resolve the writing direction implied by a BCP 47 ``lang`` value.

Used by BD-DIR-002, and by the other direction-declaration rules once they
exist. Kept separate from the rule so the table can be reviewed and extended
on its own.

Resolution order, following BD-DIR-002's documented detection logic:

1. An explicit script subtag decides, overriding the language default --
   ``az-Latn`` is left-to-right, ``az-Arab`` is right-to-left.
2. A language known to be written in two scripts, with no script subtag, is
   **ambiguous**: no direction is returned, so no finding is produced.
3. Otherwise the primary subtag is looked up in the right-to-left table.
4. Anything else is treated as left-to-right.

Step 4 is an assumption, and it is the rule's main false-positive risk: a
right-to-left language missing from :data:`RTL_LANGUAGES` would be reported as
left-to-right. The table is the extension point -- adding a code is the fix.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "RTL_LANGUAGES",
    "RTL_SCRIPTS",
    "LTR_SCRIPTS",
    "AMBIGUOUS_LANGUAGES",
    "LANGUAGE_NAMES",
    "LanguageDirection",
    "direction_of_language",
]

# Languages customarily written right-to-left. The documented set from
# docs/DETECTION_RULES.md (ar, he, fa, ur, ps, sd, ug, yi, dv, ckb, nqo) plus
# further codes written in Arabic, Hebrew, Syriac, Thaana or N'Ko script.
RTL_LANGUAGES = frozenset(
    {
        # Arabic and its written varieties
        "ar", "arz", "ary", "arq", "apc", "ajp", "acm", "afb", "ars", "aeb",
        # Hebrew, Yiddish, Judeo-languages
        "he", "iw", "yi", "ji", "ydd", "jrb", "lad",
        # Iranian languages in Arabic script
        "fa", "prs", "prd", "ps", "ckb", "lrc", "mzn", "glk",
        "bqi", "lki", "haz", "bal", "bgn",
        # Indo-Aryan languages in Arabic script
        "ur", "sd", "skr", "pnb", "ks", "khw", "lah", "bft",
        # Turkic languages in Arabic script
        "ug",
        # Other scripts
        "dv",            # Divehi (Thaana)
        "nqo",           # N'Ko
        "syr", "aii", "cld", "arc", "tmr", "sam",  # Aramaic / Syriac
        "rhg",           # Rohingya (Hanifi)
        "men",           # Mende (Kikakui)
    }
)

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

# Written in both a right-to-left and a left-to-right script. Without a
# script subtag no direction can be determined, so BD-DIR-002 stays silent
# rather than emitting a finding it cannot justify.
AMBIGUOUS_LANGUAGES = frozenset({"az", "ku"})

# Names used in finding messages. Falls back to the subtag when absent.
LANGUAGE_NAMES = {
    "ar": "Arabic",
    "arc": "Aramaic",
    "ckb": "Central Kurdish",
    "de": "German",
    "dv": "Divehi",
    "en": "English",
    "es": "Spanish",
    "fa": "Persian",
    "fr": "French",
    "he": "Hebrew",
    "iw": "Hebrew",
    "nqo": "N'Ko",
    "ps": "Pashto",
    "sd": "Sindhi",
    "syr": "Syriac",
    "ug": "Uyghur",
    "ur": "Urdu",
    "yi": "Yiddish",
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
    """Resolve a BCP 47 language tag to a writing direction."""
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

    # 4. Default. See this module's docstring for the caveat.
    return LanguageDirection(primary, "ltr", "language-table-default")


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
