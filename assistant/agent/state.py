"""The agent's graph state (plain JSON-like values, which the checkpointer serialises) and its helpers."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, TypedDict

from assistant.retrievers.base import RetrievedChunk


class AgentState(TypedDict, total=False):
    question: str
    role: str
    thread_id: str
    history: list[dict[str, str]]
    standalone_question: str
    query: str
    queries_tried: list[str]
    iteration: int
    route: str
    identifiers: list[str]
    candidates: list[dict[str, Any]]
    retrieved: list[dict[str, Any]]  # everything retrieved this turn, in order (the eval reads it)
    relevant: list[dict[str, Any]]
    answer: str
    citations: list[dict[str, Any]]
    refused: bool
    deeper_role: str | None
    tool_calls: list[str]
    gap_approved: bool


def chunks_to_dicts(chunks: Sequence[RetrievedChunk]) -> list[dict[str, Any]]:
    return [chunk.to_dict() for chunk in chunks]


def dicts_to_chunks(items: Sequence[dict[str, Any]] | None) -> list[RetrievedChunk]:
    return [RetrievedChunk.from_dict(item) for item in items or []]


def merge_chunk_dicts(seen: Sequence[dict[str, Any]] | None, new: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = list(seen or [])
    ids = {item["chunk_id"] for item in merged}
    merged += [item for item in new if item["chunk_id"] not in ids]
    return merged
