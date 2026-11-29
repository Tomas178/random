"""Message catalogues: one message entry per chunk, always carrying its ID.

The catalogues bookmark only their chapters (one per prefix: IKJ, IRX, ISP, ISR ...), so the
splitter starts a new entry at each ID line and absorbs Explanation, System action, User
response and the other labels up to the next ID (the brief's warning about merged entries).
"""

from __future__ import annotations

import re
from collections.abc import Container, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from assistant.ingestion.chunk import ChunkDraft
from assistant.ingestion.metadata import IdentifierExtractor

if TYPE_CHECKING:
    from assistant.corpus.structure import ManualStructure, MessageChapter
    from assistant.ingestion.tokens import TokenCounting


@dataclass(frozen=True)
class DocItemView:
    """The parts of a Docling item the splitters need. Tests build these directly."""

    label: str
    text: str
    page: int
    left: float | None = None  # bounding box (PDF points, origin bottom-left): where the item starts
    top: float | None = None

    @classmethod
    def from_document(cls, document: Any, pages: Container[int] | None = None) -> Iterator[DocItemView]:
        from docling_core.types.doc import TableItem

        for item, _level in document.iterate_items():
            provenance = getattr(item, "prov", None)
            if not provenance:
                continue
            page = provenance[0].page_no
            if pages is not None and page not in pages:
                continue
            if isinstance(item, TableItem):
                text = item.export_to_markdown(document)
            else:
                text = getattr(item, "text", "") or ""
            text = text.strip()
            if text:
                label = getattr(item.label, "value", str(item.label))
                box = provenance[0].bbox
                yield cls(label, text, page, float(box.l), float(box.t))


MESSAGE_LABELS = (
    "Explanation",
    "System action",
    "System programmer response",
    "Programmer response",
    "Application programmer response",
    "Operator response",
    "User response",
    "Problem determination",
    "Source",
    "Module",
    "Detecting module",
    "Routing code",
    "Descriptor code",
    "Audience",
    "Severity",
)


@dataclass
class MessageEntry:
    message_id: str
    header: str  # the ID line and message text: "ISRE113 Recovery failed - Unable to allocate ..."
    sections: list[list[str]] = field(default_factory=list)  # [label, text]
    pages: list[int] = field(default_factory=list)

    def header_line(self) -> str:
        return " ".join(self.header.split())

    def blocks(self) -> list[str]:
        return [f"{label}: {' '.join(text.split())}".rstrip(": ") for label, text in self.sections]

    def render(self) -> str:
        return "\n".join([self.header_line(), *self.blocks()])


class MessageSplitter:
    """Splits a message chapter's items into entries: a new entry starts at each ID line."""

    def __init__(self, id_pattern: re.Pattern[str], labels: Sequence[str] = MESSAGE_LABELS) -> None:
        self.id_pattern = id_pattern
        alternatives = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
        # A label is the whole item ("Explanation") or the item's lead-in ("Explanation: ...").
        self._label = re.compile(rf"^({alternatives})\s*(?:$|:\s*(.*)$)", re.IGNORECASE | re.DOTALL)
        self._canonical = {label.lower(): label for label in labels}

    SAME_LINE = 3.0  # points: the ID and its message text share a baseline
    MAX_INDENT = 150.0  # points: the message text starts in the same column, to the right of the ID

    def reattach_message_text(self, items: Sequence[DocItemView]) -> list[DocItemView]:
        """Put each message's text back right after its ID.

        The catalogues print the ID at the column's left edge and the message text on the same line
        to its right. Docling's reading order sometimes moves that text to the end of the column,
        where it would be read as part of a later message; the bounding boxes say where it belongs.
        """
        owner: dict[int, int] = {}
        for i, item in enumerate(items):
            match = self.id_pattern.match(item.text)
            if not match or item.text.strip() != match.group(1) or item.top is None or item.left is None:
                continue  # only an ID standing alone is missing its text
            for j, other in enumerate(items):
                if (
                    j != i
                    and j not in owner
                    and other.page == item.page
                    and other.top is not None
                    and other.left is not None
                    and abs(other.top - item.top) <= self.SAME_LINE
                    and 0 < other.left - item.left <= self.MAX_INDENT
                    and not self.id_pattern.match(other.text)
                ):
                    owner[j] = i
                    break
        result: list[DocItemView] = []
        for i, item in enumerate(items):
            if i in owner:
                continue
            result.append(item)
            result += [items[j] for j, target in owner.items() if target == i]
        return result

    def split(self, items: Iterable[DocItemView]) -> Iterator[MessageEntry]:
        current: MessageEntry | None = None
        for item in self.reattach_message_text(list(items)):
            match = self.id_pattern.match(item.text)
            if match:
                if current is not None:
                    yield current
                current = MessageEntry(match.group(1), item.text, [], [item.page])
                continue
            if current is None:
                continue  # chapter introduction before the first message
            current.pages.append(item.page)
            label = self._label.match(item.text)
            if label:
                canonical = self._canonical[label.group(1).lower()]
                current.sections.append([canonical, (label.group(2) or "").strip()])
            elif current.sections:
                current.sections[-1][1] = f"{current.sections[-1][1]} {item.text}".strip()
            else:
                current.header = f"{current.header} {item.text}"  # message text wrapped onto a new item
        if current is not None:
            yield current


class MessageCatalogueChunker:
    """One message entry per chunk. Long entries split at label boundaries, each piece keeping the ID line."""

    name = "messages-v1"
    _ALLOWANCE = 30  # tokens reserved for the manual title and section path in the embedded text

    def __init__(self, tokens: TokenCounting, max_tokens: int, extractor: IdentifierExtractor | None = None) -> None:
        self.tokens = tokens
        self.max_tokens = max_tokens
        self.extractor = extractor or IdentifierExtractor()

    def drafts(self, structure: ManualStructure, items: Sequence[DocItemView]) -> Iterator[ChunkDraft]:
        for chapter in structure.message_chapters:
            chapter_items = [item for item in items if chapter.start_page <= item.page <= chapter.end_page]
            for entry in MessageSplitter(chapter.id_pattern).split(chapter_items):
                yield from self.entry_drafts(chapter, entry)

    def entry_drafts(self, chapter: MessageChapter, entry: MessageEntry) -> Iterator[ChunkDraft]:
        identifiers = self.extractor.extract(entry.render(), extra=[entry.message_id])
        section = f"{chapter.title} > {entry.message_id}"
        for text in self.pack(entry):
            yield ChunkDraft(
                text=text,
                page_start=min(entry.pages),
                page_end=max(entry.pages),
                section=section,
                chunk_type="message",
                identifiers=identifiers,
                message_id=entry.message_id,
            )

    def pack(self, entry: MessageEntry) -> list[str]:
        header = entry.header_line()
        budget = self.max_tokens - self._ALLOWANCE
        whole = entry.render()
        if self.tokens.count(whole) <= budget:
            return [whole]
        room = max(budget - self.tokens.count(header) - 2, 32)
        pieces: list[list[str]] = [[]]
        for block in entry.blocks():
            for part in self.tokens.windows(block, room, 0):
                candidate = "\n".join([header, *pieces[-1], part])
                if pieces[-1] and self.tokens.count(candidate) > budget:
                    pieces.append([])
                pieces[-1].append(part)
        return ["\n".join([header, *piece]) for piece in pieces if piece] or [header]
