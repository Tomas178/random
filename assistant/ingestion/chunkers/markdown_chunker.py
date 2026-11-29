"""corpus_extra/ documents (Markdown): one chunk per heading section, windowed if long.

These documents are short and have no PDF pages, so every chunk is page 1. They are chunked
the same way for both collections, so the planted injection is retrievable whichever chunker
is being measured.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from assistant.ingestion.chunk import ChunkDraft
from assistant.ingestion.metadata import IdentifierExtractor
from assistant.ingestion.tokens import TokenCounting


class MarkdownChunker:
    name = "markdown-v1"
    HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

    def __init__(self, tokens: TokenCounting, max_tokens: int, extractor: IdentifierExtractor | None = None) -> None:
        self.tokens = tokens
        self.max_tokens = max_tokens
        self.extractor = extractor or IdentifierExtractor()

    def sections(self, text: str) -> Iterator[tuple[str, str]]:
        """(heading path, body) for every section that has text."""
        path: list[str] = []
        body: list[str] = []

        def flush() -> Iterator[tuple[str, str]]:
            content = "\n".join(body).strip()
            if content:
                yield " > ".join(path), content

        for line in text.splitlines():
            heading = self.HEADING.match(line)
            if heading:
                yield from flush()
                body = []
                level = len(heading.group(1))
                del path[level - 1 :]
                path.append(heading.group(2))
            else:
                body.append(line)
        yield from flush()

    def drafts(self, text: str, title: str) -> Iterator[ChunkDraft]:
        for section, body in self.sections(text):
            for window in self.tokens.windows(body, self.max_tokens, 0):
                yield ChunkDraft(
                    text=window,
                    page_start=1,
                    page_end=1,
                    section=section or title,
                    chunk_type="prose",
                    identifiers=self.extractor.extract(window),
                )
