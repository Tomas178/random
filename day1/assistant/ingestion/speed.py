"""Checking Docling's speed on this laptop, and what converting the corpus would take at that speed."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from assistant.corpus.manifest import Corpus, Manual
from assistant.ingestion.conversion import ConversionRecord, DoclingConverter, PageRange


@dataclass(frozen=True)
class Projection:
    label: str
    pages: int
    minutes: float


class SpeedCheck:
    """Times a conversion of sample pages after a one-page warm-up, then projects the corpus from it.

    The warm-up is not timed: the first conversion loads Docling's models (and downloads them once).
    It converts into a temporary folder, so the shared cache is never touched.
    """

    def __init__(self, corpus: Corpus, converter_for: Callable[[Path], DoclingConverter]) -> None:
        self.corpus = corpus
        self.converter_for = converter_for

    @staticmethod
    def sample(manual: Manual, pages: int) -> PageRange:
        """`pages` consecutive pages from the middle of the manual, where the body text is."""
        pages = max(1, min(pages, manual.pages))
        first = (manual.pages - pages) // 2 + 1
        return first, first + pages - 1

    def run(self, manual: Manual, pages: int) -> ConversionRecord:
        first, last = self.sample(manual, pages)
        with tempfile.TemporaryDirectory() as folder:
            converter = self.converter_for(Path(folder))
            converter.convert(manual, (first, first))  # the warm-up
            return converter.convert(manual, (first, last))

    def projection(self, seconds_per_page: float) -> list[Projection]:
        groups = [
            ("Tier 1", self.corpus.select(tiers=[1])),
            ("Tiers 2-3", self.corpus.select(tiers=[2, 3])),
            (f"All {len(self.corpus)} manuals", list(self.corpus)),
        ]
        projections = []
        for label, manuals in groups:
            pages = sum(manual.pages for manual in manuals)
            projections.append(Projection(label, pages, pages * seconds_per_page / 60))
        return projections
