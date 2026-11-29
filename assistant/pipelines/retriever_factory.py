"""Builds every stage's retriever once over one store, each stage stacking on the previous:

baseline           dense (bge-small in Chroma)
hybrid             dense + BM25, fused with RRF
rerank             hybrid, re-scored by a cross-encoder
query_translation  multi-query over hybrid, fused with RRF, then re-scored
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cached_property
from typing import TYPE_CHECKING

from assistant.core import Stage, StageNotImplementedError
from assistant.generation.translation import MultiQueryTranslator
from assistant.retrievers.bm25 import Bm25Index, Bm25Retriever
from assistant.retrievers.dense_retriever import DenseRetriever
from assistant.retrievers.hybrid_retriever import HybridRetriever
from assistant.retrievers.rerank_retriever import RerankingRetriever
from assistant.retrievers.translating_retriever import TranslatingRetriever

if TYPE_CHECKING:
    from assistant.config import Settings
    from assistant.llm.gateway import ModelGateway
    from assistant.retrievers.base import Retriever
    from assistant.retrievers.fusion import ReciprocalRankFusion
    from assistant.retrievers.rerank_retriever import CrossEncoderReranker
    from assistant.store.chunk_store import ChunkStore


class RetrieverFactory:
    """Builds (once) every stage's retriever over one store, each stage stacking on the last."""

    def __init__(self, settings: Settings, gateway: ModelGateway) -> None:
        self.settings = settings
        self.gateway = gateway

    @cached_property
    def store(self) -> ChunkStore:
        from assistant.store.chunk_store import ChunkStore

        return ChunkStore(self.settings)

    @cached_property
    def dense(self) -> Retriever:

        return DenseRetriever(self.store, self.settings.exclude_chunk_types)

    @cached_property
    def bm25(self) -> Retriever:

        path = Bm25Index.path_for(self.settings, self.settings.chunker)

        def load() -> Bm25Index:  # on first search: the saved index, else rebuilt from the store
            return Bm25Index.load(path) if path.is_file() else Bm25Index.build_from_store(self.store)

        return Bm25Retriever(self.store, load, self.settings.exclude_chunk_types)

    @cached_property
    def fusion(self) -> ReciprocalRankFusion:
        from assistant.retrievers.fusion import ReciprocalRankFusion

        return ReciprocalRankFusion(self.settings.rrf_k)

    @cached_property
    def hybrid(self) -> Retriever:

        return HybridRetriever(self.dense, self.bm25, self.fusion, self.settings.hybrid_depth)

    @cached_property
    def reranker(self) -> CrossEncoderReranker:
        from assistant.retrievers.rerank_retriever import CrossEncoderReranker

        return CrossEncoderReranker(self.settings.reranker_model)

    @cached_property
    def rerank(self) -> Retriever:

        return RerankingRetriever(self.hybrid, self.reranker, self.settings.rerank_depth)

    @cached_property
    def query_translation(self) -> Retriever:

        translator = MultiQueryTranslator(
            self.gateway, self.settings.translation_queries, zos_release=self.settings.zos_release
        )
        translating = TranslatingRetriever(self.hybrid, translator, self.fusion, self.settings.hybrid_depth)
        return RerankingRetriever(translating, self.reranker, self.settings.rerank_depth)

    def for_stage(self, stage: Stage) -> Retriever:
        """The retriever a stage uses; `agentic` searches with `agent_retrieval_stage`'s retriever."""
        if stage == "agentic":
            stage = self.settings.agent_retrieval_stage
        builders: dict[str, Callable[[], Retriever]] = {
            "baseline": lambda: self.dense,
            "hybrid": lambda: self.hybrid,
            "rerank": lambda: self.rerank,
            "query_translation": lambda: self.query_translation,
        }
        if stage not in builders:
            raise StageNotImplementedError(f"agent_retrieval_stage must be a retrieval stage, not {stage!r}")
        return builders[stage]()
