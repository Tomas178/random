"""Docling conversion with frozen, team-wide options and a cache of DoclingDocument JSON.

Convert once per team (the brief): every member loads the same `build/docling/*.docling.json`,
so everyone chunks identical input and the eval numbers are comparable. Each JSON has a
`*.manifest.json` beside it recording the source checksum and the options fingerprint;
share both files, never through git.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass
from functools import cached_property
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from docling_core.types.doc import DoclingDocument

    from assistant.corpus.manifest import Corpus, Manual

log = logging.getLogger(__name__)

PageRange = tuple[int, int]


class ConversionError(Exception):
    """A cached conversion does not match the source PDF or the team's options."""


@dataclass(frozen=True)
class ConversionOptions:
    """The options every member converts with. Changing one means re-converting the corpus."""

    do_ocr: bool = False  # born-digital PDFs: OCR only costs time
    do_table_structure: bool = True  # rebuild operand/parameter tables
    table_mode: str = "accurate"  # "accurate" or "fast" (TableFormer)
    heading_levels_from_bookmarks: bool = True  # otherwise every heading is level 1
    device: str = "auto"  # auto, cpu, mps

    @property
    def docling_version(self) -> str:
        return version("docling")

    def fingerprint(self) -> str:
        payload = json.dumps({**asdict(self), "docling": self.docling_version}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:12]

    def pipeline_options(self) -> Any:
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


class DoclingConverter:
    """Converts a manual (or a page range of it) once and caches the DoclingDocument JSON."""

    def __init__(self, corpus: Corpus, cache_dir: Path, options: ConversionOptions | None = None) -> None:
        self.corpus = corpus
        self.cache_dir = cache_dir
        self.options = options or ConversionOptions()

    def json_path(self, manual: Manual, page_range: PageRange | None = None) -> Path:
        return self.cache_dir / f"{self._key(manual, page_range)}.docling.json"

    def manifest_path(self, manual: Manual, page_range: PageRange | None = None) -> Path:
        return self.cache_dir / f"{self._key(manual, page_range)}.manifest.json"

    def is_cached(self, manual: Manual, page_range: PageRange | None = None) -> bool:
        return self.json_path(manual, page_range).is_file()

    def load_or_convert(
        self, manual: Manual, page_range: PageRange | None = None, *, reconvert: bool = False
    ) -> DoclingDocument:
        if self.is_cached(manual, page_range) and not reconvert:
            self._check_manifest(manual, page_range)
            from docling_core.types.doc import DoclingDocument

            return DoclingDocument.load_from_json(self.json_path(manual, page_range))
        return self.convert(manual, page_range)

    def convert(self, manual: Manual, page_range: PageRange | None = None) -> DoclingDocument:
        source = self.corpus.path(manual)
        kwargs: dict[str, Any] = {"page_range": page_range} if page_range else {}
        started = time.perf_counter()
        result = self._converter.convert(str(source), **kwargs)
        seconds = time.perf_counter() - started
        document = result.document
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        document.save_as_json(self.json_path(manual, page_range))
        pages = (page_range[1] - page_range[0] + 1) if page_range else manual.pages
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
        log.info("Converted %s (%d pages) in %.0fs (%.2fs/page)", manual.file, pages, seconds, seconds / max(pages, 1))
        return document

    # Internals -------------------------------------------------------------------------
    @cached_property
    def _converter(self) -> Any:
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter, PdfFormatOption

        return DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=self.options.pipeline_options())}
        )

    @staticmethod
    def _key(manual: Manual, page_range: PageRange | None) -> str:
        if page_range is None:
            return manual.stem
        return f"{manual.stem}.p{page_range[0]:04d}-{page_range[1]:04d}"

    def _check_manifest(self, manual: Manual, page_range: PageRange | None) -> None:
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
