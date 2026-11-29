"""The tools' typed results (structured output over MCP) and a helper that turns store rows into chunks."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, Protocol

from pydantic import BaseModel, Field

from assistant.core import Role
from assistant.retrievers.base import RetrievedChunk

Row = tuple[str, str, dict[str, Any]]


def rows_to_chunks(rows: Iterable[Row], source: str) -> list[RetrievedChunk]:
    ordered = sorted(rows, key=lambda row: (str(row[2].get("document", "")), int(row[2].get("chunk_index", 0))))
    return [
        RetrievedChunk(chunk_id, text, meta, 1.0, rank, source)
        for rank, (chunk_id, text, meta) in enumerate(ordered, 1)
    ]


class ChunkSource(Protocol):
    """What the lookup tools read from the store: exact metadata matches (tests pass an in-memory fake)."""

    def get_where(self, where: dict[str, Any], limit: int = 50) -> list[Row]: ...

    def iter_all(self, batch_size: int = 5000, where: dict[str, Any] | None = None) -> Iterator[Row]: ...


class DocHit(BaseModel):
    document: str
    manual_title: str
    tier: int
    page_start: int
    page_end: int
    printed_page: str
    section: str
    chunk_type: str
    score: float
    text: str

    @classmethod
    def from_chunk(cls, chunk: RetrievedChunk) -> DocHit:
        return cls(
            document=chunk.document,
            manual_title=str(chunk.metadata.get("manual_title", "")),
            tier=chunk.tier,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            printed_page=chunk.printed_page_start,
            section=chunk.section,
            chunk_type=chunk.chunk_type,
            score=round(chunk.score, 4),
            text=chunk.text,
        )


class SearchDocsResult(BaseModel):
    query: str
    role: Role
    hits: list[DocHit]


class MessageLookupResult(BaseModel):
    message_id: str
    role: Role
    found: bool
    document: str | None = None
    page: int | None = None
    section: str | None = None
    text: str | None = Field(default=None, description="The full message entry: ID line, explanation, responses.")


class CommandLookupResult(BaseModel):
    command: str
    role: Role
    found: bool
    document: str | None = None
    pages: list[int] = []
    section: str | None = None
    text: str | None = None
