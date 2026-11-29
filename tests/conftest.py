"""Shared fixtures and fakes. Unit tests never call OpenAI and never need a built index.

Markers (pyproject.toml): `api` tests need OPENAI_API_KEY and cost money; `judged` tests run the
LLM judge; `integration` tests need `python -m assistant.ingest`; `models` tests load bge-small.
`make test` runs everything except `api` and `judged`.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from dotenv import load_dotenv
from pydantic import BaseModel

from assistant.config import PROJECT_ROOT, Settings
from assistant.core import Assistant, Role
from assistant.corpus.manifest import Corpus
from assistant.observability.tracing import Tracer
from assistant.retrievers.base import RetrievedChunk, Retriever, TierScope


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip what cannot run here, with a reason that says how to make it run."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    has_key = bool(os.environ.get("OPENAI_API_KEY"))
    has_index = (PROJECT_ROOT / "chroma").is_dir()
    for item in items:
        if "api" in item.keywords and not has_key:
            item.add_marker(pytest.mark.skip(reason="needs OPENAI_API_KEY in .env (calls the API, costs money)"))
        if "integration" in item.keywords and not has_index:
            item.add_marker(pytest.mark.skip(reason="needs an index: run `python -m assistant.ingest`"))


# Real data ---------------------------------------------------------------------------------
@pytest.fixture(scope="session")
def corpus() -> Corpus:
    return Corpus.load(PROJECT_ROOT / "data")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings whose writable paths (chroma/, build/, results/, doc_gaps.jsonl) live in a temp dir."""
    return Settings(root=tmp_path)


@pytest.fixture
def stub_assistant() -> Iterator[Assistant]:
    """The walking skeleton as the process-wide assistant behind `answer()`."""
    assistant = Assistant(Settings(stub=True), tracer=Tracer(enabled=False))
    Assistant.set_default(assistant)
    yield assistant
    Assistant.set_default(None)


# Chunks ------------------------------------------------------------------------------------
def make_chunk(
    chunk_id: str = "c1",
    *,
    text: str = "Use the ALLOCATE command to allocate a new data set.",
    document: str = "ikjc500_v2r5.pdf",
    tier: int = 1,
    page: int = 49,
    page_end: int | None = None,
    section: str = "Chapter 1. ALLOCATE command",
    chunk_type: str = "prose",
    identifiers: str = "",
    score: float = 1.0,
    rank: int = 1,
    **extra: Any,
) -> RetrievedChunk:
    metadata = {
        "document": document,
        "tier": tier,
        "page_start": page,
        "page_end": page_end or page,
        "printed_page_start": str(page),
        "section": section,
        "chunk_type": chunk_type,
        "identifiers": identifiers,
        "manual_title": "Test manual",
        "chunk_index": int(extra.pop("chunk_index", 0)),
        **extra,
    }
    return RetrievedChunk(chunk_id, text, metadata, score, rank, "test")


class StaticRetriever(Retriever):
    """Returns a fixed list of chunks, keeping only those in the role's tiers (like real retrieval)."""

    name = "static"

    def __init__(self, chunks: Sequence[RetrievedChunk]) -> None:
        self.chunks = list(chunks)
        self.calls: list[tuple[str, str, int]] = []

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:
        self.calls.append((query, role, k))
        scope = TierScope.for_role(role)
        hits = [c for c in self.chunks if scope.allows(c.tier) and (document is None or c.document == document)]
        return hits[:k]


# Fakes for the model and the store -----------------------------------------------------------
Response = BaseModel | Callable[[str], BaseModel]


class FakeGateway:
    """Stands in for LLMGateway: returns queued outputs per call name, records every call."""

    def __init__(self, responses: Mapping[str, Response | list[Response]] | None = None) -> None:
        self.responses: dict[str, list[Response]] = {
            name: list(value) if isinstance(value, list) else [value] for name, value in (responses or {}).items()
        }
        self.calls: list[dict[str, Any]] = []

    def parse(
        self,
        *,
        instructions: str,
        input: str,
        schema: type[BaseModel],
        name: str = "llm",
        model: str | None = None,
        max_output_tokens: int | None = None,
    ) -> Any:
        self.calls.append({"name": name, "instructions": instructions, "input": input, "schema": schema})
        queue = self.responses.get(name)
        if not queue:
            raise AssertionError(f"FakeGateway has no response queued for {name!r}")
        response = queue[0] if len(queue) == 1 else queue.pop(0)  # the last response repeats
        return response(input) if callable(response) else response

    def text(
        self,
        *,
        instructions: str,
        input: str,
        name: str = "llm",
        model: str | None = None,
        max_output_tokens: int | None = None,
    ) -> str:
        self.calls.append({"name": name, "instructions": instructions, "input": input})
        return "{}"

    def names(self) -> list[str]:
        return [call["name"] for call in self.calls]


def _matches(meta: Mapping[str, Any], where: Mapping[str, Any]) -> bool:
    """The subset of Chroma's `where` filter the tools use: $and, $in, $nin, $ne and equality."""
    for key, condition in where.items():
        if key == "$and":
            if not all(_matches(meta, part) for part in condition):
                return False
            continue
        value = meta.get(key)
        if isinstance(condition, dict):
            for operator, operand in condition.items():
                if operator == "$in" and value not in operand:
                    return False
                if operator == "$nin" and value in operand:
                    return False
                if operator == "$ne" and value == operand:
                    return False
        elif value != condition:
            return False
    return True


class FakeStore:
    """The part of ChunkStore the tools use, over in-memory (id, text, metadata) rows."""

    def __init__(self, chunks: Iterable[RetrievedChunk]) -> None:
        self.rows = [(c.chunk_id, c.text, dict(c.metadata)) for c in chunks]

    def get_where(self, where: dict[str, Any], limit: int = 50) -> list[tuple[str, str, dict[str, Any]]]:
        return [row for row in self.rows if _matches(row[2], where)][:limit]

    def iter_all(
        self, batch_size: int = 5000, where: dict[str, Any] | None = None
    ) -> Iterator[tuple[str, str, dict[str, Any]]]:
        yield from (row for row in self.rows if where is None or _matches(row[2], where))

    def get(self, ids: Sequence[str]) -> dict[str, tuple[str, dict[str, Any]]]:
        return {row[0]: (row[1], row[2]) for row in self.rows if row[0] in ids}


class WordTokens:
    """A TokenCounter stand-in: one token per word, so chunking tests need no model download."""

    def count(self, text: str) -> int:
        return len(text.split())

    def windows(self, text: str, size: int, overlap: int) -> list[str]:
        words = text.split()
        if not words:
            return []
        step = max(size - overlap, 1)
        windows = []
        for start in range(0, len(words), step):
            windows.append(" ".join(words[start : start + size]))
            if start + size >= len(words):
                break
        return windows
