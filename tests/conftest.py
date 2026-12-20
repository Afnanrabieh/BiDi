"""Shared fixtures for the spike test suite."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# Arabic: "book an appointment" / Hebrew: "shalom"
ARABIC = "\u062d\u062c\u0632 \u0645\u0648\u0639\u062f"
HEBREW = "\u05e9\u05dc\u05d5\u05dd"


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def incorrect_html_path(repo_root: Path) -> Path:
    path = repo_root / "test_pages" / "incorrect.html"
    assert path.exists(), "test_pages/incorrect.html is a required fixture"
    return path


@pytest.fixture(scope="session")
def incorrect_html(incorrect_html_path: Path) -> str:
    return io.open(incorrect_html_path, encoding="utf-8").read()


@pytest.fixture(scope="session")
def correct_html(repo_root: Path) -> str:
    path = repo_root / "test_pages" / "correct.html"
    assert path.exists(), "test_pages/correct.html is a required fixture"
    return io.open(path, encoding="utf-8").read()


FIXTURES = REPO_ROOT / "tests" / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture(scope="session")
def clean_corpus() -> list[Path]:
    """Correct pages. These must produce zero Error findings (NFR-02)."""
    files = sorted((FIXTURES / "clean").glob("*.html"))
    assert files, "the clean corpus must not be empty"
    return files


@pytest.fixture(scope="session")
def positive_corpus() -> list[Path]:
    """Pages that each contain a known problem."""
    files = sorted((FIXTURES / "positive").glob("*.html"))
    assert files, "the positive corpus must not be empty"
    return files


def read_fixture(relative: str) -> str:
    return io.open(FIXTURES / relative, encoding="utf-8").read()
