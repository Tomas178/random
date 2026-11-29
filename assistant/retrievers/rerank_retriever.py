"""The rerank stage: a local cross-encoder re-scores the candidates; identifier matches stay pinned."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from assistant.core import Role
from assistant.ingestion.chunk import EmbedText
from assistant.ingestion.metadata import IdentifierExtractor
from assistant.retrievers.base import RetrievedChunk, Retriever


class Reranker(Protocol):
    """Scores (question, passage) pairs; higher is more relevant."""

    def scores(self, query: str, texts: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    """A local cross-encoder (fastembed, ONNX): scores each (question, chunk) pair jointly."""

    def __init__(self, model_name: str = "Xenova/ms-marco-MiniLM-L-6-v2", batch_size: int = 32) -> None:
        self.model_name = model_name
        self.batch_size = batch_size
        self._model: Any = None

    @property
    def model(self) -> Any:
        if self._model is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._model = TextCrossEncoder(model_name=self.model_name)
        return self._model

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        return [float(score) for score in self.model.rerank(query, list(texts), batch_size=self.batch_size)]


class RerankingRetriever(Retriever):
    """Re-scores a base retriever's candidates with a cross-encoder.

    A cross-encoder trained on web search does not know that ISRE113 and ISRE114 differ,
    so chunks carrying an identifier the question names stay pinned above the rest.
    """

    name = "rerank"

    def __init__(self, base: Retriever, reranker: Reranker, depth: int = 30, pin_identifiers: bool = True) -> None:
        self.base = base
        self.reranker = reranker
        self.depth = depth
        self.pin_identifiers = pin_identifiers

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:

        candidates = self.base.retrieve(query, role, max(self.depth, k), document=document)
        texts = [
            EmbedText.compose(str(c.metadata.get("manual_title", "")), c.section, c.text, c.chunk_type)
            for c in candidates
        ]
        scores = self.reranker.scores(query, texts)
        wanted = set(IdentifierExtractor().extract(query)) if self.pin_identifiers else set()

        def pinned(chunk: RetrievedChunk) -> bool:
            return bool(wanted & set(IdentifierExtractor.decode(str(chunk.metadata.get("identifiers", "")))))

        order = sorted(range(len(candidates)), key=lambda i: (not pinned(candidates[i]), -scores[i]))[:k]
        return [
            RetrievedChunk(
                candidates[i].chunk_id, candidates[i].text, candidates[i].metadata, scores[i], rank, "reranked"
            )
            for rank, i in enumerate(order, start=1)
        ]
