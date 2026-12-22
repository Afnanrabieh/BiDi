"""In-source suppression comments (FR-32).

Documented form: ``<!-- bidi-check-disable-next-line RULE-ID -->``.
The motivating case is in BD-DIR-002's limitations: content transliterated
into Latin characters but tagged as bare ``lang="ar"``, which the rule
cannot resolve from the markup alone.
"""

from __future__ import annotations

import io
import sys

import pytest

from bidi_checker.analyzer import analyze_source
from bidi_checker.cli import main
from bidi_checker.suppression import find_suppressions

CONFLICT = '<p lang="ar" dir="ltr">Marhaban</p>'


def findings_for(source: str):
    return analyze_source(source, "page.html").findings


def diagnostics_for(source: str):
    return analyze_source(source, "page.html").diagnostics


# ============================================================ the basic form


def test_a_named_rule_is_suppressed_on_the_next_line():
    source = (
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert findings_for(source) == ()


def test_the_same_markup_without_the_comment_still_reports():
    """Guards against the suppression swallowing everything."""
    assert len(findings_for(CONFLICT + "\n")) == 1


def test_a_comment_with_no_rule_id_suppresses_every_rule():
    source = "<!-- bidi-check-disable-next-line -->\n" + CONFLICT + "\n"
    assert findings_for(source) == ()


def test_only_the_next_line_is_suppressed():
    source = (
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
        f"{CONFLICT}\n"
    )
    found = findings_for(source)
    assert len(found) == 1
    assert found[0].location.line == 3


def test_a_comment_for_a_different_rule_does_not_suppress():
    source = (
        "<!-- bidi-check-disable-next-line BD-MIX-001 -->\n"
        f"{CONFLICT}\n"
    )
    assert len(findings_for(source)) == 1


def test_several_rule_ids_may_be_listed():
    for separator in [" ", ", ", ","]:
        rules = separator.join(["BD-MIX-001", "BD-DIR-002"])
        source = (
            f"<!-- bidi-check-disable-next-line {rules} -->\n"
            f"{CONFLICT}\n"
        )
        assert findings_for(source) == (), separator


def test_rule_ids_are_matched_case_insensitively():
    source = (
        "<!-- bidi-check-disable-next-line bd-dir-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert findings_for(source) == ()


def test_the_directive_itself_is_matched_case_insensitively():
    source = (
        "<!-- BiDi-Check-Disable-Next-Line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert findings_for(source) == ()


# ================================================================= placement


def test_a_suppression_works_inside_head():
    source = (
        "<html>\n"
        "<head>\n"
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        '<meta lang="ar" dir="ltr">\n'
        "</head>\n"
        "</html>\n"
    )
    assert findings_for(source) == ()


def test_a_comment_wrapping_across_lines_targets_the_line_after_its_end():
    source = (
        "<!-- bidi-check-disable-next-line\n"
        "     BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert findings_for(source) == ()


def test_a_comment_on_the_same_line_as_the_conflict_does_not_apply():
    """The directive is 'next line'; same-line would be a different one."""
    source = f"{CONFLICT}<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
    assert len(findings_for(source)) == 1


def test_an_unrelated_comment_is_ignored():
    source = "<!-- just a normal comment -->\n" + CONFLICT + "\n"
    assert len(findings_for(source)) == 1


# =============================================== nothing is silenced silently


def test_an_unknown_rule_id_is_reported_as_a_warning():
    source = (
        "<!-- bidi-check-disable-next-line BD-TYPO-999 -->\n"
        f"{CONFLICT}\n"
    )
    warnings = [
        d for d in diagnostics_for(source)
        if d.level == "warning" and "unknown rule" in d.message
    ]
    assert len(warnings) == 1
    assert "BD-TYPO-999" in warnings[0].message


def test_an_unknown_rule_id_does_not_suppress_the_real_finding():
    source = (
        "<!-- bidi-check-disable-next-line BD-TYPO-999 -->\n"
        f"{CONFLICT}\n"
    )
    assert len(findings_for(source)) == 1


def test_a_comment_that_matches_nothing_is_reported():
    source = (
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        "<p>nothing wrong here</p>\n"
    )
    notes = [
        d for d in diagnostics_for(source)
        if d.level == "info" and "matched no finding" in d.message
    ]
    assert len(notes) == 1


def test_a_used_comment_produces_no_diagnostic():
    source = (
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert [d for d in diagnostics_for(source) if d.level == "info"] == []


def test_a_diagnostic_names_the_file_and_the_comment_line():
    source = (
        "<p>filler</p>\n"
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        "<p>nothing wrong here</p>\n"
    )
    note = [d for d in diagnostics_for(source) if d.level == "info"][0]
    assert note.file == "page.html"
    assert "line 2" in note.message


# ================================================================== scanning


def test_find_suppressions_reads_position_and_rules():
    source = (
        "<p>one</p>\n"
        "<!-- bidi-check-disable-next-line BD-DIR-002 BD-MIX-001 -->\n"
        "<p>three</p>\n"
    )
    found = find_suppressions(source)
    assert len(found) == 1
    assert found[0].comment_line == 2
    assert found[0].target_line == 3
    assert found[0].rule_ids == frozenset({"BD-DIR-002", "BD-MIX-001"})


def test_find_suppressions_returns_nothing_for_plain_markup():
    assert find_suppressions("<p>hello</p>") == ()


def test_two_comments_are_read_separately():
    source = (
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert len(find_suppressions(source)) == 2
    assert findings_for(source) == ()


# ======================================================== end to end, the CLI


def _run_on_stdin(monkeypatch, source: str) -> int:
    """Drive the real CLI without touching the filesystem.

    pytest's tmp_path is unavailable in this sandbox (PermissionError on
    the pytest-of-* directory), and stdin exercises the same code path.
    """
    monkeypatch.setattr(sys, "stdin", io.StringIO(source))
    return main([])


def test_suppressing_the_only_error_makes_the_cli_exit_zero(
    capsys, monkeypatch
):
    """A reviewed false positive should stop failing the build."""
    source = (
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        f"{CONFLICT}\n"
    )
    assert _run_on_stdin(monkeypatch, source) == 0
    assert "BD-DIR-002" not in capsys.readouterr().out


def test_without_the_comment_the_same_markup_exits_one(capsys, monkeypatch):
    """The exit code moves because of the comment, nothing else."""
    assert _run_on_stdin(monkeypatch, CONFLICT + "\n") == 1
    assert "BD-DIR-002" in capsys.readouterr().out


def test_the_transliteration_case_from_the_documentation(
    capsys, monkeypatch
):
    """BD-DIR-002's limitations name exactly this as FR-32's purpose."""
    source = (
        '<html lang="ar" dir="rtl">\n'
        "<body>\n"
        "<!-- bidi-check-disable-next-line BD-DIR-002 -->\n"
        '<p lang="ar" dir="ltr">Ahlan wa sahlan</p>\n'
        "</body>\n"
        "</html>\n"
    )
    assert _run_on_stdin(monkeypatch, source) == 0
    capsys.readouterr()


@pytest.mark.parametrize("directive", ["bidi-check-disable", "disable-next"])
def test_a_near_miss_directive_does_not_suppress(directive):
    """Only the documented spelling works."""
    source = f"<!-- {directive} BD-DIR-002 -->\n{CONFLICT}\n"
    assert len(findings_for(source)) == 1
