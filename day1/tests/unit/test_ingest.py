"""The day-1 ingest: it converts only, checks the PDFs first, and finishes a batch despite one failure."""

from __future__ import annotations

from pathlib import Path

import pytest

from assistant import ingest
from assistant.corpus.manifest import Corpus, CorpusError
from assistant.ingestion.conversion import DoclingConverter, PageRange
from assistant.ingestion.pipeline import IngestionPipeline
from tests.fakes import FakeBackend, FakeDocument


class FailingOn(FakeBackend):
    def __init__(self, file: str) -> None:
        super().__init__()
        self.file = file

    def convert(self, source: Path, page_range: PageRange | None = None) -> FakeDocument:
        if source.name == self.file:
            raise RuntimeError("Docling could not read it")
        return super().convert(source, page_range)


def pipeline_for(corpus: Corpus, tmp_path: Path, backend: FakeBackend) -> IngestionPipeline:
    return IngestionPipeline(corpus, DoclingConverter(corpus, tmp_path / "docling", backend=backend))


def test_day_one_ingest_converts_only(capsys: pytest.CaptureFixture[str]) -> None:
    assert ingest.main([]) == 2
    assert "--convert-only" in capsys.readouterr().err


def test_a_failed_manual_is_reported_and_the_batch_goes_on(fake_corpus: Corpus, tmp_path: Path) -> None:
    summary = pipeline_for(fake_corpus, tmp_path, FailingOn("guide2.pdf")).convert(fake_corpus.select())
    assert [record.file for record in summary.converted] == ["guide1.pdf", "ref3.pdf"]
    assert summary.failures == ["guide2.pdf: Docling could not read it"]


def test_a_second_run_reads_the_cache(fake_corpus: Corpus, tmp_path: Path) -> None:
    backend = FakeBackend()
    pipeline = pipeline_for(fake_corpus, tmp_path, backend)
    pipeline.convert(fake_corpus.select(tiers=[1]))
    summary = pipeline.convert(fake_corpus.select(tiers=[1]))
    assert [record.file for record in summary.cached] == ["guide1.pdf"] and len(backend.calls) == 1


def test_edited_pdfs_ambiguous_page_ranges_and_empty_selections_are_refused(
    fake_corpus: Corpus, tmp_path: Path
) -> None:
    pipeline = pipeline_for(fake_corpus, tmp_path, FakeBackend())
    with pytest.raises(CorpusError, match="exactly one manual"):
        pipeline.convert(fake_corpus.select(), page_range=(1, 2))
    with pytest.raises(CorpusError, match="no manual"):
        pipeline.select(tiers=[1], files=["ref3.pdf"])
    (fake_corpus.data_dir / "guide1.pdf").write_bytes(b"edited")
    with pytest.raises(CorpusError, match="SHA-256"):
        pipeline.convert([fake_corpus.get("guide1.pdf")])
