"""The cheap baseline chunker: pypdf text per page, cut into token windows that never cross a page."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from assistant.ingestion.chunk import ChunkDraft
from assistant.ingestion.chunkers.base import Chunker
from assistant.ingestion.metadata import ChunkTypeClassifier, IdentifierExtractor

if TYPE_CHECKING:
    from assistant.corpus.manifest import Manual
    from assistant.corpus.structure import ManualStructure
    from assistant.ingestion.conversion import PageRange
    from assistant.ingestion.tokens import TokenCounting


class PypdfPageChunker(Chunker):
    """The baseline: plain pypdf text per page, in token windows that never cross a page."""

    name = "pypdf-page-v1"

    def __init__(
        self,
        tokens: TokenCounting,
        window_tokens: int = 450,
        overlap_tokens: int = 50,
        page_range: PageRange | None = None,
        classifier: ChunkTypeClassifier | None = None,
        extractor: IdentifierExtractor | None = None,
    ) -> None:
        self.tokens = tokens
        self.window_tokens = window_tokens
        self.overlap_tokens = overlap_tokens
        self.page_range = page_range
        self.classifier = classifier or ChunkTypeClassifier()
        self.extractor = extractor or IdentifierExtractor()

    def chunk(self, manual: Manual, structure: ManualStructure) -> Iterator[ChunkDraft]:
        first, last = self.page_range or (1, structure.page_count)
        for page in range(first, min(last, structure.page_count) + 1):
            text = structure.page_text(page)
            section = structure.outline.section_path(page)
            boilerplate = structure.outline.boilerplate_kind(page)
            in_messages = page in structure.message_pages
            for window in self.tokens.windows(text, self.window_tokens, self.overlap_tokens):
                chunk_type = self.classifier.classify(
                    boilerplate=boilerplate,
                    text=window,
                    has_table=False,
                    command=None,
                    manual_kind=manual.kind,
                    in_message_chapter=in_messages,
                )
                yield ChunkDraft(window, page, page, section, chunk_type, self.extractor.extract(window))
