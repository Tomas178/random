"""Reading what the corpus needs from a PDF: the page count, the printed page labels and a page's text."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pypdf import PdfReader


class PdfInspector(Protocol):
    """What the corpus reads from a PDF. `PypdfInspector` reads the real files; tests pass a fake."""

    def page_count(self, path: Path) -> int: ...

    def page_labels(self, path: Path) -> list[str]: ...

    def page_text(self, path: Path, pdf_page: int) -> str: ...


class PypdfInspector:
    """Reads PDFs with pypdf, keeping each file's reader so a 1,000-page manual is parsed once."""

    def __init__(self) -> None:
        self._readers: dict[Path, PdfReader] = {}

    def page_count(self, path: Path) -> int:
        return len(self._reader(path).pages)

    def page_labels(self, path: Path) -> list[str]:
        return list(self._reader(path).page_labels)

    def page_text(self, path: Path, pdf_page: int) -> str:
        reader = self._reader(path)
        if not 1 <= pdf_page <= len(reader.pages):
            raise ValueError(f"{path.name} has no PDF page {pdf_page} (it has 1-{len(reader.pages)})")
        return reader.pages[pdf_page - 1].extract_text() or ""

    def _reader(self, path: Path) -> PdfReader:
        key = path.resolve()
        if key not in self._readers:
            self._readers[key] = PdfReader(key)
        return self._readers[key]
