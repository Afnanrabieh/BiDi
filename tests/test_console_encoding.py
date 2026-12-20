"""UTF-8 output tests -- requirement FR-25, test cases EN-01..EN-05.

The default console code page on this project's development machine is cp1252,
which cannot encode Arabic or Hebrew. These tests reproduce that condition with
a synthetic stream so the behaviour is checked everywhere, not only on Windows.
"""

from __future__ import annotations

import io
import json
import sys

import pytest

from bidi_checker.console import configure_stdio, safe_text
from conftest import ARABIC, HEBREW


def _cp1252_stream() -> io.TextIOWrapper:
    """A text stream that behaves like a default Windows console."""
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict")


# ------------------------------------------- the problem being guarded against


@pytest.mark.parametrize("text", [ARABIC, HEBREW])
def test_cp1252_stream_really_cannot_encode_rtl_text(text):
    """Establishes the premise: without a fix, writing RTL text raises."""
    stream = _cp1252_stream()
    with pytest.raises(UnicodeEncodeError):
        stream.write(text)
        stream.flush()


# ----------------------------------------------------------------- the fix


@pytest.mark.parametrize("text", [ARABIC, HEBREW])
def test_configure_stdio_makes_rtl_output_writable(monkeypatch, text):
    """EN-01: after configure_stdio, RTL text writes as UTF-8."""
    raw = io.BytesIO()
    err = io.BytesIO()
    monkeypatch.setattr(
        sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252")
    )
    monkeypatch.setattr(
        sys, "stderr", io.TextIOWrapper(err, encoding="cp1252")
    )

    assert configure_stdio() is True
    sys.stdout.write(text)
    sys.stdout.flush()
    assert raw.getvalue().decode("utf-8") == text


def test_configure_stdio_reports_failure_it_cannot_change(monkeypatch):
    class NoReconfigure:
        encoding = "cp1252"

        def write(self, _):
            return 0

    monkeypatch.setattr(sys, "stdout", NoReconfigure())
    monkeypatch.setattr(sys, "stderr", NoReconfigure())
    assert configure_stdio() is False


# ------------------------------------------------------------- the fallback


def test_safe_text_escapes_when_the_stream_cannot_encode():
    escaped = safe_text(ARABIC, stream=_cp1252_stream())
    assert escaped != ARABIC
    assert escaped.isascii()
    assert "\\u062d" in escaped
    _cp1252_stream().write(escaped)  # must not raise


def test_safe_text_passes_rtl_through_a_utf8_stream():
    utf8 = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    assert safe_text(ARABIC, stream=utf8) == ARABIC


def test_safe_text_leaves_ascii_alone():
    assert safe_text("plain ascii", stream=_cp1252_stream()) == "plain ascii"


# ------------------------------------------------------- JSON report output


def test_json_report_round_trips_rtl_text_unescaped():
    """EN-02 and EN-03: UTF-8, ensure_ascii=False, byte-for-byte round trip."""
    payload = {"snippet": f"<h1>{ARABIC}</h1>", "hebrew": HEBREW}
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    assert ARABIC.encode("utf-8") in encoded
    assert b"\\u" not in encoded
    assert json.loads(encoded.decode("utf-8")) == payload


def test_json_report_written_to_a_utf8_stream_round_trips():
    """EN-02 against a stream, which is how the reporter will write files.

    A real temporary file would be a closer test, but pytest's tmp_path
    fixture is unavailable in this project's sandboxed test environment
    (PermissionError on the system temp directory). The read half of the
    file path is covered by test_rtl_text_survives_the_source_file_read,
    which reads real UTF-8 Arabic off disk.
    """
    payload = {"findings": [{"snippet": ARABIC}, {"snippet": HEBREW}]}
    raw = io.BytesIO()
    handle = io.TextIOWrapper(raw, encoding="utf-8", newline="\n")
    json.dump(payload, handle, ensure_ascii=False)
    handle.flush()

    assert json.loads(raw.getvalue().decode("utf-8")) == payload


# ------------------------------------------------------ no corruption anywhere


def test_rtl_text_survives_the_source_file_read(incorrect_html):
    """The Arabic in test_pages/incorrect.html must load uncorrupted."""
    assert "\ufffd" not in incorrect_html
    assert ARABIC in incorrect_html  # "book an appointment" in the <h1>
