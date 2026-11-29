"""Shared fixtures. Day-1 tests never call OpenAI, never need an index, and never load Docling's models."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from assistant.config import Settings
from assistant.core import Assistant
from assistant.corpus.manifest import Corpus
from tests.fakes import make_corpus


@pytest.fixture(autouse=True)
def default_core() -> Iterator[None]:
    """Every test starts and ends with the default (stub) core behind `answer()`."""
    Assistant.set_default(None)
    yield
    Assistant.set_default(None)


@pytest.fixture
def fake_corpus(tmp_path: Path) -> Corpus:
    """Three fake manuals, one per tier."""
    return make_corpus(tmp_path, {"guide1.pdf": (1, 40), "guide2.pdf": (2, 30), "ref3.pdf": (3, 20)})


@pytest.fixture(scope="session")
def real_corpus() -> Corpus:
    """The 33 pinned PDFs, in data/ or wherever ZOS_DATA_DIR points. Tests that use it skip without them."""
    settings = Settings.load()
    corpus = Corpus.load(settings.data_dir)
    missing = [manual.file for manual in corpus if not corpus.path(manual).is_file()]
    if missing:
        pytest.skip(f"{len(missing)} of the pinned PDFs are not in {settings.data_dir} (set ZOS_DATA_DIR)")
    return corpus
