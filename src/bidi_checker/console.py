"""UTF-8 safe console output.

The default console code page on the development machine for this project is
``cp1252``, which cannot encode Arabic or Hebrew: writing an Arabic snippet to
stdout raises ``UnicodeEncodeError``. Since every report this tool produces
contains RTL text, that would fail on exactly the inputs the tool exists for.

This module reconfigures the standard streams to UTF-8 and provides a fallback
for streams that cannot be reconfigured. Requirement FR-25.
"""

from __future__ import annotations

import io
import sys

__all__ = ["configure_stdio", "safe_text"]


def configure_stdio(errors: str = "replace") -> bool:
    """Switch stdout and stderr to UTF-8. Return True if both succeeded.

    ``errors='replace'`` means an un-encodable character degrades to a
    replacement character rather than raising -- output is never lost to a
    crash (NFR-03).
    """
    ok = True
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            ok = False
            continue
        try:
            reconfigure(encoding="utf-8", errors=errors)
        except (ValueError, OSError):
            ok = False
    return ok


def safe_text(text: str, stream: io.TextIOBase | None = None) -> str:
    """Return ``text`` if the stream can encode it, else an escaped form.

    Used as a last resort when :func:`configure_stdio` could not switch the
    stream -- a redirected pipe on an old Windows shell, for example.
    """
    stream = stream if stream is not None else sys.stdout
    encoding = getattr(stream, "encoding", None) or "utf-8"
    try:
        text.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return text.encode("unicode_escape").decode("ascii")
    return text
