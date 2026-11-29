"""`search_docs`: semantic search over the chunks a role may read (MCP and agent)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import InvalidRequestError, Role
from assistant.retrievers.base import RetrievedChunk, TierScope
from assistant.toolbox.results import DocHit, SearchDocsResult

if TYPE_CHECKING:
    from assistant.corpus.manifest import Corpus
    from assistant.retrievers.base import Retriever


class SearchDocsTool:
    """Semantic search over the chunks a role may read, optionally inside one manual."""

    name = "search_docs"
    MAX_K = 20

    def __init__(self, retriever: Retriever, corpus: Corpus) -> None:
        self.retriever = retriever
        self.corpus = corpus

    def chunks(
        self, query: str, role: Role = "zos_user", k: int = 5, manual: str | None = None
    ) -> list[RetrievedChunk]:
        if not query.strip():
            raise InvalidRequestError("The query is empty.")
        if not 1 <= k <= self.MAX_K:
            raise InvalidRequestError(f"k must be between 1 and {self.MAX_K}.")
        if manual is not None and manual not in self.corpus:
            raise InvalidRequestError(f"{manual!r} is not a corpus manual (use a file name such as ieab600_v2r5.pdf).")
        TierScope.for_role(role)  # validates the role before any retrieval
        return self.retriever.retrieve(query.strip(), role, k, document=manual)

    def run(self, query: str, role: Role = "zos_user", k: int = 5, manual: str | None = None) -> SearchDocsResult:
        chunks = self.chunks(query, role, k, manual)
        return SearchDocsResult(query=query.strip(), role=role, hits=[DocHit.from_chunk(c) for c in chunks])
