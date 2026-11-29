"""The candidate chunker: Docling's HybridChunker along the document structure, sized with
bge-small's tokenizer, with message chapters handed to the message chunker.
"""

from __future__ import annotations

from collections.abc import Container, Iterator, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, Any

from assistant.ingestion.chunk import ChunkDraft
from assistant.ingestion.chunkers.base import Chunker
from assistant.ingestion.chunkers.message_chunker import DocItemView
from assistant.ingestion.metadata import ChunkTypeClassifier, CommandNameResolver, IdentifierExtractor

if TYPE_CHECKING:
    from assistant.corpus.manifest import Manual
    from assistant.corpus.structure import ManualStructure
    from assistant.ingestion.chunkers.message_chunker import MessageCatalogueChunker
    from assistant.ingestion.conversion import DoclingConverter, PageRange


class DoclingHybridChunker:
    """Docling's HybridChunker, sized with bge-small's tokenizer, plus our metadata."""

    name = "docling-hybrid-v1"
    _COMMAND_KINDS = ("command_reference", "jcl_reference")

    def __init__(
        self,
        tokenizer_model: str,
        max_tokens: int,
        classifier: ChunkTypeClassifier | None = None,
        extractor: IdentifierExtractor | None = None,
        revision: str | None = None,
    ) -> None:
        self.tokenizer_model = tokenizer_model
        self.max_tokens = max_tokens
        self.classifier = classifier or ChunkTypeClassifier()
        self.extractor = extractor or IdentifierExtractor()
        self.revision = revision

    @cached_property
    def hybrid_chunker(self) -> Any:
        from docling.chunking import HybridChunker
        from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer

        tokenizer = HuggingFaceTokenizer.from_pretrained(
            model_name=self.tokenizer_model, max_tokens=self.max_tokens, revision=self.revision
        )
        return HybridChunker(tokenizer=tokenizer, merge_peers=True, repeat_table_header=True)

    def drafts(
        self, manual: Manual, structure: ManualStructure, document: Any, skip_pages: Container[int] = frozenset()
    ) -> Iterator[ChunkDraft]:
        from docling_core.types.doc import DocItemLabel

        for chunk in self.hybrid_chunker.chunk(dl_doc=document):
            pages = sorted({prov.page_no for item in chunk.meta.doc_items for prov in item.prov})
            if not pages or pages[0] in skip_pages:
                continue
            text = chunk.text.strip()
            if not text:
                continue
            titles = structure.outline.section_titles(pages[0])
            headings = [" ".join(h.split()) for h in (chunk.meta.headings or [])]
            command = (
                CommandNameResolver.command_for([*titles, *headings]) if manual.kind in self._COMMAND_KINDS else None
            )
            chunk_type = self.classifier.classify(
                boilerplate=structure.outline.boilerplate_kind(pages[0]),
                text=text,
                has_table=any(item.label == DocItemLabel.TABLE for item in chunk.meta.doc_items),
                command=command,
                manual_kind=manual.kind,
            )
            yield ChunkDraft(
                text=text,
                page_start=pages[0],
                page_end=pages[-1],
                section=self.section_for(titles, headings),
                chunk_type=chunk_type,
                identifiers=self.extractor.extract(text, extra=[command] if command else []),
                command=command or "",
            )

    @staticmethod
    def section_for(titles: Sequence[str], headings: Sequence[str]) -> str:
        """Bookmark path (authoritative), then up to two deeper Docling headings."""
        known = {title.lower() for title in titles}
        deeper = [heading for heading in headings if heading.lower() not in known][-2:]
        return " > ".join([*titles, *deeper])


class DoclingManualChunker(Chunker):
    """The candidate chunker: messages one per chunk, everything else along Docling's structure."""

    name = "docling-hybrid-v1+messages-v1"

    def __init__(
        self,
        converter: DoclingConverter,
        hybrid: DoclingHybridChunker,
        messages: MessageCatalogueChunker,
        page_range: PageRange | None = None,
        reconvert: bool = False,
    ) -> None:
        self.converter = converter
        self.hybrid = hybrid
        self.messages = messages
        self.page_range = page_range
        self.reconvert = reconvert

    def chunk(self, manual: Manual, structure: ManualStructure) -> Iterator[ChunkDraft]:
        document = self.converter.load_or_convert(manual, self.page_range, reconvert=self.reconvert)
        message_pages = structure.message_pages
        if message_pages:
            items = list(DocItemView.from_document(document, pages=message_pages))
            yield from self.messages.drafts(structure, items)
        yield from self.hybrid.drafts(manual, structure, document, skip_pages=message_pages)
