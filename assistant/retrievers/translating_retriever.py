"""The query_translation stage's retrieval: multi-query rewrites, each retrieved, fused with RRF."""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import Role
from assistant.retrievers.base import Retriever

if TYPE_CHECKING:
    from assistant.retrievers.base import QueryTranslator, RetrievedChunk
    from assistant.retrievers.fusion import ReciprocalRankFusion


class TranslatingRetriever(Retriever):
    """Multi-query: retrieve for the question and each rewrite, then fuse the rankings with RRF."""

    name = "query_translation"

    def __init__(
        self, base: Retriever, translator: QueryTranslator, fusion: ReciprocalRankFusion, depth: int = 40
    ) -> None:
        self.base = base
        self.translator = translator
        self.fusion = fusion
        self.depth = depth

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:
        queries = [query, *[q for q in self.translator.translate(query) if q.strip() and q.strip() != query]]
        depth = max(self.depth, k)
        rankings = [self.base.retrieve(q, role, depth, document=document) for q in queries]
        return self.fusion.fuse(rankings, k)
