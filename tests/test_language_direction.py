"""Tests for the lang -> direction resolution BD-DIR-002 depends on."""

from __future__ import annotations

import pytest

from bidi_checker.context.language import (
    AMBIGUOUS_LANGUAGES,
    RTL_LANGUAGES,
    direction_of_language,
)

# The set named in docs/DETECTION_RULES.md for BD-DIR-002.
DOCUMENTED_RTL = ["ar", "he", "fa", "ur", "ps", "sd", "ug", "yi", "dv",
                  "ckb", "nqo"]


@pytest.mark.parametrize("lang", DOCUMENTED_RTL)
def test_every_documented_rtl_language_resolves_to_rtl(lang):
    assert lang in RTL_LANGUAGES
    assert direction_of_language(lang).direction == "rtl"


@pytest.mark.parametrize("lang", ["en", "fr", "de", "es", "pt", "ja", "zh"])
def test_common_ltr_languages_resolve_to_ltr(lang):
    assert direction_of_language(lang).direction == "ltr"


@pytest.mark.parametrize("lang", ["ar-EG", "ar-SA", "he-IL", "ur-PK", "fa-IR"])
def test_regional_subtags_keep_the_language_direction(lang):
    assert direction_of_language(lang).direction == "rtl"


def test_language_tags_are_case_insensitive():
    assert direction_of_language("AR").direction == "rtl"
    assert direction_of_language("He-IL").direction == "rtl"
    assert direction_of_language("EN-us").direction == "ltr"


# --------------------------------------------------------- script subtags


def test_script_subtag_overrides_an_ltr_language_default():
    resolved = direction_of_language("az-Arab")
    assert resolved.direction == "rtl"
    assert resolved.source == "script-subtag"
    assert resolved.script == "arab"


def test_script_subtag_overrides_an_rtl_language_default():
    """A transliteration: Arabic in Latin script reads left to right."""
    resolved = direction_of_language("ar-Latn")
    assert resolved.direction == "ltr"
    assert resolved.source == "script-subtag"


def test_latin_script_subtag_on_an_ambiguous_language():
    assert direction_of_language("az-Latn").direction == "ltr"


def test_arabic_script_subtag_on_an_ambiguous_language():
    assert direction_of_language("ku-Arab").direction == "rtl"


def test_an_unrecognised_script_subtag_yields_no_direction():
    """Better to stay silent than to guess."""
    resolved = direction_of_language("zz-Qaaa")
    assert resolved.direction is None
    assert resolved.source == "unknown-script"


def test_a_four_letter_variant_later_in_the_tag_is_not_read_as_a_script():
    """In BCP 47 the script subtag comes first; later ones are variants."""
    resolved = direction_of_language("ar-EG-arab")
    assert resolved.script is None
    assert resolved.direction == "rtl"


# ------------------------------------------------------------- ambiguity


@pytest.mark.parametrize("lang", sorted(AMBIGUOUS_LANGUAGES))
def test_bi_script_languages_without_a_script_subtag_are_undetermined(lang):
    """Documented: emit nothing rather than an unjustifiable finding."""
    resolved = direction_of_language(lang)
    assert resolved.direction is None
    assert resolved.is_determined is False
    assert resolved.source == "ambiguous-language"


def test_empty_lang_is_undetermined():
    assert direction_of_language("").direction is None
    assert direction_of_language("   ").direction is None


# ------------------------------------------------------------ bookkeeping


def test_resolution_records_how_it_decided():
    """The evidence field in a finding quotes this."""
    assert direction_of_language("ar").source == "language-table"
    assert direction_of_language("en").source == "language-table-default"


def test_language_names_are_available_for_messages():
    assert direction_of_language("ar").language_name == "Arabic"
    assert direction_of_language("he").language_name == "Hebrew"


def test_an_unnamed_language_falls_back_to_its_subtag():
    assert direction_of_language("bgn").language_name == "bgn"


def test_rtl_table_holds_only_primary_subtags():
    """A tag like ku-Arab is resolved by the script path, not this table.

    An entry containing a hyphen could never match, since only the primary
    subtag is looked up here.
    """
    assert not [code for code in RTL_LANGUAGES if "-" in code]


def test_ambiguous_and_rtl_tables_do_not_overlap():
    assert not (AMBIGUOUS_LANGUAGES & RTL_LANGUAGES)
