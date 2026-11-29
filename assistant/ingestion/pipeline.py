"""The ingestion pipeline behind `python -m assistant.ingest`: verify, convert, chunk, embed, store.

A full run rebuilds each chunker's collection from scratch (no orphaned chunks); a partial run
replaces only the selected manuals' chunks. The BM25 index is rebuilt from the store either way.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from assistant.config import Settings
from assistant.corpus.manifest import Corpus, CorpusError, ExtraDocument, Manual
from assistant.ingestion.builder import ChunkBuilder
from assistant.ingestion.chunk import Chunk
from assistant.ingestion.chunkers.base import Chunker
from assistant.ingestion.chunkers.docling_chunker import DoclingHybridChunker, DoclingManualChunker
from assistant.ingestion.chunkers.markdown_chunker import MarkdownChunker
from assistant.ingestion.chunkers.message_chunker import MessageCatalogueChunker
from assistant.ingestion.chunkers.pypdf_chunker import PypdfPageChunker
from assistant.ingestion.conversion import DoclingConverter, PageRange
from assistant.ingestion.quality import ChunkQualityReport
from assistant.ingestion.tokens import TokenCounter
from assistant.retrievers.bm25 import Bm25Index
from assistant.store.chunk_store import ChunkStore

CHUNKER_CHOICES = ("docling", "pypdf")


@dataclass
class IngestResult:
    chunker: str
    chunks: int
    stored: int
    seconds: float
    summary: dict
    problems: list[str]


class IngestionPipeline:
    """Verifies the corpus, chunks every selected manual with each chunker, and stores the result."""

    def __init__(self, settings: Settings, corpus: Corpus | None = None, log: Callable[[str], None] = print) -> None:
        self.settings = settings
        self.corpus = corpus or Corpus.load(settings.data_dir)
        self.converter = DoclingConverter(self.corpus, settings.docling_dir)
        self.tokens = TokenCounter(settings.embedding_model, settings.embedding_model_revision)
        self.log = log

    def make_chunker(self, name: str, page_range: PageRange | None = None, reconvert: bool = False) -> Chunker:
        if name == "docling":
            hybrid = DoclingHybridChunker(
                self.settings.embedding_model,
                self.settings.chunk_max_tokens,
                revision=self.settings.embedding_model_revision,
            )
            messages = MessageCatalogueChunker(self.tokens, self.settings.chunk_max_tokens)
            return DoclingManualChunker(self.converter, hybrid, messages, page_range, reconvert)
        if name == "pypdf":
            return PypdfPageChunker(
                self.tokens, self.settings.pypdf_window_tokens, self.settings.pypdf_overlap_tokens, page_range
            )
        raise ValueError(f"Unknown chunker {name!r}; expected one of {CHUNKER_CHOICES}")

    def select(self, tiers: Sequence[int] | None, files: Sequence[str] | None) -> list[Manual]:
        manuals = self.corpus.select(tiers, files)
        if not manuals:
            raise CorpusError("No manuals match the selection.")
        return manuals

    def verify(self, manuals: Sequence[Manual]) -> None:
        self.log(f"Verifying {len(manuals)} PDF(s) against the pinned checksums and page counts ...")
        issues = self.corpus.verify(manuals)
        if issues:
            raise CorpusError("Corpus check failed:\n  " + "\n  ".join(map(str, issues)))

    def convert(self, manuals: Sequence[Manual], page_range: PageRange | None = None, reconvert: bool = False) -> None:
        for number, manual in enumerate(manuals, start=1):
            state = "cached" if self.converter.is_cached(manual, page_range) and not reconvert else "converting"
            self.log(f"[{number}/{len(manuals)}] {manual.file} ({manual.pages} pages): {state}")
            self.converter.load_or_convert(manual, page_range, reconvert=reconvert)

    def extras_for(self, tiers: Sequence[int] | None, files: Sequence[str] | None) -> list[ExtraDocument]:
        """corpus_extra/ documents join every run except one limited to named manuals."""
        if files:
            return []
        return [extra for extra in self.corpus.extras if not tiers or extra.tier in tiers]

    def ingest(
        self,
        chunker_name: str,
        manuals: Sequence[Manual],
        *,
        partial: bool,
        page_range: PageRange | None = None,
        reconvert: bool = False,
        extras: Sequence[ExtraDocument] = (),
    ) -> IngestResult:
        started = time.perf_counter()
        chunker = self.make_chunker(chunker_name, page_range, reconvert)
        builder = ChunkBuilder(chunker.name, self.settings.embedding_model, self.corpus.zos_release)
        chunks: list[Chunk] = []
        for number, manual in enumerate(manuals, start=1):
            self.log(f"[{chunker_name} {number}/{len(manuals)}] chunking {manual.file} ({manual.title})")
            structure = self.corpus.structure(manual)
            chunks.extend(builder.build(manual, structure, chunker.chunk(manual, structure)))
        markdown = MarkdownChunker(self.tokens, self.settings.chunk_max_tokens)
        for extra in extras:
            self.log(f"[{chunker_name}] chunking {extra.document} ({extra.title})")
            content = self.corpus.extra_path(extra).read_bytes()
            chunks.extend(builder.build_extra(extra, content, markdown.drafts(content.decode("utf-8"), extra.title)))
        report = ChunkQualityReport(chunker.name, self.tokens).add_all(chunks)
        store = ChunkStore(self.settings, chunker=chunker_name)
        self.log(f"[{chunker_name}] embedding and storing {len(chunks)} chunks in {store.name} ...")
        if partial:
            documents = [m.file for m in manuals] + [e.document for e in extras]
            stored = store.replace_documents(chunks, documents)
        else:
            stored = store.rebuild(chunks)
        index = Bm25Index.build_from_store(store)
        index.save(Bm25Index.path_for(self.settings, chunker_name))
        summary_path, samples_path = report.write(self.settings.report_dir, chunker_name)
        problems = report.problems(expect_message_ids=chunker_name == "docling")
        self.log(
            f"[{chunker_name}] stored {stored} chunks ({store.count()} in the collection), "
            f"BM25 over {len(index)}; report {summary_path.name}, samples {samples_path.name}"
        )
        return IngestResult(
            chunker_name, len(chunks), stored, time.perf_counter() - started, report.summary(), problems
        )

    def run(
        self,
        *,
        chunkers: Sequence[str] = CHUNKER_CHOICES,
        tiers: Sequence[int] | None = None,
        files: Sequence[str] | None = None,
        page_range: PageRange | None = None,
        convert_only: bool = False,
        verify: bool = True,
        reconvert: bool = False,
    ) -> list[IngestResult]:
        manuals = self.select(tiers, files)
        if page_range and len(manuals) != 1:
            raise CorpusError("--page-range needs exactly one manual (use --files).")
        if verify:
            self.verify(manuals)
        if convert_only or "docling" in chunkers:
            self.convert(manuals, page_range, reconvert)
        if convert_only:
            return []
        partial = bool(tiers or files or page_range)
        extras = self.extras_for(tiers, files)
        return [
            self.ingest(name, manuals, partial=partial, page_range=page_range, reconvert=False, extras=extras)
            for name in chunkers
        ]
