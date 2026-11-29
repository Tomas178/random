"""Docling conversion with the team's frozen options, cached as JSON with a manifest beside it.

Convert once per team (the brief): every member chunks the same `build/docling/*.docling.json`, so the
eval numbers are comparable. Each JSON gets a `*.manifest.json` with the source checksum, the options
fingerprint and the timing. Share both files through the team channel, never through git.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from functools import cached_property
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from assistant.corpus.manifest import Corpus, Manual

log = logging.getLogger(__name__)

PageRange = tuple[int, int]  # 1-based PDF pages, inclusive


class ConversionError(Exception):
    """A page range is outside the manual, or a cached conversion does not match the PDF or the options."""


@dataclass(frozen=True)
class ConversionOptions:
    """The options every member converts with. Changing one means re-converting the corpus."""

    do_ocr: bool = False  # born-digital PDFs: OCR only costs time
    do_table_structure: bool = True  # rebuild operand and parameter tables
    table_mode: str = "accurate"  # TableFormer: "accurate" or "fast"
    heading_levels_from_bookmarks: bool = True  # Docling's default is off, and then every heading is level 1
    device: str = "auto"  # auto, cpu, mps or cuda

    @property
    def docling_version(self) -> str:
        return version("docling")

    def fingerprint(self) -> str:
        """Changes with any option or the Docling version, so a cache made otherwise is refused."""
        payload = json.dumps({**asdict(self), "docling": self.docling_version}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:12]

    def pipeline_options(self) -> Any:
        """These options as Docling's `PdfPipelineOptions`."""
        from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
        from docling.datamodel.pipeline_options import (
            HeadingHierarchyOptions,
            PdfPipelineOptions,
            TableFormerMode,
            TableStructureOptions,
        )

        options = PdfPipelineOptions()
        options.do_ocr = self.do_ocr
        options.do_table_structure = self.do_table_structure
        options.table_structure_options = TableStructureOptions(mode=TableFormerMode(self.table_mode))
        options.generate_page_images = False
        options.generate_picture_images = False
        options.heading_hierarchy_options = HeadingHierarchyOptions(
            enabled=self.heading_levels_from_bookmarks, use_bookmarks=True
        )
        options.accelerator_options = AcceleratorOptions(device=AcceleratorDevice(self.device))
        return options


class SavableDocument(Protocol):
    """A converted document: Docling's `DoclingDocument`, or a test's fake."""

    def save_as_json(self, filename: Path) -> None: ...


class DocumentBackend(Protocol):
    """Turns one PDF, or a page range of it, into a document."""

    def convert(self, source: Path, page_range: PageRange | None = None) -> SavableDocument: ...


class DoclingBackend:
    """The real backend: Docling's `DocumentConverter`, built on first use (that is when it loads its models)."""

    def __init__(self, options: ConversionOptions) -> None:
        self.options = options

    def convert(self, source: Path, page_range: PageRange | None = None) -> SavableDocument:
        kwargs: dict[str, Any] = {"page_range": page_range} if page_range else {}
        document: SavableDocument = self._converter.convert(str(source), **kwargs).document
        return document

    @cached_property
    def _converter(self) -> Any:
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter, PdfFormatOption

        return DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=self.options.pipeline_options())}
        )


@dataclass(frozen=True)
class ConversionRecord:
    """One conversion: where its JSON is, how many pages, and how long it took (0 when read from the cache)."""

    file: str
    json_path: Path
    pages: int
    seconds: float
    cached: bool

    @property
    def seconds_per_page(self) -> float:
        return self.seconds / max(self.pages, 1)


class DoclingConverter:
    """Converts a manual once and keeps its JSON. It refuses a cache made from another PDF or other options."""

    def __init__(
        self,
        corpus: Corpus,
        cache_dir: Path,
        options: ConversionOptions | None = None,
        backend: DocumentBackend | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.corpus = corpus
        self.cache_dir = cache_dir
        self.options = options or ConversionOptions()
        self.backend = backend or DoclingBackend(self.options)
        self.clock = clock

    def json_path(self, manual: Manual, page_range: PageRange | None = None) -> Path:
        return self.cache_dir / f"{self._key(manual, page_range)}.docling.json"

    def manifest_path(self, manual: Manual, page_range: PageRange | None = None) -> Path:
        return self.cache_dir / f"{self._key(manual, page_range)}.manifest.json"

    def ensure(
        self, manual: Manual, page_range: PageRange | None = None, *, reconvert: bool = False
    ) -> ConversionRecord:
        """The cached conversion when it is valid; otherwise a fresh one."""
        pages = self._page_count(manual, page_range)
        json_path = self.json_path(manual, page_range)
        if json_path.is_file() and not reconvert:
            self.check_manifest(manual, page_range)
            return ConversionRecord(manual.file, json_path, pages, 0.0, cached=True)
        return self.convert(manual, page_range)

    def convert(self, manual: Manual, page_range: PageRange | None = None) -> ConversionRecord:
        """Convert now, whatever is cached, and write the JSON and its manifest."""
        pages = self._page_count(manual, page_range)
        started = self.clock()
        document = self.backend.convert(self.corpus.path(manual), page_range)
        seconds = self.clock() - started
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        json_path = self.json_path(manual, page_range)
        document.save_as_json(json_path)
        manifest = {
            "file": manual.file,
            "source_sha256": manual.sha256,
            "page_range": list(page_range) if page_range else None,
            "pages": pages,
            "options": asdict(self.options),
            "options_fingerprint": self.options.fingerprint(),
            "docling_version": self.options.docling_version,
            "seconds": round(seconds, 1),
            "seconds_per_page": round(seconds / max(pages, 1), 3),
        }
        self.manifest_path(manual, page_range).write_text(json.dumps(manifest, indent=2) + "\n")
        log.info("Converted %s (%d pages) in %.0f s (%.2f s/page)", manual.file, pages, seconds, seconds / pages)
        return ConversionRecord(manual.file, json_path, pages, seconds, cached=False)

    def check_manifest(self, manual: Manual, page_range: PageRange | None = None) -> None:
        path = self.manifest_path(manual, page_range)
        if not path.is_file():
            log.warning("%s has no manifest beside it; trusting it as the team's shared conversion", path.name)
            return
        manifest = json.loads(path.read_text())
        if manifest.get("source_sha256") != manual.sha256:
            raise ConversionError(f"{path.name} was converted from a different PDF; re-convert {manual.file}.")
        if manifest.get("options_fingerprint") != self.options.fingerprint():
            raise ConversionError(
                f"{path.name} used different Docling options or version "
                f"({manifest.get('options_fingerprint')} != {self.options.fingerprint()}). "
                "Use the team's conversion, or re-convert with --reconvert."
            )

    @staticmethod
    def _key(manual: Manual, page_range: PageRange | None) -> str:
        if page_range is None:
            return manual.stem
        return f"{manual.stem}.p{page_range[0]:04d}-{page_range[1]:04d}"

    @staticmethod
    def _page_count(manual: Manual, page_range: PageRange | None) -> int:
        if page_range is None:
            return manual.pages
        first, last = page_range
        if not 1 <= first <= last <= manual.pages:
            raise ConversionError(f"pages {first}-{last} are outside {manual.file} (1-{manual.pages})")
        return last - first + 1
