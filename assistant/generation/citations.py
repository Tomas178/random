"""Citations built by code from the chunks' own metadata, so a citation can only ever point at a
page that was retrieved, in a tier the role may read.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from assistant.core import Citation
from assistant.retrievers.base import RetrievedChunk, TierScope


class CitationBuilder:
    """Turns cited passage numbers into citations, keeping only pages the role may read."""

    def build(
        self, cited: Iterable[int], chunks: Sequence[RetrievedChunk], scope: TierScope
    ) -> tuple[list[Citation], list[RetrievedChunk]]:
        citations: list[Citation] = []
        used: list[RetrievedChunk] = []
        seen: set[tuple[str, int]] = set()
        for number in cited:
            if not isinstance(number, int) or not 1 <= number <= len(chunks):
                continue  # the model cited a passage that does not exist
            chunk = chunks[number - 1]
            if not scope.allows(chunk.tier):
                continue  # defensive: retrieval already filtered by tier
            key = (chunk.document, chunk.page_start)
            if key in seen:
                continue
            seen.add(key)
            used.append(chunk)
            citations.append(Citation(document=chunk.document, page=chunk.page_start, section=chunk.section))
        return citations, used

    @staticmethod
    def valid(citations: Iterable[Citation], chunks: Sequence[RetrievedChunk], scope: TierScope) -> bool:
        """Every cited page lies inside a retrieved chunk the role may read."""
        return all(
            any(chunk.covers(c.document, c.page) and scope.allows(chunk.tier) for chunk in chunks) for c in citations
        )
