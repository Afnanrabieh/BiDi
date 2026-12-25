"""Recognise server-side and client-side template interpolation.

An attribute value such as ``dir="{{ direction }}"`` is not an HTML mistake:
the real value is substituted before a browser ever sees it. BD-DIR-003 would
otherwise report every templated page as having an invalid ``dir``, which is
exactly the exemption its specification asks for -- see the note under
BD-DIR-003 in docs/DETECTION_RULES.md pointing at the syntaxes listed for
BD-MIX-002.

The module is deliberately generous. Being wrong here suppresses an Error
rather than inventing one, which is the direction NFR-01 asks a rule to err
in, and BD-MIX-002 will reuse the same patterns on text nodes.
"""

from __future__ import annotations

import re

__all__ = ["INTERPOLATION_PATTERNS", "is_interpolated"]

# The syntaxes named in docs/DETECTION_RULES.md under BD-MIX-002.
INTERPOLATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    # {{ x }}   Mustache, Jinja, Vue, Angular
    re.compile(r"\{\{.*?\}\}", re.DOTALL),
    # {% x %}   Jinja, Liquid, Django
    re.compile(r"\{%.*?%\}", re.DOTALL),
    # ${ x }    JavaScript template literals, Thymeleaf
    re.compile(r"\$\{.*?\}", re.DOTALL),
    # <%= x %>  ERB, EJS, ASP
    re.compile(r"<%=?.*?%>", re.DOTALL),
    # { x }     str.format, Handlebars
    re.compile(r"\{[^{}]*\}"),
    # %(name)s  printf-style, named
    re.compile(r"%\([A-Za-z_]\w*\)[sdifrgex]"),
    # %s        printf-style, positional
    re.compile(r"%[sdifrgex](?![A-Za-z0-9_])"),
)


def is_interpolated(value: str) -> bool:
    """True when ``value`` holds a template placeholder of any known syntax.

    Containment, not a whole-value match: ``dir="rtl-{{ suffix }}"`` is still
    a value this tool cannot evaluate.
    """
    return any(pattern.search(value) for pattern in INTERPOLATION_PATTERNS)
