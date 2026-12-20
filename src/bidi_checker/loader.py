"""Finding and reading input files.

Offline by design: nothing here opens a network connection (FR-08).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "HTML_SUFFIXES",
    "IGNORED_DIRECTORIES",
    "LoadError",
    "LoadedFile",
    "discover",
    "read_source",
]

HTML_SUFFIXES = frozenset({".html", ".htm"})

IGNORED_DIRECTORIES = frozenset(
    {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", "dist",
     "build"}
)


class LoadError(Exception):
    """A file could not be read or decoded. Reported, never a crash (FR-05)."""


@dataclass(frozen=True)
class LoadedFile:
    """A decoded source file, with the path to show in findings."""

    path: Path
    display_path: str
    source: str


def discover(target: Path) -> list[Path]:
    """Return the HTML files to analyse for one input path.

    A file is returned as given; a directory is walked recursively, skipping
    the directories in :data:`IGNORED_DIRECTORIES`.
    """
    if target.is_file():
        return [target]
    if not target.is_dir():
        raise LoadError(f"no such file or directory: {target}")

    found = [
        path
        for path in sorted(target.rglob("*"))
        if path.is_file()
        and path.suffix.lower() in HTML_SUFFIXES
        and not _is_ignored(path)
    ]
    return found


def _is_ignored(path: Path) -> bool:
    return any(part in IGNORED_DIRECTORIES for part in path.parts)


def read_source(path: Path, encoding: str = "utf-8") -> str:
    """Read a file as text, stripping a UTF-8 BOM if present.

    The BOM is removed before parsing so that line numbers are unaffected by
    it, and so no parser backend can miscount the first line.
    """
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise LoadError(f"cannot read {path}: {exc}") from exc

    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError as exc:
        raise LoadError(
            f"cannot decode {path} as {encoding}: {exc.reason}. "
            f"Pass --encoding if the file uses another encoding."
        ) from exc

    return text.lstrip("\ufeff")


def load(
    path: Path,
    root: Path | None = None,
    encoding: str = "utf-8",
) -> LoadedFile:
    """Read a file and work out the path to display in findings."""
    source = read_source(path, encoding=encoding)
    return LoadedFile(
        path=path,
        display_path=display_path_for(path, root),
        source=source,
    )


def display_path_for(path: Path, root: Path | None = None) -> str:
    """Prefer a path relative to the working directory, with / separators."""
    base = root if root is not None else Path.cwd()
    try:
        relative = path.resolve().relative_to(base.resolve())
    except ValueError:
        return path.as_posix()
    return relative.as_posix()
