"""Reciprocal rank fusion: merges rankings by rank, so BM25 and cosine scores never need rescaling."""

from __future__ import annotations

from collections.abc import Sequence

from assistant.retrievers.base import RetrievedChunk


class ReciprocalRankFusion:
    """RRF: score(chunk) = sum over rankings of 1 / (k + rank). Rank-based, so BM25 and cosine never need rescaling."""

    def __init__(self, k: int = 60) -> None:
        self.k = k

    def fuse(self, rankings: Sequence[Sequence[RetrievedChunk]], top_n: int) -> list[RetrievedChunk]:
        scores: dict[str, float] = {}
        chunks: dict[str, RetrievedChunk] = {}
        for ranking in rankings:
            for rank, chunk in enumerate(ranking, start=1):
                scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (self.k + rank)
                chunks.setdefault(chunk.chunk_id, chunk)
        ordered = sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)[:top_n]
        return [
            RetrievedChunk(c.chunk_id, c.text, c.metadata, scores[c.chunk_id], rank, "fused")
            for rank, c in enumerate((chunks[chunk_id] for chunk_id in ordered), start=1)
        ]
