"""Retrieval basics: role scoping, retrieved chunks and the retriever interface.

`TierScope` is the single place where a role becomes a set of tiers. No caller passes tiers
directly, so a query rewrite or a tool argument can never widen what a role may read.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from assistant.core import ROLE_TIERS, Role, as_role


@dataclass(frozen=True)
class TierScope:
    """The tiers a role may read, and the Chroma filter that enforces them."""

    role: Role
    tiers: frozenset[int]

    @classmethod
    def for_role(cls, role: str) -> TierScope:
        checked = as_role(role)
        return cls(checked, frozenset(ROLE_TIERS[checked]))

    def allows(self, tier: int | None) -> bool:
        return tier in self.tiers

    def where(self, *, exclude_chunk_types: Sequence[str] = (), document: str | None = None) -> dict[str, Any]:
        clauses: list[dict[str, Any]] = [{"tier": {"$in": sorted(self.tiers)}}]
        if exclude_chunk_types:
            clauses.append({"chunk_type": {"$nin": list(exclude_chunk_types)}})
        if document:
            clauses.append({"document": document})
        return clauses[0] if len(clauses) == 1 else {"$and": clauses}


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    text: str
    metadata: Mapping[str, Any]
    score: float
    rank: int
    source: str  # "dense", "bm25", later "fused" or "reranked"

    @property
    def document(self) -> str:
        return str(self.metadata.get("document", ""))

    @property
    def tier(self) -> int:
        return int(self.metadata.get("tier", 0))

    @property
    def page_start(self) -> int:
        return int(self.metadata.get("page_start", 0))

    @property
    def page_end(self) -> int:
        return int(self.metadata.get("page_end", self.page_start))

    @property
    def section(self) -> str:
        return str(self.metadata.get("section", ""))

    @property
    def chunk_type(self) -> str:
        return str(self.metadata.get("chunk_type", ""))

    @property
    def printed_page_start(self) -> str:
        return str(self.metadata.get("printed_page_start", ""))

    def covers(self, document: str, page: int) -> bool:
        return self.document == document and self.page_start <= page <= self.page_end

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "metadata": dict(self.metadata),
            "score": self.score,
            "rank": self.rank,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RetrievedChunk:
        return cls(
            data["chunk_id"],
            data["text"],
            dict(data["metadata"]),
            float(data["score"]),
            int(data["rank"]),
            str(data["source"]),
        )


class Retriever(ABC):
    """Returns the top-k chunks for a question, inside the role's tiers."""

    name: str

    @abstractmethod
    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]: ...


class QueryTranslator(Protocol):
    """Rewrites a question into extra search queries (implemented with an LLM in assistant/translation.py)."""

    def translate(self, question: str) -> list[str]: ...
