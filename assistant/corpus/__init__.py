"""The pinned corpus: the manuals' manifest (manifest.py) and each manual's structure (structure.py)."""

from assistant.corpus.manifest import (
    MANIFEST_PATH,
    MANUAL_KINDS,
    Corpus,
    CorpusError,
    CorpusIssue,
    ExtraDocument,
    Manual,
)
from assistant.corpus.structure import ManualStructure, MessageChapter, OutlineEntry, PageLabels, PdfOutline

__all__ = [
    "Corpus",
    "CorpusError",
    "CorpusIssue",
    "ExtraDocument",
    "MANIFEST_PATH",
    "MANUAL_KINDS",
    "Manual",
    "ManualStructure",
    "MessageChapter",
    "OutlineEntry",
    "PageLabels",
    "PdfOutline",
]
