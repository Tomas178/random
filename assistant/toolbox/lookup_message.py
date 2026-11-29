"""`lookup_message`: exact TSO/E or ISPF message lookup by ID, never fuzzy (MCP and agent)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from assistant.core import InvalidRequestError, Role
from assistant.retrievers.base import RetrievedChunk, TierScope
from assistant.toolbox.results import MessageLookupResult, rows_to_chunks

if TYPE_CHECKING:
    from assistant.toolbox.results import ChunkSource


class LookupMessageTool:
    """Exact lookup of a TSO/E or ISPF message entry by its ID: no fuzzy matching, ever."""

    name = "lookup_message"
    ID_PATTERN = re.compile(r"^[A-Z$][A-Z]{2,4}[A-Z0-9]{1,8}$")
    TYPE_LETTERS = "IAEWDS"  # TSO/E message type codes, for IDs typed without their last letter

    def __init__(self, store: ChunkSource) -> None:
        self.store = store

    @classmethod
    def normalise(cls, message_id: str) -> str:
        normalised = "".join(message_id.split()).upper()
        if not cls.ID_PATTERN.match(normalised):
            raise InvalidRequestError(
                f"{message_id!r} does not look like a message ID (for example ISRE113 or IKJ56500I)."
            )
        return normalised

    def chunks(self, message_id: str, role: Role = "zos_user") -> list[RetrievedChunk]:
        wanted = self.normalise(message_id)
        tiers = {"tier": {"$in": sorted(TierScope.for_role(role).tiers)}}
        rows = self.store.get_where({"$and": [{"message_id": wanted}, tiers]}, limit=20)
        if not rows and wanted[-1].isdigit():
            candidates = [wanted + letter for letter in self.TYPE_LETTERS]
            rows = self.store.get_where({"$and": [{"message_id": {"$in": candidates}}, tiers]}, limit=20)
            if rows:  # one entry, never a mix of IKJ56500I and IKJ56500E
                chosen = rows[0][2].get("message_id")
                rows = [row for row in rows if row[2].get("message_id") == chosen]
        return rows_to_chunks(rows, self.name)

    def run(self, message_id: str, role: Role = "zos_user") -> MessageLookupResult:
        chunks = self.chunks(message_id, role)
        if not chunks:
            return MessageLookupResult(message_id=self.normalise(message_id), role=role, found=False)
        first = chunks[0]
        return MessageLookupResult(
            message_id=str(first.metadata.get("message_id", message_id)),
            role=role,
            found=True,
            document=first.document,
            page=first.page_start,
            section=first.section,
            text="\n".join(chunk.text for chunk in chunks),
        )
