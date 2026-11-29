"""Printed page numbers and 1-based PDF pages, both ways.

Goldens and citations use PDF pages (the viewer's "n of N"); a manual's own index and its "see page N"
references use the printed numbers. Front matter is numbered in roman numerals, and a cover page can
reuse an arabic label ("1"), so a printed label maps to its *last* occurrence: the body page.
"""

from __future__ import annotations

from collections.abc import Sequence


class PageLabels:
    """One manual's printed page labels, indexed by 1-based PDF page."""

    def __init__(self, labels: Sequence[str]) -> None:
        self._labels = [label.strip() for label in labels]
        self._pages: dict[str, list[int]] = {}
        for pdf_page, label in enumerate(self._labels, start=1):
            self._pages.setdefault(label, []).append(pdf_page)

    def __len__(self) -> int:
        return len(self._labels)

    def printed(self, pdf_page: int) -> str:
        """The label printed on a PDF page."""
        if not 1 <= pdf_page <= len(self._labels):
            raise ValueError(f"PDF page {pdf_page} is outside 1-{len(self._labels)}")
        return self._labels[pdf_page - 1]

    def pdf_page(self, printed: str | int) -> int | None:
        """The PDF page that carries a printed label (the last one, if the label repeats), or None."""
        pages = self._pages.get(str(printed).strip())
        return pages[-1] if pages else None
