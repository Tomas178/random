"""`lookup_command`: a command, statement or keyword's own section, ranked against the question (agent)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import Role
from assistant.retrievers.base import RetrievedChunk, TierScope
from assistant.retrievers.bm25 import ZosTokenizer
from assistant.toolbox.command_index import CommandIndex
from assistant.toolbox.results import CommandLookupResult, rows_to_chunks

if TYPE_CHECKING:
    from assistant.toolbox.results import ChunkSource


class LookupCommandTool:
    """Exact lookup of a command, statement or keyword's section, ranked against the question."""

    name = "lookup_command"
    MAX_CHUNKS = 6

    def __init__(self, store: ChunkSource, index: CommandIndex | None = None) -> None:
        self.store = store
        self._index = index
        self.tokenizer = ZosTokenizer()

    @property
    def index(self) -> CommandIndex:
        if self._index is None:
            self._index = CommandIndex.from_store(self.store)
        return self._index

    def chunks(self, command: str, role: Role = "zos_user", question: str | None = None) -> list[RetrievedChunk]:
        name = self.index.resolve(command)
        if name is None:
            return []
        tiers = sorted(TierScope.for_role(role).tiers)
        rows = self.store.get_where({"$and": [{"command": name}, {"tier": {"$in": tiers}}]}, limit=200)
        chunks = rows_to_chunks(rows, self.name)
        if question and len(chunks) > self.MAX_CHUNKS:  # keep the parts of a long section the question is about
            wanted = set(self.tokenizer.tokenize(question))
            chunks.sort(key=lambda chunk: -len(wanted & set(self.tokenizer.tokenize(chunk.text))))
        return chunks[: self.MAX_CHUNKS]

    def run(self, command: str, role: Role = "zos_user", question: str | None = None) -> CommandLookupResult:
        chunks = self.chunks(command, role, question)
        if not chunks:
            return CommandLookupResult(command=command, role=role, found=False)
        return CommandLookupResult(
            command=str(chunks[0].metadata.get("command", command)),
            role=role,
            found=True,
            document=chunks[0].document,
            pages=sorted({chunk.page_start for chunk in chunks}),
            section=chunks[0].section,
            text="\n\n".join(chunk.text for chunk in chunks),
        )
