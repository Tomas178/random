"""The hybrid stage: dense and BM25 candidates fused with RRF."""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import Role
from assistant.retrievers.base import Retriever

if TYPE_CHECKING:
    from assistant.retrievers.base import RetrievedChunk
    from assistant.retrievers.fusion import ReciprocalRankFusion


class HybridRetriever(Retriever):
    """Dense and BM25 candidates, fused with RRF: vectors for meaning, BM25 for exact identifiers."""

    name = "hybrid"

    def __init__(self, dense: Retriever, sparse: Retriever, fusion: ReciprocalRankFusion, depth: int = 40) -> None:
        self.dense = dense
        self.sparse = sparse
        self.fusion = fusion
        self.depth = depth

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:
        depth = max(self.depth, k)
        rankings = [
            self.dense.retrieve(query, role, depth, document=document),
            self.sparse.retrieve(query, role, depth, document=document),
        ]
        return self.fusion.fuse(rankings, k)
