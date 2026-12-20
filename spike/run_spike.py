"""Print the technical spike's evidence. Run: python spike/run_spike.py

This regenerates the measurements recorded in docs/SPIKE_RESULTS.md. It is an
investigation script, not part of the tool: no detection rules are implemented
here. Its purpose is to show the parser facts and the SourceMap locating the
BD-DIR-002 problem on line 3 of test_pages/incorrect.html.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

import tinycss2  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402

from bidi_checker import SourceMap  # noqa: E402
from bidi_checker.console import configure_stdio  # noqa: E402

BACKENDS = ["html.parser", "html5lib", "lxml"]
TARGET = REPO_ROOT / "test_pages" / "incorrect.html"


def heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


def report_backends(source: str) -> None:
    heading("1. BeautifulSoup backends: source positions")
    print(f"{'backend':<12} {'<html> line':>11} {'sourcepos':>10}  meaning")
    for backend in BACKENDS:
        try:
            tag = BeautifulSoup(source, backend).find("html")
        except Exception as exc:  # A missing backend must not stop the spike.
            print(f"{backend:<12} {'n/a':>11} {'n/a':>10}  unavailable: {exc}")
            continue

        line, pos = tag.sourceline, tag.sourcepos
        if line is None:
            meaning = "NO POSITIONS -- unusable for findings"
        else:
            text = source.split("\n")[line - 1]
            if pos == text.index("<"):
                meaning = "offset of the opening '<'"
            elif pos == text.index(">"):
                meaning = "offset of the closing '>'"
            else:
                meaning = "offset of something else"
        print(f"{backend:<12} {str(line):>11} {str(pos):>10}  {meaning}")

    print("\nNeither backend reports attribute positions, which is why")
    print("bidi_checker.sourcemap exists.")


def report_css() -> None:
    heading("2. tinycss2: declaration positions")
    css = (
        "body {\n"
        "    direction: rtl;\n"
        "}\n"
        "\n"
        "@media (min-width: 40em) {\n"
        "    .a { margin-right: 4px; }\n"
        "}\n"
    )
    rules = tinycss2.parse_stylesheet(
        css, skip_whitespace=True, skip_comments=True
    )

    for rule in rules:
        if rule.type != "qualified-rule":
            continue
        for decl in tinycss2.parse_blocks_contents(rule.content):
            if decl.type == "declaration":
                print(f"  {decl.lower_name:<12} line={decl.source_line} "
                      f"col={decl.source_column}  (1-based, characters)")

    at_rule = next(r for r in rules if r.type == "at-rule")
    inner = tinycss2.parse_rule_list(
        at_rule.content, skip_whitespace=True, skip_comments=True
    )
    reparsed = tinycss2.parse_stylesheet(
        tinycss2.serialize(at_rule.content), skip_whitespace=True
    )
    print("\n  inside @media, '.a' is really on line 6:")
    print(
        f"    reusing the token list  -> "
        f"line {inner[0].source_line}  (correct)"
    )
    print(
        f"    serialise then re-parse -> "
        f"line {reparsed[0].source_line}  (WRONG)"
    )


def report_sourcemap(source: str) -> None:
    heading("3. SourceMap on test_pages/incorrect.html (the acceptance case)")
    soup = BeautifulSoup(source, "html.parser")
    tag = soup.find("html")
    smap = SourceMap(source, filename=str(TARGET.relative_to(REPO_ROOT)))

    print(f"  BeautifulSoup found <html> on line {tag.sourceline}")
    print(f"  attributes: {dict(tag.attrs)}")

    for name in ("lang", "dir"):
        attr = smap.attribute_of(tag, name)
        print(f"\n  {name}: line {attr.full.line}, "
              f"columns {attr.full.column}-{attr.full.end_column}"
              f"  value={attr.value.text!r} "
              f"at columns {attr.value.column}-{attr.value.end_column}")

    dir_attr = smap.attribute_of(tag, "dir")
    print("\n  The conflict BD-DIR-002 would report:")
    print("    " + smap.snippet(dir_attr.full).replace("\n", "\n    "))
    print('    lang="ar" is right-to-left, but dir="ltr" is declared.')


def report_encoding() -> None:
    heading("4. UTF-8 console output")
    arabic = "\u062d\u062c\u0632 \u0645\u0648\u0639\u062f"
    hebrew = "\u05e9\u05dc\u05d5\u05dd"
    print(f"  stdout encoding after configure_stdio(): {sys.stdout.encoding}")
    print(f"  Arabic: {arabic}")
    print(f"  Hebrew: {hebrew}")
    print("  If the two lines above are readable, FR-25 is satisfied here.")


def main() -> int:
    configure_stdio()
    source = io.open(TARGET, encoding="utf-8").read()
    print("BiDi UI Checker -- technical spike evidence")
    print(f"target: {TARGET.relative_to(REPO_ROOT)}")
    report_backends(source)
    report_css()
    report_sourcemap(source)
    report_encoding()
    print("\nSee docs/SPIKE_RESULTS.md for the written conclusions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
