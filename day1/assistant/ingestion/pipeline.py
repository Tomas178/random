"""The ingestion pipeline. On day 1 it converts; chunking, embedding and storing join it on day 2."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from assistant.corpus.manifest import Corpus, CorpusError, Manual
from assistant.ingestion.conversion import ConversionRecord, DoclingConverter, PageRange

log = logging.getLogger(__name__)


@dataclass
class ConversionSummary:
    records: list[ConversionRecord] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def converted(self) -> list[ConversionRecord]:
        return [record for record in self.records if not record.cached]

    @property
    def cached(self) -> list[ConversionRecord]:
        return [record for record in self.records if record.cached]


class IngestionPipeline:
    """Checks the chosen manuals against their pinned copies, then converts each one not yet in the cache."""

    def __init__(self, corpus: Corpus, converter: DoclingConverter) -> None:
        self.corpus = corpus
        self.converter = converter

    def select(self, tiers: Sequence[int] | None = None, files: Sequence[str] | None = None) -> list[Manual]:
        manuals = self.corpus.select(tiers, files)
        if not manuals:
            raise CorpusError("no manual matches those tiers and files")
        return manuals

    def convert(
        self,
        manuals: Sequence[Manual],
        *,
        page_range: PageRange | None = None,
        verify: bool = True,
        reconvert: bool = False,
    ) -> ConversionSummary:
        if page_range is not None and len(manuals) != 1:
            raise CorpusError("a page range needs exactly one manual (choose it with --files)")
        if verify:
            issues = self.corpus.verify(manuals, check_pages=False)
            if issues:
                raise CorpusError("; ".join(str(issue) for issue in issues))
        summary = ConversionSummary()
        for manual in manuals:
            try:
                summary.records.append(self.converter.ensure(manual, page_range, reconvert=reconvert))
            except Exception as exc:  # one failed manual must not stop a long batch; it is reported at the end
                log.exception("Converting %s failed", manual.file)
                summary.failures.append(f"{manual.file}: {exc}")
        return summary
