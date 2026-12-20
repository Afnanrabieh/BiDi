"""Verify that tinycss2 reports usable source positions for CSS declarations.

CSS findings (BD-CSS-*, BD-INH-*) need a line and column per declaration, so
this pins the behaviour the rule engine will depend on.
"""

from __future__ import annotations

import tinycss2

CSS = """body {
    direction: rtl;
    text-align: right;
}

.card {
    margin-inline-start: 16px;
    margin-left: 8px;
}

@media (max-width: 600px) {
    .avatar { margin-right: 12px; }
}
"""


def _rules(css: str = CSS):
    return tinycss2.parse_stylesheet(
        css, skip_whitespace=True, skip_comments=True
    )


def _declarations(rule):
    return [
        d
        for d in tinycss2.parse_blocks_contents(rule.content)
        if d.type == "declaration"
    ]


def test_qualified_rules_report_their_line():
    rules = _rules()
    lines = {
        tinycss2.serialize(r.prelude).strip(): r.source_line
        for r in rules
        if r.type == "qualified-rule"
    }
    assert lines["body"] == 1
    assert lines[".card"] == 6


def test_declarations_report_line_and_column():
    body = _rules()[0]
    decls = {
        d.lower_name: (d.source_line, d.source_column)
        for d in _declarations(body)
    }
    assert decls["direction"] == (2, 5)
    assert decls["text-align"] == (3, 5)


def test_css_columns_are_one_based():
    """tinycss2 columns are 1-based, matching SourceMap's convention."""
    css = ".x { direction: rtl; }"
    decl = _declarations(_rules(css)[0])[0]
    assert decl.source_column == css.index("direction") + 1


def test_css_columns_count_characters_not_bytes():
    """An Arabic string earlier on the line must not shift later columns."""
    arabic = "\u0645\u0631\u062d\u0628\u0627"  # mar-ha-ban
    css = f'.x {{ content: "{arabic}"; direction: rtl; }}'
    decls = {
        d.lower_name: d.source_column
        for d in _declarations(_rules(css)[0])
    }
    assert decls["direction"] == css.index("direction") + 1


def test_logical_and_physical_declarations_are_separately_located():
    """Data BD-CSS-006 needs: both declarations, each with its own line."""
    card = [
        r
        for r in _rules()
        if tinycss2.serialize(r.prelude).strip() == ".card"
    ][0]
    decls = {d.lower_name: d.source_line for d in _declarations(card)}
    assert decls["margin-inline-start"] == 7
    assert decls["margin-left"] == 8


def test_at_rule_contents_keep_original_positions_when_token_list_is_reused():
    """Important implementation detail.

    Re-serialising an at-rule's content and re-parsing it RESETS positions to
    be relative to the serialised fragment. Passing the token list straight to
    parse_rule_list preserves the original file positions. The rule engine must
    do the latter.
    """
    at_rule = [r for r in _rules() if r.type == "at-rule"][0]
    assert at_rule.source_line == 11

    # Correct: reuse the token list.
    inner = tinycss2.parse_rule_list(
        at_rule.content, skip_whitespace=True, skip_comments=True
    )
    assert inner[0].source_line == 12
    assert _declarations(inner[0])[0].source_line == 12

    # Wrong: serialise then re-parse. Kept as a guard against regressing to it.
    reparsed = tinycss2.parse_stylesheet(
        tinycss2.serialize(at_rule.content), skip_whitespace=True
    )
    assert reparsed[0].source_line != 12


def test_malformed_css_yields_error_nodes_rather_than_raising():
    bad = "body { direction: ; }\n.x { color }\n.y { margin-left: 4px }"
    rules = tinycss2.parse_stylesheet(bad, skip_whitespace=True)
    assert rules, "parser should still return something"
    assert all(hasattr(r, "source_line") for r in rules)


def test_inline_style_attribute_can_be_parsed_for_declarations():
    """Inline style="" attributes are in MVP scope (FR-06)."""
    decls = tinycss2.parse_blocks_contents("direction: ltr; margin-left: 4px")
    names = [d.lower_name for d in decls if d.type == "declaration"]
    assert names == ["direction", "margin-left"]
