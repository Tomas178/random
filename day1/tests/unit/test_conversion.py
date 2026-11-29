"""Docling conversion: the team's frozen options, and the cache with its manifest (a fake backend, no models)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from assistant.corpus.manifest import Corpus
from assistant.ingestion.conversion import ConversionError, ConversionOptions, DoclingConverter
from tests.fakes import FakeBackend, TickingClock


def converter(corpus: Corpus, tmp_path: Path, backend: FakeBackend, options: ConversionOptions | None = None):
    return DoclingConverter(corpus, tmp_path / "docling", options, backend=backend, clock=TickingClock(5.0))


def test_the_team_options_reach_docling() -> None:
    options = ConversionOptions()
    assert (options.do_ocr, options.do_table_structure, options.table_mode) == (False, True, "accurate")
    docling = options.pipeline_options()
    assert docling.do_ocr is False and docling.do_table_structure is True
    assert docling.heading_hierarchy_options.enabled and docling.heading_hierarchy_options.use_bookmarks
    assert docling.table_structure_options.mode.value == "accurate"
    assert docling.generate_page_images is False


def test_the_fingerprint_changes_with_any_option() -> None:
    assert ConversionOptions().fingerprint() == ConversionOptions().fingerprint()
    assert ConversionOptions(table_mode="fast").fingerprint() != ConversionOptions().fingerprint()


def test_a_manual_is_converted_once_then_read_from_the_cache(fake_corpus: Corpus, tmp_path: Path) -> None:
    backend = FakeBackend()
    conv = converter(fake_corpus, tmp_path, backend)
    manual = fake_corpus.get("guide1.pdf")
    first = conv.ensure(manual)
    assert not first.cached and (first.pages, first.seconds, first.seconds_per_page) == (40, 5.0, 0.125)
    manifest = json.loads(conv.manifest_path(manual).read_text())
    assert manifest["source_sha256"] == manual.sha256
    assert manifest["options_fingerprint"] == conv.options.fingerprint()
    assert conv.ensure(manual).cached and backend.calls == [("guide1.pdf", None)]
    conv.ensure(manual, reconvert=True)
    assert len(backend.calls) == 2


def test_a_page_range_is_cached_on_its_own(fake_corpus: Corpus, tmp_path: Path) -> None:
    conv = converter(fake_corpus, tmp_path, FakeBackend())
    record = conv.ensure(fake_corpus.get("guide1.pdf"), (11, 20))
    assert record.pages == 10 and record.json_path.name == "guide1.p0011-0020.docling.json"
    with pytest.raises(ConversionError, match="outside"):
        conv.ensure(fake_corpus.get("guide1.pdf"), (35, 41))


def test_a_cache_from_other_options_or_another_pdf_is_refused(fake_corpus: Corpus, tmp_path: Path) -> None:
    manual = fake_corpus.get("guide2.pdf")
    converter(fake_corpus, tmp_path, FakeBackend()).ensure(manual)
    with pytest.raises(ConversionError, match="different Docling options"):
        converter(fake_corpus, tmp_path, FakeBackend(), ConversionOptions(table_mode="fast")).ensure(manual)
    conv = converter(fake_corpus, tmp_path, FakeBackend())
    manifest = json.loads(conv.manifest_path(manual).read_text()) | {"source_sha256": "0" * 64}
    conv.manifest_path(manual).write_text(json.dumps(manifest))
    with pytest.raises(ConversionError, match="different PDF"):
        conv.ensure(manual)


def test_a_shared_json_without_its_manifest_is_trusted_with_a_warning(
    fake_corpus: Corpus, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    conv = converter(fake_corpus, tmp_path, FakeBackend())
    manual = fake_corpus.get("ref3.pdf")
    conv.ensure(manual)
    conv.manifest_path(manual).unlink()
    with caplog.at_level(logging.WARNING):
        assert conv.ensure(manual).cached
    assert "no manifest" in caplog.text
