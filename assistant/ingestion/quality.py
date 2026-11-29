"""The ingestion quality report: counts, message-ID coverage, embedded token sizes and samples
to read before trusting the chunks (feeds REPORT.md's `## Ingestion and chunking`).
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from assistant.ingestion.chunk import Chunk

if TYPE_CHECKING:
    from assistant.ingestion.tokens import TokenCounting


class ChunkQualityReport:
    """What the report's `## Ingestion and chunking` needs: counts, ID coverage, sizes, samples."""

    def __init__(
        self,
        chunker_name: str,
        tokens: TokenCounting | None,
        max_embed_tokens: int = 512,
        samples_per_type: int = 20,
        seed: int = 12,
    ) -> None:
        self.chunker_name = chunker_name
        self.tokens = tokens
        self.max_embed_tokens = max_embed_tokens
        self.samples_per_type = samples_per_type
        self._random = random.Random(seed)  # nosec B311 - picks chunks for a human to read; not security
        self.by_type: Counter[str] = Counter()
        self.by_document: Counter[str] = Counter()
        self.messages_with_id = 0
        self.over_limit = 0
        self.max_tokens_seen = 0
        self.empty = 0
        self._ids: set[str] = set()
        self.duplicate_ids: list[str] = []
        self._seen_per_type: Counter[str] = Counter()
        self._samples: dict[str, list[Chunk]] = defaultdict(list)

    def add_all(self, chunks: Iterable[Chunk]) -> ChunkQualityReport:
        for chunk in chunks:
            self.add(chunk)
        return self

    def add(self, chunk: Chunk) -> None:
        meta = chunk.metadata
        self.by_type[meta.chunk_type] += 1
        self.by_document[meta.document] += 1
        if meta.chunk_type == "message" and meta.message_id:
            self.messages_with_id += 1
        if not chunk.text.strip():
            self.empty += 1
        if chunk.chunk_id in self._ids:
            self.duplicate_ids.append(chunk.chunk_id)
        self._ids.add(chunk.chunk_id)
        if self.tokens is not None:
            count = self.tokens.count(chunk.embed_text) + 2  # [CLS] and [SEP]
            self.max_tokens_seen = max(self.max_tokens_seen, count)
            if count > self.max_embed_tokens:
                self.over_limit += 1
        self._sample(chunk)

    def _sample(self, chunk: Chunk) -> None:
        kind = chunk.metadata.chunk_type
        self._seen_per_type[kind] += 1
        bucket = self._samples[kind]
        if len(bucket) < self.samples_per_type:
            bucket.append(chunk)
        else:  # reservoir sampling keeps a uniform sample without holding every chunk
            slot = self._random.randrange(self._seen_per_type[kind])
            if slot < self.samples_per_type:
                bucket[slot] = chunk

    @property
    def total(self) -> int:
        return sum(self.by_type.values())

    def summary(self) -> dict[str, Any]:
        messages = self.by_type.get("message", 0)
        return {
            "chunker": self.chunker_name,
            "chunks": self.total,
            "by_type": dict(self.by_type.most_common()),
            "documents": len(self.by_document),
            "message_chunks": messages,
            "message_chunks_with_id": self.messages_with_id,
            "embed_tokens_max": self.max_tokens_seen,
            "embed_over_512_tokens": self.over_limit,
            "empty_chunks": self.empty,
            "duplicate_ids": len(self.duplicate_ids),
        }

    def problems(self, expect_message_ids: bool) -> list[str]:
        problems = []
        if self.duplicate_ids:
            problems.append(f"{len(self.duplicate_ids)} duplicate chunk ids, e.g. {self.duplicate_ids[:3]}")
        if self.empty:
            problems.append(f"{self.empty} empty chunks")
        messages = self.by_type.get("message", 0)
        if expect_message_ids and messages and self.messages_with_id < messages:
            problems.append(f"{messages - self.messages_with_id} of {messages} message chunks have no message ID")
        return problems

    def samples_markdown(self) -> str:
        lines = [f"# Chunk samples: {self.chunker_name}", "", "Read these before trusting the chunks.", ""]
        for kind in sorted(self._samples):
            lines += [f"## {kind} ({self.by_type[kind]} chunks)", ""]
            for chunk in self._samples[kind]:
                meta = chunk.metadata
                lines += [
                    (
                        f"### {chunk.chunk_id}  {meta.document} p.{meta.page_start}-{meta.page_end} "
                        f"(printed {meta.printed_page_start})"
                    ),
                    f"*section:* {meta.section}  ",
                    f"*identifiers:* {', '.join(meta.identifiers) or '-'}",
                    "",
                    "```text",
                    chunk.text[:1500],
                    "```",
                    "",
                ]
        return "\n".join(lines)

    def write(self, directory: Path, name: str) -> tuple[Path, Path]:
        import json

        directory.mkdir(parents=True, exist_ok=True)
        summary_path = directory / f"ingest_{name}.json"
        samples_path = directory / f"samples_{name}.md"
        summary_path.write_text(json.dumps(self.summary(), indent=2) + "\n")
        samples_path.write_text(self.samples_markdown())
        return summary_path, samples_path
