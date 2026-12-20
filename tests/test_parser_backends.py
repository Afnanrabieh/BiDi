"""Pin down what each BeautifulSoup backend reports for positions.

These tests are the executable form of the backend comparison in
docs/SPIKE_RESULTS.md. They exist so that an upgrade of beautifulsoup4,
html5lib or lxml cannot silently change the behaviour the SourceMap relies on.
"""

from __future__ import annotations

import pytest
from bs4 import BeautifulSoup

HTML_PARSER = "html.parser"


def _soup(markup: str, backend: str) -> BeautifulSoup:
    return BeautifulSoup(markup, backend)


# --------------------------------------------------------------- line numbers


@pytest.mark.parametrize("backend", [HTML_PARSER, "html5lib"])
def test_supported_backends_report_line_numbers(incorrect_html, backend):
    if backend == "html5lib":
        pytest.importorskip("html5lib")
    soup = _soup(incorrect_html, backend)
    assert soup.find("html").sourceline == 3
    assert soup.find("h1").sourceline == 12
    assert soup.find("button").sourceline == 16


def test_lxml_backend_reports_no_source_positions(incorrect_html):
    """lxml must never be used as the production backend.

    It parses correctly but discards positions, which would silently strip the
    location from every finding. Verified against lxml 6.2.1.
    """
    pytest.importorskip("lxml")
    tag = _soup(incorrect_html, "lxml").find("html")
    assert tag is not None, "lxml should still parse the document"
    assert tag.sourceline is None
    assert tag.sourcepos is None


# ----------------------------------------------------------- sourcepos differs


def test_html_parser_sourcepos_is_the_opening_bracket(incorrect_html):
    tag = _soup(incorrect_html, HTML_PARSER).find("html")
    line = incorrect_html.split("\n")[tag.sourceline - 1]
    assert tag.sourcepos == line.index("<")


def test_html5lib_sourcepos_is_the_closing_bracket(incorrect_html):
    pytest.importorskip("html5lib")
    tag = _soup(incorrect_html, "html5lib").find("html")
    line = incorrect_html.split("\n")[tag.sourceline - 1]
    assert tag.sourcepos == line.index(">")


def test_the_two_backends_disagree_about_sourcepos(incorrect_html):
    """The reason SourceMap uses sourceline only and never sourcepos."""
    pytest.importorskip("html5lib")
    a = _soup(incorrect_html, HTML_PARSER).find("html").sourcepos
    b = _soup(incorrect_html, "html5lib").find("html").sourcepos
    assert a != b, "if these agree, re-read docs/SPIKE_RESULTS.md"


# --------------------------------------------------- neither gives attributes


@pytest.mark.parametrize("backend", [HTML_PARSER, "html5lib"])
def test_no_backend_exposes_attribute_positions(incorrect_html, backend):
    """Justifies the existence of the SourceMap module."""
    if backend == "html5lib":
        pytest.importorskip("html5lib")
    tag = _soup(incorrect_html, backend).find("html")
    position_api = {
        name for name in dir(tag) if "pos" in name or "line" in name
    }
    assert position_api & {"sourceline", "sourcepos"}
    assert not any("attr" in name for name in position_api)


# -------------------------------------------------------------- edge cases


@pytest.mark.parametrize("backend", [HTML_PARSER, "html5lib"])
def test_malformed_markup_does_not_raise(backend):
    if backend == "html5lib":
        pytest.importorskip("html5lib")
    bad = (
        '<html lang="he" dir="ltr">\n<body>\n'
        "<div><p>text</div>\n<span>x\n</body>"
    )
    soup = _soup(bad, backend)
    assert soup.find("p").sourceline == 3


@pytest.mark.parametrize("backend", [HTML_PARSER, "html5lib"])
def test_crlf_line_endings_do_not_shift_line_numbers(incorrect_html, backend):
    if backend == "html5lib":
        pytest.importorskip("html5lib")
    crlf = incorrect_html.replace("\n", "\r\n")
    assert _soup(crlf, backend).find("html").sourceline == 3


def test_html_parser_is_unaffected_by_a_utf8_bom(incorrect_html):
    soup = _soup("\ufeff" + incorrect_html, HTML_PARSER)
    assert soup.find("html").sourceline == 3


@pytest.mark.xfail(
    reason="html5lib miscounts the first line when a UTF-8 BOM is present "
    "(reports 2 instead of 3). One reason html.parser is the default backend.",
    strict=True,
)
def test_html5lib_is_affected_by_a_utf8_bom(incorrect_html):
    pytest.importorskip("html5lib")
    soup = _soup("\ufeff" + incorrect_html, "html5lib")
    assert soup.find("html").sourceline == 3
