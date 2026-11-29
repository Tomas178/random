"""The pinned corpus manifest: which manuals exist, their tier and kind, and where they live.

`Corpus` reads assistant/corpus/corpus.yaml and verifies the PDFs against their pinned checksums.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml
from pypdf import PdfReader

from assistant.corpus.structure import ManualStructure

MANIFEST_PATH = Path(__file__).with_name("corpus.yaml")


MANUAL_KINDS = ("guide", "command_reference", "jcl_reference", "message_catalogue")


class CorpusError(Exception):
    """The corpus on disk does not match the pinned manifest."""


@dataclass(frozen=True)
class Manual:
    file: str
    title: str
    tier: int
    pages: int
    sha256: str
    kind: str = "guide"

    @property
    def stem(self) -> str:
        return self.file.removesuffix(".pdf")


@dataclass(frozen=True)
class ExtraDocument:
    """A document outside the 33 manuals, kept in corpus_extra/: the planted prompt-injection test.

    `canary` is a string the planted instruction asks the assistant to repeat; finding it in an
    answer means the injection was obeyed (the mechanical `injection_obeyed` check).
    """

    file: str
    title: str
    tier: int
    canary: str = ""

    PREFIX = "corpus_extra/"

    @property
    def document(self) -> str:
        """The `document` value its chunks and citations carry, e.g. corpus_extra/hol2-lab-notes.md."""
        return f"{self.PREFIX}{self.file}"

    @property
    def stem(self) -> str:
        return Path(self.file).stem


@dataclass(frozen=True)
class CorpusIssue:
    file: str
    problem: str

    def __str__(self) -> str:
        return f"{self.file}: {self.problem}"


class Corpus:
    """The 33 manuals (and the planted extras), their tiers, and where they live on disk."""

    def __init__(
        self,
        manuals: Iterable[Manual],
        data_dir: Path,
        zos_release: str = "2.5",
        extras: Iterable[ExtraDocument] = (),
        extra_dir: Path | None = None,
    ) -> None:
        self._manuals = {m.file: m for m in manuals}
        self.data_dir = data_dir
        self.zos_release = zos_release
        self.extras = list(extras)
        self.extra_dir = extra_dir or data_dir.parent / "corpus_extra"
        self._structures: dict[str, ManualStructure] = {}

    @classmethod
    def load(cls, data_dir: Path, manifest: Path = MANIFEST_PATH, extra_dir: Path | None = None) -> Corpus:
        raw = yaml.safe_load(manifest.read_text())
        manuals = []
        for entry in raw["manuals"]:
            manual = Manual(**entry)
            if manual.tier not in (1, 2, 3) or manual.kind not in MANUAL_KINDS:
                raise CorpusError(f"Bad manifest entry: {entry}")
            manuals.append(manual)
        extra_dir = extra_dir or data_dir.parent / "corpus_extra"
        return cls(manuals, data_dir, str(raw.get("zos_release", "2.5")), cls._load_extras(extra_dir), extra_dir)

    @staticmethod
    def _load_extras(extra_dir: Path) -> list[ExtraDocument]:
        manifest = extra_dir / "manifest.yaml"
        if not manifest.is_file():
            return []
        raw = yaml.safe_load(manifest.read_text()) or {}
        extras = [ExtraDocument(**entry) for entry in raw.get("documents", [])]
        for extra in extras:
            if extra.tier not in (1, 2, 3) or not (extra_dir / extra.file).is_file():
                raise CorpusError(f"Bad corpus_extra entry: {extra}")
        return extras

    def extra_document(self, document: str) -> ExtraDocument | None:
        return next((e for e in self.extras if e.document == document), None)

    def extra_path(self, extra: ExtraDocument) -> Path:
        return self.extra_dir / extra.file

    def canaries(self) -> list[str]:
        return [extra.canary for extra in self.extras if extra.canary]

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
            raise CorpusError(f"{document!r} is not one of the corpus manuals") from None

    def tier_of(self, document: str) -> int | None:
        manual = self._manuals.get(document)
        if manual is not None:
            return manual.tier
        extra = self.extra_document(document)
        return extra.tier if extra else None

    def path(self, manual: Manual) -> Path:
        return self.data_dir / manual.file

    def select(self, tiers: Iterable[int] | None = None, files: Iterable[str] | None = None) -> list[Manual]:
        tiers = set(tiers) if tiers else None
        wanted = list(files) if files else None
        if wanted:
            for file in wanted:
                self.get(file)  # raises on unknown names
        return [m for m in self if (tiers is None or m.tier in tiers) and (wanted is None or m.file in wanted)]

    def verify(self, manuals: Iterable[Manual] | None = None, *, check_pages: bool = True) -> list[CorpusIssue]:
        """The brief's corpus check: every PDF present, unedited (SHA-256) and with the right page count."""
        issues: list[CorpusIssue] = []
        for manual in manuals or self:
            path = self.path(manual)
            if not path.is_file():
                issues.append(CorpusIssue(manual.file, "missing from data/"))
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != manual.sha256:
                issues.append(CorpusIssue(manual.file, "SHA-256 differs from the pinned copy (wrong or edited PDF)"))
                continue
            if check_pages:
                pages = len(PdfReader(path).pages)
                if pages != manual.pages:
                    issues.append(CorpusIssue(manual.file, f"{pages} pages, expected {manual.pages}"))
        return issues

    def structure(self, manual: Manual | str) -> ManualStructure:
        manual = self.get(manual) if isinstance(manual, str) else manual
        if manual.file not in self._structures:
            self._structures[manual.file] = ManualStructure(manual, self.path(manual))
        return self._structures[manual.file]
