"""The baseline retriever: bge-small vectors in Chroma, filtered to the role's tiers."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from assistant.core import Role
from assistant.retrievers.base import Retriever, TierScope

if TYPE_CHECKING:
    from assistant.retrievers.base import RetrievedChunk
    from assistant.store.chunk_store import ChunkStore


class DenseRetriever(Retriever):
    """The baseline: bge-small vectors in Chroma, filtered to the role's tiers."""

    name = "dense"

    def __init__(self, store: ChunkStore, exclude_chunk_types: Sequence[str] = ()) -> None:
        self.store = store
        self.exclude_chunk_types = tuple(exclude_chunk_types)

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:
        scope = TierScope.for_role(role)
        return self.store.query(query, scope, k, exclude_chunk_types=self.exclude_chunk_types, document=document)
