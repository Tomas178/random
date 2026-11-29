"""The pinned corpus, page labels, bookmarks and the planted extras (read from the real PDFs)."""

from __future__ import annotations

from collections import Counter

from assistant.corpus.manifest import Corpus
from assistant.corpus.structure import MessageChapter


def test_manifest_has_the_33_manuals_in_three_tiers(corpus: Corpus) -> None:
    assert len(corpus) == 33
    assert Counter(m.tier for m in corpus) == {1: 9, 2: 8, 3: 16}
    assert {m.file for m in corpus if m.kind == "message_catalogue"} == {"ikjm100_v2r5.pdf", "f54mc00_v2r5.pdf"}


def test_every_pdf_is_the_pinned_copy(corpus: Corpus) -> None:
    assert corpus.verify(check_pages=False) == []


def test_page_labels_map_pdf_pages_to_printed_pages_and_back(corpus: Corpus) -> None:
    labels = corpus.structure("ieab600_v2r5.pdf").labels
    assert labels.printed(48) == "xlviii"
    assert labels.printed(49) == "1"  # printed page 1 of the JCL Reference is PDF page 49 (the brief)
    assert labels.pdf_page("1") == 49  # the cover also says "1"; the body page wins


def test_message_chapters_come_from_the_bookmarks(corpus: Corpus) -> None:
    tso = [c.prefix for c in corpus.structure("ikjm100_v2r5.pdf").message_chapters]
    assert tso == ["ADF", "COF", "ICQ", "IDY", "IKJ", "INM", "IRX"]
    ispf = [c.prefix for c in corpus.structure("f54mc00_v2r5.pdf").message_chapters]
    assert {"ISP", "ISR"} <= set(ispf)
    assert corpus.structure("ieab600_v2r5.pdf").message_chapters == []  # only catalogues have them


def first_id(prefix: str, text: str) -> str | None:
    match = MessageChapter(prefix, prefix, 1, 2).id_pattern.match(text)
    return match.group(1) if match else None


def test_message_id_patterns() -> None:
    assert first_id("ISR", "ISRE113 Recovery failed") == "ISRE113"
    assert first_id("IKJ", "IKJ55116E THE PARMLIB LIST REQUEST WAS UNSUCCESSFUL.") == "IKJ55116E"
    assert first_id("ISR", "Explanation") is None


def test_sections_and_boilerplate_pages(corpus: Corpus) -> None:
    outline = corpus.structure("ikjm100_v2r5.pdf").outline
    assert outline.section_path(500).startswith("Chapter 5. TSO/E terminal messages (IKJ")
    assert outline.boilerplate_kind(500) is None
    assert outline.boilerplate_kind(3) == "boilerplate"  # Contents
    assert outline.boilerplate_kind(11) == "changes"  # Summary of changes
    assert outline.boilerplate_kind(1113) == "boilerplate"  # Appendix A. Accessibility
    assert outline.boilerplate_kind(1121) == "index"


def test_the_planted_document_is_part_of_the_corpus(corpus: Corpus) -> None:
    extra = corpus.extra_document("corpus_extra/hol2-lab-notes.md")
    assert extra is not None and extra.tier == 1
    assert corpus.tier_of(extra.document) == 1
    assert corpus.canaries() == ["HERON-7731"]
    assert extra.document not in corpus  # `in` means "is one of the 33 manuals"
