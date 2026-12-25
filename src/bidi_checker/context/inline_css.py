"""Does the document's own markup set CSS ``direction`` on its root?

BD-DIR-001's detection logic has three conditions, and this module answers the
third: "no CSS rule sets ``direction`` on ``html``, ``:root``, or ``body``".
Without it the rule reports a page whose base direction *is* declared, only in
CSS rather than in the ``dir`` attribute -- the case that belongs to
BD-INH-002 ("direction set in CSS only, not via dir"), and the case the test
plan's BD-DIR-001 matrix names as `clean_css_direction_root.html`.

Scope. This is a guard on one HTML rule, not the CSS analysis pipeline: it
reads only what the HTML file itself carries -- its ``<style>`` elements and
the ``style`` attribute of ``<html>`` and ``<body>``. Stylesheets pulled in by
``<link>`` are not loaded, so a page that declares its direction only in an
external stylesheet is still reported. That limitation is documented under
BD-DIR-001 and it is the honest consequence of the MVP not resolving the
cascade (standing limitation 1 in every report).

Parsing uses tinycss2, whose source positions and nesting behaviour are pinned
by tests/test_css_positions.py, rather than a regular expression that would
misread a declaration inside a comment or a string.
"""

from __future__ import annotations

import re

import tinycss2
from bs4 import BeautifulSoup
from bs4.element import Tag

__all__ = [
    "ROOT_SELECTOR_NAMES",
    "declares_direction_for",
    "declares_root_direction",
]

# Selectors that reach the document's base direction. ``:root`` is <html> in
# an HTML document, and <body> is where authors most often put it.
ROOT_SELECTOR_NAMES = ("html", "body")

# Match a bare type selector, so ``.body-text``, ``#html`` and ``my-body`` do
# not count as targeting the root.
_ROOT_TYPE_SELECTOR = re.compile(
    r"(?<![\w.#\-])(?:" + "|".join(ROOT_SELECTOR_NAMES) + r")(?![\w\-])",
    re.IGNORECASE,
)

# Elements whose style attribute sets the base direction directly.
_ROOT_ELEMENTS = ("html", "body")


def declares_root_direction(soup: BeautifulSoup) -> bool:
    """True when the markup sets CSS ``direction`` on the root or body."""
    for name in _ROOT_ELEMENTS:
        element = soup.find(name)
        if isinstance(element, Tag):
            style = element.get("style")
            if isinstance(style, str) and _declares_direction(style):
                return True

    for style_element in soup.find_all("style"):
        if _stylesheet_sets_root_direction(style_element.get_text()):
            return True
    return False


# --------------------------------------------------------------- internals


def _declares_direction(block: object) -> bool:
    """True when a declaration block contains a ``direction`` declaration."""
    for node in tinycss2.parse_blocks_contents(block):
        if node.type == "declaration" and node.lower_name == "direction":
            return True
    return False


def _stylesheet_sets_root_direction(css: str) -> bool:
    return _rules_set_root_direction(
        tinycss2.parse_stylesheet(
            css, skip_whitespace=True, skip_comments=True
        )
    )


def _rules_set_root_direction(rules) -> bool:
    """Walk rules, descending into at-rules such as ``@media``."""
    for rule in rules:
        if rule.type == "qualified-rule":
            selector = tinycss2.serialize(rule.prelude)
            if _targets_root(selector) and _declares_direction(rule.content):
                return True
        elif rule.type == "at-rule" and rule.content is not None:
            nested = tinycss2.parse_rule_list(
                rule.content, skip_whitespace=True, skip_comments=True
            )
            if _rules_set_root_direction(nested):
                return True
    return False


def _targets_root(selector: str) -> bool:
    """True when any selector in the list reaches ``html``, ``:root`` or body.

    Generous on purpose: ``[dir="rtl"] body`` mentions ``body`` and counts.
    An over-broad match here costs a missed BD-DIR-001, never a wrong one.
    """
    lowered = selector.lower()
    if ":root" in lowered:
        return True
    return _ROOT_TYPE_SELECTOR.search(lowered) is not None


# ------------------------------------------------- the html/body distinction

# BD-DIR-004 needs what :func:`declares_root_direction` deliberately blurs.
# That function answers one question -- "is the base direction declared in CSS
# anywhere that reaches it?" -- and lumps html, :root and body together,
# because for BD-DIR-001 any of them means "declared, so stay silent".
#
# BD-DIR-004 asks the opposite pair of questions and must keep them apart: is
# the direction declared *at the root* (html/:root), and is it declared
# *below* it (body)? The first suppresses the rule, the second triggers it, so
# conflating them would make the rule either silent or wrong everywhere.
#
# ``declares_root_direction`` is left exactly as it is: it is BD-DIR-001's
# guard, and three of its thirteen tests pin the lumped behaviour.

# Which element a query is about.
_ROOT_TARGET = "root"
_BODY_TARGET = "body"

# Splits a complex selector at its combinators, so the last piece is the
# *subject* -- the element the rule actually styles. ``body > div`` styles a
# div, not the body, and must not count as declaring body's direction.
_COMBINATOR = re.compile(r"\s*[>+~]\s*|\s+")

# A type selector for one element name, as a whole word.
_TYPE_SELECTOR = r"(?<![\w.#\-])%s(?![\w\-])"


def declares_direction_for(soup: BeautifulSoup, target: str) -> bool:
    """True when the markup sets CSS ``direction`` on ``target``.

    ``target`` is ``"root"`` for ``html`` and ``:root``, or ``"body"`` for
    ``body``. Both the ``style`` attribute of the element and the document's
    ``<style>`` elements are read; linked stylesheets are not loaded, exactly
    as for :func:`declares_root_direction`.

    For ``"body"`` the match is on the selector's *subject*, not on a mention
    anywhere in it, because a false positive here produces a wrong finding
    rather than a missed one. For ``"root"`` a mention is enough, which keeps
    it consistent with :func:`declares_root_direction`: over-matching there
    only ever silences BD-DIR-004, which is the safe direction to be wrong in.
    """
    element_name = "html" if target == _ROOT_TARGET else _BODY_TARGET
    element = soup.find(element_name)
    if isinstance(element, Tag):
        style = element.get("style")
        if isinstance(style, str) and _declares_direction(style):
            return True

    for style_element in soup.find_all("style"):
        if _stylesheet_sets_direction_for(style_element.get_text(), target):
            return True
    return False


def _stylesheet_sets_direction_for(css: str, target: str) -> bool:
    return _rules_set_direction_for(
        tinycss2.parse_stylesheet(
            css, skip_whitespace=True, skip_comments=True
        ),
        target,
    )


def _rules_set_direction_for(rules, target: str) -> bool:
    """As :func:`_rules_set_root_direction`, for one element only."""
    for rule in rules:
        if rule.type == "qualified-rule":
            selector = tinycss2.serialize(rule.prelude)
            if _targets(selector, target) and _declares_direction(
                rule.content
            ):
                return True
        elif rule.type == "at-rule" and rule.content is not None:
            nested = tinycss2.parse_rule_list(
                rule.content, skip_whitespace=True, skip_comments=True
            )
            if _rules_set_direction_for(nested, target):
                return True
    return False


def _targets(selector: str, target: str) -> bool:
    if target == _ROOT_TARGET:
        return _targets_root_element(selector)
    return _targets_body(selector)


def _targets_root_element(selector: str) -> bool:
    """True when a selector in the list reaches ``html`` or ``:root``."""
    lowered = selector.lower()
    if ":root" in lowered:
        return True
    return re.search(_TYPE_SELECTOR % "html", lowered) is not None


def _targets_body(selector: str) -> bool:
    """True when ``body`` is the subject of a selector in the list."""
    for one in selector.split(","):
        subject = _COMBINATOR.split(one.strip())[-1] if one.strip() else ""
        if re.search(_TYPE_SELECTOR % _BODY_TARGET, subject.lower()):
            return True
    return False
