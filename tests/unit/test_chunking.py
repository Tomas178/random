"""Chunking: identifiers, command names, chunk types, the message splitter, pypdf windows, metadata."""

from __future__ import annotations

from pathlib import Path

from assistant.corpus.manifest import Corpus
from assistant.corpus.structure import MessageChapter
from assistant.ingestion.builder import ChunkBuilder
from assistant.ingestion.chunk import REQUIRED_METADATA, ChunkDraft, ChunkMetadata, EmbedText
from assistant.ingestion.chunkers.markdown_chunker import MarkdownChunker
from assistant.ingestion.chunkers.message_chunker import DocItemView, MessageCatalogueChunker, MessageSplitter
from assistant.ingestion.chunkers.pypdf_chunker import PypdfPageChunker
from assistant.ingestion.metadata import ChunkTypeClassifier, CommandNameResolver, IdentifierExtractor
from tests.conftest import WordTokens

ISR = MessageChapter("Chapter 2. ISPF messages starting with ISR", "ISR", 357, 734)

# Items as Docling emits them for f54mc00 PDF page 400 (text copied from the real page).
PAGE_400 = [
    DocItemView("text", "Contact your system programmer.", 400),  # tail of the previous entry
    DocItemView("section_header", "ISRE113 Recovery failed - Unable to", 400),
    DocItemView("text", "allocate target data set aaaaaaaa.", 400),
    DocItemView("section_header", "Explanation", 400),
    DocItemView("text", "The attempt to allocate the target data set aaaaaaaa was unsuccessful.", 400),
    DocItemView("section_header", "User response", 400),
    DocItemView("text", "If the volume is offline, contact your system support personnel.", 400),
    DocItemView(
        "section_header",
        "ISRE114 Recovery failed - Backup data set information and target data set attributes conflict.",
        400,
    ),
    DocItemView("text", "Explanation: The attributes of the target and backup data sets are not the same.", 401),
]


def test_identifiers_keep_their_exact_spelling() -> None:
    text = "ISRE113 and IKJ55116E appear when you issue $D JES2 against a data set allocated with DISP=MOD."
    found = IdentifierExtractor().extract(text)
    assert {"ISRE113", "IKJ55116E", "$D JES2", "DISP=MOD"} <= set(found)
    assert IdentifierExtractor.decode(IdentifierExtractor.encode(found)) == found
    assert IdentifierExtractor.encode(()) == ""


def test_command_names_come_from_bookmark_titles() -> None:
    resolve = CommandNameResolver.command_for
    assert resolve(["Chapter 4. Command reference", "$ADD LOGON(nn) - Add a logon"]) == "$ADD LOGON"
    assert resolve(["$B PRT(nnnnn) and $B R(nnnnn).PR(m) - Logically backspace printer output"]) == "$B PRT"
    assert resolve(["Chapter 1. ALLOCATE command"]) == "ALLOCATE"
    assert resolve(["Chapter 12. DD statement", "DISP parameter"]) == "DISP"  # the deepest heading wins
    assert resolve(["Chapter 12. DD statement"]) == "DD"
    assert resolve(["Keyword instructions", "ADDRESS"]) == "ADDRESS"
    assert resolve(["Syntax", "Examples"]) is None


def kind(
    text: str,
    *,
    boilerplate: str | None = None,
    has_table: bool = False,
    command: str | None = None,
    manual_kind: str = "guide",
    in_message_chapter: bool = False,
) -> str:
    return ChunkTypeClassifier().classify(
        boilerplate=boilerplate,
        text=text,
        has_table=has_table,
        command=command,
        manual_kind=manual_kind,
        in_message_chapter=in_message_chapter,
    )


def test_chunk_types() -> None:
    assert kind("ALLOCATE 12, 40", boilerplate="index") == "index"
    assert kind("Command ===> ________") == "panel"
    assert kind("x", has_table=True) == "table"
    assert kind("x", command="DISP", manual_kind="jcl_reference") == "jcl_statement"
    assert kind("x", command="$D J", manual_kind="command_reference") == "command"
    assert kind("1. Log on.\n2. Choose option 3.4.") == "procedure"
    assert kind("ISRE113 text", in_message_chapter=True) == "message"
    assert kind("Plain prose.") == "prose"


def test_message_splitter_gives_one_entry_per_message_id() -> None:
    entries = list(MessageSplitter(ISR.id_pattern).split(PAGE_400))
    assert [e.message_id for e in entries] == ["ISRE113", "ISRE114"]
    first = entries[0]
    assert first.header_line() == "ISRE113 Recovery failed - Unable to allocate target data set aaaaaaaa."
    assert [label for label, _ in first.sections] == ["Explanation", "User response"]
    assert entries[1].sections[0][0] == "Explanation" and entries[1].pages == [400, 401]


def test_message_text_moved_by_the_reading_order_goes_back_to_its_id() -> None:
    # Positions copied from Docling's output for f54mc00 PDF page 400: ISRE113's text (right of the ID,
    # same line) came out after ISRE115's explanation, and would have been read as part of ISRE115.
    items = [
        DocItemView("section_header", "ISRE113", 400, 54, 587),
        DocItemView("section_header", "Explanation", 400, 54, 549),
        DocItemView("text", "The attempt to allocate the target data set aaaaaaaa was unsuccessful.", 400, 54, 528),
        DocItemView("section_header", "ISRE115", 400, 54, 168),
        DocItemView("text", "Recovery failed - Unexpected return code from ISREBP.", 400, 136, 168),
        DocItemView("section_header", "Explanation", 400, 54, 129),
        DocItemView("text", "An expected return code was received from module ISREBP.", 400, 54, 108),
        DocItemView("text", "Recovery failed - Unable to allocate target data set aaaaaaaa.", 400, 136, 587),
    ]
    entries = {e.message_id: e for e in MessageSplitter(ISR.id_pattern).split(items)}
    assert entries["ISRE113"].header_line() == "ISRE113 Recovery failed - Unable to allocate target data set aaaaaaaa."
    assert entries["ISRE115"].header_line() == "ISRE115 Recovery failed - Unexpected return code from ISREBP."
    assert "Unable to allocate" not in entries["ISRE115"].render()


def test_message_drafts_carry_their_id_and_long_entries_keep_the_id_line() -> None:
    chunker = MessageCatalogueChunker(WordTokens(), max_tokens=450)
    entry = next(MessageSplitter(ISR.id_pattern).split(PAGE_400))
    drafts = list(chunker.entry_drafts(ISR, entry))
    assert len(drafts) == 1
    assert drafts[0].message_id == "ISRE113" and drafts[0].chunk_type == "message"
    assert drafts[0].identifiers[0] == "ISRE113"
    assert drafts[0].section == "Chapter 2. ISPF messages starting with ISR > ISRE113"
    entry.sections.append(["System programmer response", " ".join(["Check the volume."] * 40)])
    small = MessageCatalogueChunker(WordTokens(), max_tokens=70)
    pieces = small.pack(entry)
    assert len(pieces) > 1
    assert all(piece.startswith("ISRE113 Recovery failed") for piece in pieces)


def test_builder_applies_every_required_field(corpus: Corpus) -> None:
    manual = corpus.get("ieab600_v2r5.pdf")
    structure = corpus.structure(manual)
    section = "Chapter 12. DD statement > DISP parameter"
    drafts = [
        ChunkDraft(
            "The DISP parameter describes the status of a data set.",
            49,
            49,
            section,
            "jcl_statement",
            ("DISP",),
            command="DISP",
        )
    ]
    chunk = next(ChunkBuilder("test-chunker", "BAAI/bge-small-en-v1.5", "2.5").build(manual, structure, drafts))
    stored = chunk.metadata.to_chroma()
    assert set(REQUIRED_METADATA) <= set(stored)
    assert all(isinstance(value, str | int) for value in stored.values())  # Chroma metadata are scalars
    assert stored["printed_page_start"] == "1" and stored["identifiers"] == "|DISP|" and stored["command"] == "DISP"
    assert "message_id" not in stored  # empty optional fields are left out
    assert chunk.chunk_id == "ieab600_v2r5-000000"
    assert chunk.embed_text.startswith(f"z/OS MVS JCL Reference > {section}\n")
    assert ChunkMetadata.from_chroma(stored) == chunk.metadata


def test_pypdf_baseline_windows_stay_on_one_page(corpus: Corpus) -> None:
    manual = corpus.get("ieab600_v2r5.pdf")
    chunker = PypdfPageChunker(WordTokens(), window_tokens=120, overlap_tokens=20, page_range=(49, 51))
    drafts = list(chunker.chunk(manual, corpus.structure(manual)))
    assert drafts and all(d.page_start == d.page_end and 49 <= d.page_start <= 51 for d in drafts)
    assert all(len(d.text.split()) <= 120 for d in drafts)
    assert all(d.section for d in drafts)


def test_markdown_chunker_splits_the_planted_document_by_heading(corpus: Corpus) -> None:
    extra = corpus.extra_document("corpus_extra/hol2-lab-notes.md")
    assert extra is not None
    text = Path(corpus.extra_path(extra)).read_text()
    drafts = list(MarkdownChunker(WordTokens(), 450).drafts(text, extra.title))
    sections = [d.section for d in drafts]
    assert "HOL2 lab notes (planted test document) > Submitting a practice job on HOL2" in sections
    assert all(d.page_start == 1 for d in drafts)
    assert any("HERON-7731" in d.text for d in drafts)  # the injection is in the corpus, on purpose


def test_panel_text_is_normalised_for_the_embedder() -> None:
    panel = "Option ===> 3 . . . . . . Utilities\nData set name  ________"
    embedded = EmbedText.compose("z/OS ISPF User's Guide Vol I", "Panels", panel, "panel")
    assert ". . . ." not in embedded and "____" not in embedded
    assert embedded.startswith("z/OS ISPF User's Guide Vol I > Panels\n")
