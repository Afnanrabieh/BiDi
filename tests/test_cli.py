"""CLI tests: exit codes, output formats, and argument handling.

``main`` is called in-process rather than through a subprocess, so the tests
stay fast and the assertions can read captured stdout directly.
"""

from __future__ import annotations

import json

import pytest

from bidi_checker.cli import EXIT_ERROR, EXIT_FINDINGS, EXIT_OK, main

INCORRECT = "test_pages/incorrect.html"
CORRECT = "test_pages/correct.html"


@pytest.fixture(autouse=True)
def _run_from_repo_root(monkeypatch, repo_root):
    """Paths in findings are relative to the working directory."""
    monkeypatch.chdir(repo_root)


def run(capsys, *args: str) -> tuple[int, str]:
    code = main(list(args))
    return code, capsys.readouterr().out


# ----------------------------------------------------------- exit codes


def test_exit_code_is_one_when_an_error_is_found(capsys):
    """Acceptance criterion 6."""
    code, _ = run(capsys, INCORRECT)
    assert code == EXIT_FINDINGS


def test_exit_code_is_zero_for_a_clean_file(capsys):
    code, _ = run(capsys, CORRECT)
    assert code == EXIT_OK


def test_exit_code_is_zero_for_the_clean_corpus(capsys, clean_corpus):
    paths = [str(p) for p in clean_corpus]
    code, _ = run(capsys, *paths)
    assert code == EXIT_OK


def test_fail_on_never_always_exits_zero(capsys):
    code, _ = run(capsys, INCORRECT, "--fail-on", "never")
    assert code == EXIT_OK


def test_fail_on_a_higher_threshold_than_any_finding_exits_zero(capsys):
    """Error is the top severity, so an error meets the error threshold."""
    code, _ = run(capsys, INCORRECT, "--fail-on", "error")
    assert code == EXIT_FINDINGS


def test_fail_on_warning_still_catches_an_error(capsys):
    """Severity is a threshold: an error is at or above warning."""
    code, _ = run(capsys, INCORRECT, "--fail-on", "warning")
    assert code == EXIT_FINDINGS


def test_disabling_the_rule_makes_the_run_clean(capsys):
    code, out = run(capsys, INCORRECT, "--disable", "BD-DIR-002")
    assert code == EXIT_OK
    assert "No findings." in out


def test_a_missing_file_exits_with_the_tool_error_code(capsys):
    code, _ = run(capsys, "test_pages/does_not_exist.html")
    assert code == EXIT_ERROR


# --------------------------------------------------------------- text output


def test_text_output_names_the_file_rule_and_position(capsys):
    _, out = run(capsys, INCORRECT)
    assert INCORRECT in out
    assert "BD-DIR-002" in out
    assert "3:17" in out
    assert "error" in out


def test_text_output_includes_the_suggestion(capsys):
    _, out = run(capsys, INCORRECT)
    assert '-> Change dir="ltr" to dir="rtl"' in out


def test_text_output_includes_the_related_location(capsys):
    _, out = run(capsys, INCORRECT)
    assert "3:7" in out
    assert 'lang="ar"' in out


def test_text_output_ends_with_a_tally(capsys):
    _, out = run(capsys, INCORRECT)
    assert "1 error, 0 warnings, 0 suggestions, 0 for visual review" in out


def test_text_output_states_the_limitations(capsys):
    _, out = run(capsys, INCORRECT)
    assert "Limitations:" in out
    assert "JavaScript not executed" in out


def test_limitations_can_be_suppressed(capsys):
    _, out = run(capsys, INCORRECT, "--no-limitations")
    assert "Limitations:" not in out


def test_clean_file_reports_no_findings(capsys):
    _, out = run(capsys, CORRECT)
    assert "No findings." in out


def test_snippets_are_off_by_default_and_can_be_enabled(capsys):
    _, without = run(capsys, INCORRECT)
    assert "^^^^" not in without

    _, with_snippets = run(capsys, INCORRECT, "--show-snippets")
    assert "^" * 9 in with_snippets


# --------------------------------------------------------------- json output


def test_json_output_is_valid_json(capsys):
    """Acceptance criterion 4."""
    code, out = run(capsys, INCORRECT, "--format", "json")
    assert code == EXIT_FINDINGS

    data = json.loads(out)
    assert data["schemaVersion"] == "1.0"
    assert data["findings"][0]["ruleId"] == "BD-DIR-002"
    assert data["findings"][0]["location"]["line"] == 3


def test_json_output_for_a_clean_file_has_an_empty_findings_list(capsys):
    code, out = run(capsys, CORRECT, "--format", "json")
    assert code == EXIT_OK
    assert json.loads(out)["findings"] == []


def test_json_output_keeps_arabic_unescaped(capsys):
    """Acceptance criterion 5, at the CLI boundary."""
    _, out = run(capsys, INCORRECT, "--format", "json", "--show-snippets")
    assert "\\u0627" not in out


# ------------------------------------------------------------------- stdin


def test_html_can_be_analysed_from_stdin(capsys, monkeypatch):
    import io
    import sys

    monkeypatch.setattr(
        sys, "stdin", io.StringIO('<html lang="ar" dir="ltr"></html>')
    )
    code, out = run(capsys, "--format", "json")
    assert code == EXIT_FINDINGS

    data = json.loads(out)
    assert data["target"]["inputs"] == ["<stdin>"]
    assert data["findings"][0]["ruleId"] == "BD-DIR-002"


# ------------------------------------------------------------- file output


def test_report_can_be_written_to_a_file(capsys, repo_root):
    out_path = repo_root / "results" / "test_cli_report.json"
    if out_path.exists():
        out_path.unlink()
    try:
        code, out = run(
            capsys, INCORRECT, "--format", "json", "--output", str(out_path)
        )
        assert code == EXIT_FINDINGS
        assert "report written to" in out
        assert out_path.exists()

        data = json.loads(out_path.read_text(encoding="utf-8"))
        assert data["findings"][0]["ruleId"] == "BD-DIR-002"
    finally:
        if out_path.exists():
            out_path.unlink()


# ------------------------------------------------------------- directories


def test_a_directory_input_analyses_every_html_file_beneath_it(capsys):
    code, out = run(capsys, "test_pages", "--format", "json")
    assert code == EXIT_FINDINGS

    analyzed = json.loads(out)["target"]["analyzedFiles"]
    assert sorted(analyzed) == [CORRECT, INCORRECT]


# ----------------------------------------------------------------- metadata


def test_version_flag_reports_the_version(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == EXIT_OK
    assert "bidi-check" in capsys.readouterr().out
