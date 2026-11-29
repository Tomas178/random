"""The pinned manifest, the corpus check and page labels: fakes for the logic, the real PDFs when present."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from assistant.corpus.manifest import Corpus, CorpusError
from assistant.corpus.structure import PageLabels
from tests.fakes import FakeInspector, make_corpus


def test_the_manifest_pins_the_briefs_33_manuals() -> None:
    corpus = Corpus.load(Path("no-pdfs-needed"))
    assert len(corpus) == 33 and corpus.zos_release == "2.5"
    assert Counter(manual.tier for manual in corpus) == {1: 9, 2: 8, 3: 16}
    assert sum(manual.pages for manual in corpus) == 15876
    assert all(manual.file.endswith("_v2r5.pdf") and len(manual.sha256) == 64 for manual in corpus)


def test_a_bad_manifest_entry_is_refused(tmp_path: Path) -> None:
    manifest = tmp_path / "corpus.yaml"
    manifest.write_text('manuals:\n  - {file: x.pdf, tier: 4, pages: 1, title: "X", sha256: ' + "0" * 64 + "}\n")
    with pytest.raises(CorpusError):
        Corpus.load(tmp_path, manifest)


def test_the_pinned_copies_pass(fake_corpus: Corpus) -> None:
    assert fake_corpus.verify() == []


def test_missing_edited_and_short_pdfs_are_reported(tmp_path: Path) -> None:
    inspector = FakeInspector({"a.pdf": 10, "b.pdf": 10, "c.pdf": 9})
    corpus = make_corpus(tmp_path, {"a.pdf": (1, 10), "b.pdf": (1, 10), "c.pdf": (2, 10)}, inspector)
    (corpus.data_dir / "a.pdf").unlink()
    (corpus.data_dir / "b.pdf").write_bytes(b"edited")
    problems = {issue.file: issue.problem for issue in corpus.verify()}
    assert problems["a.pdf"].startswith("missing") and "SHA-256" in problems["b.pdf"]
    assert problems["c.pdf"] == "9 pages, expected 10"
    assert [issue.file for issue in corpus.verify(check_pages=False)] == ["a.pdf", "b.pdf"]


def test_manuals_are_selected_by_tier_and_by_name(fake_corpus: Corpus) -> None:
    assert [manual.file for manual in fake_corpus.select(tiers=[2, 3])] == ["guide2.pdf", "ref3.pdf"]
    assert [manual.file for manual in fake_corpus.select(files=["ref3.pdf"])] == ["ref3.pdf"]
    assert fake_corpus.tier_counts() == {1: 1, 2: 1, 3: 1}
    with pytest.raises(CorpusError):
        fake_corpus.select(files=["unknown.pdf"])


def test_page_labels_map_both_ways_and_prefer_the_body_page() -> None:
    labels = PageLabels(["1", "i", "ii", "1", "2"])  # a cover that reuses "1", roman front matter, the body
    assert labels.printed(4) == "1" and labels.pdf_page("1") == 4 and labels.pdf_page(2) == 5
    assert labels.pdf_page("99") is None
    with pytest.raises(ValueError):
        labels.printed(6)


def test_the_real_pdfs_are_the_pinned_copies(real_corpus: Corpus) -> None:
    assert real_corpus.verify(check_pages=False) == []


def test_the_briefs_page_example_holds_in_the_real_jcl_reference(real_corpus: Corpus) -> None:
    labels = real_corpus.page_labels("ieab600_v2r5.pdf")
    assert labels.printed(49) == "1" and labels.pdf_page("1") == 49  # printed page 1 is PDF page 49
