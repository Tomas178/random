"""The chunker interface: one manual in, chunk drafts out (`ChunkBuilder` adds the metadata)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from assistant.corpus.manifest import Manual
    from assistant.corpus.structure import ManualStructure
    from assistant.ingestion.chunk import ChunkDraft


class Chunker(ABC):
    """Turns one manual into chunk drafts. `ChunkBuilder` turns drafts into chunks."""

    name: str

    @abstractmethod
    def chunk(self, manual: Manual, structure: ManualStructure) -> Iterator[ChunkDraft]: ...
