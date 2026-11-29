"""Turns any chunker's drafts into chunks with the one metadata policy (every required field)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from assistant.ingestion.chunk import Chunk, ChunkMetadata, EmbedText

if TYPE_CHECKING:
    from assistant.corpus.manifest import ExtraDocument, Manual
    from assistant.corpus.structure import ManualStructure
    from assistant.ingestion.chunk import ChunkDraft


class ChunkBuilder:
    """Applies the one metadata policy to every chunker's drafts."""

    def __init__(
        self, chunker_name: str, embedding_model: str, zos_release: str, ingested_at: str | None = None
    ) -> None:
        self.chunker_name = chunker_name
        self.embedding_model = embedding_model
        self.zos_release = zos_release
        self.ingested_at = ingested_at or datetime.now(UTC).isoformat(timespec="seconds")

    def build(self, manual: Manual, structure: ManualStructure, drafts: Iterable[ChunkDraft]) -> Iterator[Chunk]:
        """Chunks of one of the 33 manuals: pages are 1-based PDF pages, labels from the PDF."""
        for index, draft in enumerate(drafts):
            text = draft.text.strip()
            if not text:
                continue
            section = draft.section or manual.title
            yield self._chunk(
                chunk_id=f"{manual.stem}-{index:06d}",
                document=manual.file,
                tier=manual.tier,
                title=manual.title,
                source_sha256=manual.sha256,
                printed=structure.labels.printed(draft.page_start),
                section=section,
                text=text,
                index=index,
                draft=draft,
            )

    def build_extra(self, extra: ExtraDocument, content: bytes, drafts: Iterable[ChunkDraft]) -> Iterator[Chunk]:
        """Chunks of a corpus_extra/ document: no PDF pages, so every chunk is page 1 (printed "1")."""
        source_sha256 = hashlib.sha256(content).hexdigest()
        for index, draft in enumerate(drafts):
            text = draft.text.strip()
            if not text:
                continue
            yield self._chunk(
                chunk_id=f"extra-{extra.stem}-{index:06d}",
                document=extra.document,
                tier=extra.tier,
                title=extra.title,
                source_sha256=source_sha256,
                printed="1",
                section=draft.section or extra.title,
                text=text,
                index=index,
                draft=draft,
            )

    def _chunk(
        self,
        *,
        chunk_id: str,
        document: str,
        tier: int,
        title: str,
        source_sha256: str,
        printed: str,
        section: str,
        text: str,
        index: int,
        draft: ChunkDraft,
    ) -> Chunk:
        metadata = ChunkMetadata(
            document=document,
            tier=tier,
            page_start=draft.page_start,
            page_end=draft.page_end,
            printed_page_start=printed,
            section=section,
            chunk_type=draft.chunk_type,
            identifiers=draft.identifiers,
            zos_release=self.zos_release,
            chunker=self.chunker_name,
            embedding_model=self.embedding_model,
            ingested_at=self.ingested_at,
            content_sha256=hashlib.sha256(text.encode()).hexdigest(),
            manual_title=title,
            source_sha256=source_sha256,
            chunk_index=index,
            message_id=draft.message_id,
            command=draft.command,
        )
        return Chunk(
            chunk_id=chunk_id,
            text=text,
            embed_text=EmbedText.compose(title, section, text, draft.chunk_type),
            metadata=metadata,
        )
