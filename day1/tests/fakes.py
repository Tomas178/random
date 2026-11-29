"""Fakes for the day-1 tests: a PDF inspector, a corpus of fake PDFs, and a Docling backend with no models."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from assistant.corpus.manifest import Corpus, Manual, sha256_of
from assistant.ingestion.conversion import PageRange


class FakeInspector:
    """Stands in for pypdf: page counts, labels and page text from dictionaries keyed by file name."""

    def __init__(
        self,
        pages: Mapping[str, int],
        labels: Mapping[str, list[str]] | None = None,
        texts: Mapping[tuple[str, int], str] | None = None,
    ) -> None:
        self.pages = dict(pages)
        self.labels = dict(labels or {})
        self.texts = dict(texts or {})

    def page_count(self, path: Path) -> int:
        return self.pages[path.name]

    def page_labels(self, path: Path) -> list[str]:
        return self.labels.get(path.name, [str(page) for page in range(1, self.pages[path.name] + 1)])

    def page_text(self, path: Path, pdf_page: int) -> str:
        return self.texts.get((path.name, pdf_page), "")


def make_corpus(tmp_path: Path, specs: Mapping[str, tuple[int, int]], inspector: FakeInspector | None = None) -> Corpus:
    """A corpus of fake PDFs, `{file: (tier, pages)}`, whose pinned checksums match the bytes on disk."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(exist_ok=True)
    manuals = []
    for file, (tier, pages) in specs.items():
        path = data_dir / file
        path.write_bytes(f"%PDF-1.7 fake {file}".encode())
        manuals.append(Manual(file=file, title=f"Fake manual {file}", tier=tier, pages=pages, sha256=sha256_of(path)))
    return Corpus(manuals, data_dir, inspector or FakeInspector({file: pages for file, (_, pages) in specs.items()}))


class FakeDocument:
    def __init__(self, source: Path, page_range: PageRange | None) -> None:
        self.source = source
        self.page_range = page_range

    def save_as_json(self, filename: Path) -> None:
        Path(filename).write_text(json.dumps({"source": self.source.name, "page_range": self.page_range}))


class FakeBackend:
    """Records what it is asked to convert, and loads no models."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, PageRange | None]] = []

    def convert(self, source: Path, page_range: PageRange | None = None) -> FakeDocument:
        self.calls.append((source.name, page_range))
        return FakeDocument(source, page_range)


class TickingClock:
    """A clock that moves on `step` seconds every time it is read."""

    def __init__(self, step: float) -> None:
        self.step = step
        self.now = 0.0

    def __call__(self) -> float:
        self.now += self.step
        return self.now
