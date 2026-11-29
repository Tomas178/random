"""The pinned corpus: which manuals exist, their tier, and the brief's check that each PDF is the pinned copy.

`Corpus` reads assistant/corpus/corpus.yaml. Reading the PDFs goes through an injected `PdfInspector`,
so the logic is tested without the real files.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml

from assistant.corpus.pdf import PdfInspector, PypdfInspector
from assistant.corpus.structure import PageLabels

MANIFEST_PATH = Path(__file__).with_name("corpus.yaml")
TIERS = (1, 2, 3)


class CorpusError(Exception):
    """The corpus on disk, or a manual asked for by name, does not match the pinned manifest."""


@dataclass(frozen=True)
class Manual:
    file: str
    title: str
    tier: int
    pages: int
    sha256: str

    @property
    def stem(self) -> str:
        return self.file.removesuffix(".pdf")


@dataclass(frozen=True)
class CorpusIssue:
    file: str
    problem: str

    def __str__(self) -> str:
        return f"{self.file}: {self.problem}"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class Corpus:
    """The manuals of the pinned manifest, and where they live on disk."""

    def __init__(
        self,
        manuals: Iterable[Manual],
        data_dir: Path,
        inspector: PdfInspector | None = None,
        zos_release: str = "2.5",
    ) -> None:
        self._manuals = {manual.file: manual for manual in manuals}
        self.data_dir = data_dir
        self.inspector = inspector or PypdfInspector()
        self.zos_release = zos_release

    @classmethod
    def load(cls, data_dir: Path, manifest: Path = MANIFEST_PATH, inspector: PdfInspector | None = None) -> Corpus:
        raw = yaml.safe_load(manifest.read_text())
        manuals = []
        for entry in raw["manuals"]:
            try:
                manual = Manual(**entry)
            except TypeError as exc:
                raise CorpusError(f"bad manifest entry {entry}: {exc}") from None
            if manual.tier not in TIERS or manual.pages < 1 or len(manual.sha256) != 64:
                raise CorpusError(f"bad manifest entry for {manual.file}")
            manuals.append(manual)
        return cls(manuals, data_dir, inspector, str(raw.get("zos_release", "2.5")))

    def __iter__(self) -> Iterator[Manual]:
        return iter(self._manuals.values())

    def __len__(self) -> int:
        return len(self._manuals)

    def __contains__(self, document: object) -> bool:
        return document in self._manuals

    def get(self, document: str) -> Manual:
        try:
            return self._manuals[document]
        except KeyError:
            raise CorpusError(f"{document!r} is not one of the {len(self)} corpus manuals") from None

    def path(self, manual: Manual) -> Path:
        return self.data_dir / manual.file

    def select(self, tiers: Iterable[int] | None = None, files: Iterable[str] | None = None) -> list[Manual]:
        """Manuals in manifest order, filtered by tier and by file name (an unknown name raises)."""
        wanted_tiers = set(tiers) if tiers else None
        wanted_files = {self.get(file).file for file in files} if files else None
        return [
            manual
            for manual in self
            if (wanted_tiers is None or manual.tier in wanted_tiers)
            and (wanted_files is None or manual.file in wanted_files)
        ]

    def tier_counts(self) -> dict[int, int]:
        counts = Counter(manual.tier for manual in self)
        return {tier: counts[tier] for tier in TIERS}

    def verify(self, manuals: Iterable[Manual] | None = None, *, check_pages: bool = True) -> list[CorpusIssue]:
        """The brief's corpus check: every PDF present, unedited (SHA-256) and with the right page count."""
        issues: list[CorpusIssue] = []
        for manual in self if manuals is None else manuals:
            path = self.path(manual)
            if not path.is_file():
                issues.append(CorpusIssue(manual.file, f"missing from {self.data_dir}"))
                continue
            if sha256_of(path) != manual.sha256:
                issues.append(CorpusIssue(manual.file, "SHA-256 differs from the pinned copy (a wrong or edited PDF)"))
                continue
            if check_pages:
                pages = self.inspector.page_count(path)
                if pages != manual.pages:
                    issues.append(CorpusIssue(manual.file, f"{pages} pages, expected {manual.pages}"))
        return issues

    def page_labels(self, document: str) -> PageLabels:
        return PageLabels(self.inspector.page_labels(self.path(self.get(document))))

    def page_text(self, document: str, pdf_page: int) -> str:
        return self.inspector.page_text(self.path(self.get(document)), pdf_page)
