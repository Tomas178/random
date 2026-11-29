"""One manual's structure, read with pypdf in seconds (no Docling): bookmarks and page labels.

The bookmarks give every page's section path, the boilerplate pages and the message chapters;
the page labels map 1-based PDF pages to the printed numbers that cross-references use.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from pypdf import PdfReader

if TYPE_CHECKING:
    from assistant.corpus.manifest import Manual


class PageLabels:
    """Printed page labels and 1-based PDF pages, both ways.

    Front matter is numbered in roman numerals, and a cover page can reuse an arabic
    label ("1"), so a printed label maps to its *last* occurrence: the body page.
    """

    def __init__(self, labels: list[str]) -> None:
        self._labels = [label.strip() for label in labels]
        self._pages: dict[str, list[int]] = {}
        for pdf_page, label in enumerate(self._labels, start=1):
            self._pages.setdefault(label, []).append(pdf_page)

    def __len__(self) -> int:
        return len(self._labels)

    def printed(self, pdf_page: int) -> str:
        if not 1 <= pdf_page <= len(self._labels):
            raise ValueError(f"PDF page {pdf_page} is outside 1..{len(self._labels)}")
        return self._labels[pdf_page - 1]

    def pdf_page(self, printed: str | int) -> int | None:
        pages = self._pages.get(str(printed).strip())
        return pages[-1] if pages else None


@dataclass(frozen=True)
class OutlineEntry:
    title: str
    level: int
    page: int  # 1-based PDF page the bookmark points to


@dataclass(frozen=True)
class MessageChapter:
    """A catalogue chapter whose entries all start with one message prefix (e.g. IKJ, ISR)."""

    title: str
    prefix: str
    start_page: int
    end_page: int

    @property
    def pages(self) -> range:
        return range(self.start_page, self.end_page + 1)

    @property
    def id_pattern(self) -> re.Pattern[str]:
        # IKJ55116E, ISRE113, IRX0001I, ICQAS001I: prefix, up to 3 letters, digits, optional type letter.
        return re.compile(rf"^({re.escape(self.prefix)}[A-Z]{{0,3}}\d{{2,5}}[A-Z]?)(?=\s|$)")


def _normalise_title(title: str) -> str:
    return " ".join(title.split())


# Top-level bookmarks whose pages never answer a question: the same in all 33 manuals.
_BOILERPLATE_TITLES = {
    "contents",
    "figures",
    "tables",
    "about this document",
    "preface",
    "about this information",
    "how to send your comments to ibm",
    "z/os information",
    "what's in the library?",
    "notices",
    "trademarks",
    "accessibility",
}


_APPENDIX_PREFIX = re.compile(r"^appendix [a-z]\.\s*", re.IGNORECASE)


_PREFIX_PATTERNS = (
    re.compile(r"\(([A-Z]{2,4})(?:…|\.\.\.)?\)"),  # "TSO/E terminal messages (IKJ…)", "(ADF)"
    re.compile(r"starting with ([A-Z]{2,4})\b"),  # "ISPF messages starting with ISR"
)


class PdfOutline:
    """A manual's bookmark tree, flattened in document order."""

    def __init__(self, entries: list[OutlineEntry], page_count: int) -> None:
        self.entries = entries
        self.page_count = page_count
        stack: list[str] = []
        events: list[tuple[int, tuple[str, ...]]] = []
        for entry in entries:
            del stack[entry.level :]
            stack.append(entry.title)
            events.append((entry.page, tuple(stack)))
        events.sort(key=lambda event: event[0])  # stable: same-page entries keep document order
        self._event_pages = [page for page, _ in events]
        self._event_paths = [path for _, path in events]

    @classmethod
    def from_reader(cls, reader: PdfReader) -> PdfOutline:
        entries: list[OutlineEntry] = []

        def walk(items: list, level: int) -> None:
            for item in items:
                if isinstance(item, list):
                    walk(item, level + 1)
                    continue
                page = reader.get_destination_page_number(item)
                if page is None:
                    continue
                entries.append(OutlineEntry(_normalise_title(item.title or ""), level, page + 1))

        walk(reader.outline, 0)
        return cls(entries, len(reader.pages))

    def section_titles(self, page: int) -> tuple[str, ...]:
        """Bookmark titles from the chapter down to the deepest section covering `page`."""
        index = bisect_right(self._event_pages, page) - 1
        return self._event_paths[index] if index >= 0 else ()

    def section_path(self, page: int) -> str:
        return " > ".join(self.section_titles(page))

    def top_level_ranges(self) -> list[tuple[OutlineEntry, int, int]]:
        """(entry, first page, last page) for every top-level bookmark."""
        tops = [e for e in self.entries if e.level == 0]
        ranges = []
        for i, entry in enumerate(tops):
            end = tops[i + 1].page - 1 if i + 1 < len(tops) else self.page_count
            ranges.append((entry, entry.page, max(end, entry.page)))
        return ranges

    def boilerplate_kind(self, page: int) -> str | None:
        """'index', 'changes' or 'boilerplate' for pages that never answer a question, else None."""
        titles = self.section_titles(page)
        if not titles:
            return "boilerplate"  # cover and edition pages before the first bookmark
        top = _APPENDIX_PREFIX.sub("", titles[0]).lower()
        if top == "index":
            return "index"
        if top.startswith("summary of changes"):
            return "changes"
        if top in _BOILERPLATE_TITLES:
            return "boilerplate"
        return None

    def message_chapters(self) -> list[MessageChapter]:
        chapters = []
        for entry, start, end in self.top_level_ranges():
            for pattern in _PREFIX_PATTERNS:
                match = pattern.search(entry.title)
                if match:
                    chapters.append(MessageChapter(entry.title, match.group(1), start, end))
                    break
        return chapters


class ManualStructure:
    """One manual's bookmarks, page labels and (lazily) page text, read with pypdf."""

    def __init__(self, manual: Manual, path: Path) -> None:
        self.manual = manual
        self.path = path
        self._reader = PdfReader(path)
        self.page_count = len(self._reader.pages)
        self.labels = PageLabels(list(self._reader.page_labels))
        self.outline = PdfOutline.from_reader(self._reader)

    @cached_property
    def message_chapters(self) -> list[MessageChapter]:
        return self.outline.message_chapters() if self.manual.kind == "message_catalogue" else []

    @cached_property
    def message_pages(self) -> frozenset[int]:
        return frozenset(page for chapter in self.message_chapters for page in chapter.pages)

    def message_chapter_for(self, page: int) -> MessageChapter | None:
        for chapter in self.message_chapters:
            if chapter.start_page <= page <= chapter.end_page:
                return chapter
        return None

    def page_text(self, pdf_page: int) -> str:
        return self._reader.pages[pdf_page - 1].extract_text() or ""
