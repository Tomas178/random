"""Chunk data: the chunk itself, its required metadata, the drafts chunkers produce, and the
text that gets embedded (manual title > section, then the text).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from typing import Any

from assistant.ingestion.metadata import IdentifierExtractor

CHUNK_TYPES = (
    "message",
    "command",
    "jcl_statement",
    "procedure",
    "panel",
    "table",
    "prose",
    "boilerplate",
    "index",
    "changes",
)


REQUIRED_METADATA = (
    "document",
    "tier",
    "page_start",
    "page_end",
    "printed_page_start",
    "section",
    "chunk_type",
    "identifiers",
    "zos_release",
    "chunker",
    "embedding_model",
    "ingested_at",
    "content_sha256",
)


@dataclass(frozen=True)
class ChunkMetadata:
    document: str
    tier: int
    page_start: int  # 1-based PDF page
    page_end: int
    printed_page_start: str  # the page label, for following "see ... on page N"
    section: str  # heading path, "Chapter 2. ... > ISRE113"
    chunk_type: str
    identifiers: tuple[str, ...]
    zos_release: str
    chunker: str
    embedding_model: str
    ingested_at: str
    content_sha256: str
    manual_title: str
    source_sha256: str  # the PDF's checksum: which edition this chunk came from
    chunk_index: int
    message_id: str = ""  # message chunks only: the entry's own ID (exact lookup key)
    command: str = ""  # command-reference chunks: the command or statement they describe

    def to_chroma(self) -> dict[str, str | int]:
        """Chroma metadata must be scalars: lists become `|A|B|`, empty optionals are left out."""
        data: dict[str, Any] = asdict(self)
        data["identifiers"] = IdentifierExtractor.encode(self.identifiers)
        for optional in ("message_id", "command"):
            if not data[optional]:
                del data[optional]
        return data

    @classmethod
    def from_chroma(cls, data: Mapping[str, Any]) -> ChunkMetadata:
        names = {f.name for f in fields(cls)}
        values = {key: value for key, value in data.items() if key in names}
        values["identifiers"] = IdentifierExtractor.decode(str(data.get("identifiers", "")))
        values.setdefault("message_id", "")
        values.setdefault("command", "")
        return cls(**values)


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    text: str  # what readers and the generator see
    embed_text: str  # what is embedded and BM25-indexed: manual title > section, then the text
    metadata: ChunkMetadata


@dataclass
class ChunkDraft:
    text: str
    page_start: int
    page_end: int
    section: str
    chunk_type: str
    identifiers: tuple[str, ...] = ()
    message_id: str = ""
    command: str = ""


class EmbedText:
    """Builds the text that is embedded, so dense and BM25 retrieval see the manual and section."""

    _LEADERS = re.compile(r"(?:\s*\.){3,}")  # ". . . ." leaders in panels and contents pages
    _UNDERSCORES = re.compile(r"_{3,}")
    _SPACES = re.compile(r"[ \t]{2,}")

    @classmethod
    def compose(cls, title: str, section: str, text: str, chunk_type: str) -> str:
        body = cls.normalise_panel(text) if chunk_type == "panel" else text
        head = f"{title} > {section}" if section and section != title else title
        return f"{head}\n{body}"

    @classmethod
    def normalise_panel(cls, text: str) -> str:
        """3270 panel art (`Command ===>`, dot leaders, input underscores) is noise for an embedder."""
        text = cls._LEADERS.sub(" ", text)
        text = cls._UNDERSCORES.sub(" ", text)
        return cls._SPACES.sub(" ", text)
