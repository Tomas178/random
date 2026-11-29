"""BM25 over every chunk with a tokenizer that keeps z/OS identifiers whole, masked to the role's tiers."""

from __future__ import annotations

import gzip
import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from assistant.core import Role
from assistant.ingestion.chunk import EmbedText
from assistant.retrievers.base import RetrievedChunk, Retriever, TierScope

if TYPE_CHECKING:
    from assistant.config import Settings
    from assistant.store.chunk_store import ChunkStore


class ZosTokenizer:
    """BM25 tokens that keep z/OS identifiers whole.

    * `ISRE113` and `ISRE114` stay distinct tokens (no splitting of digits from letters).
    * `DISP=MOD` yields `disp=mod` and its parts `disp`, `mod`; `SYS1.PARMLIB` likewise.
    * JES2 verbs get a bigram (`$d j`, `$d jes2`), so `$D J` and `$D JES2` score apart.
    * No stopwords and no stemming: ON, OFF, ALL, OLD and MOD are keywords here.
    """

    _CANDIDATE = re.compile(r"[$#@&]?[a-z0-9$#@&][a-z0-9$#@&._=/-]*")
    _SEPARATORS = re.compile(r"[._=/-]+")
    _TRAILING = "._=/-"

    def tokenize(self, text: str) -> list[str]:
        tokens: list[str] = []
        previous: str | None = None
        for raw in self._CANDIDATE.findall(text.lower()):
            token = raw.rstrip(self._TRAILING)
            if not token:
                continue
            tokens.append(token)
            if self._SEPARATORS.search(token):
                tokens.extend(part for part in self._SEPARATORS.split(token) if part)
            if previous is not None and previous.startswith("$") and previous[1:].isalpha():
                tokens.append(f"{previous} {token}")
            previous = token
        return tokens


class Bm25Index:
    """BM25 over every chunk, masked to the role's tiers at query time."""

    VERSION = 2  # 2: gzipped JSON (no pickle: a shared build/ file must never be able to run code)

    def __init__(
        self,
        ids: list[str],
        tiers: list[int],
        chunk_types: list[str],
        tokenized: list[list[str]],
        tokenizer: ZosTokenizer | None = None,
    ) -> None:
        from rank_bm25 import BM25Okapi

        self.ids = ids
        self.tiers = np.asarray(tiers, dtype=np.int16)
        self.chunk_types = np.asarray(chunk_types, dtype=object)
        self.tokenizer = tokenizer or ZosTokenizer()
        self._tokenized = tokenized  # kept so the index can be saved as plain data
        self._bm25 = BM25Okapi(tokenized) if tokenized else None

    @classmethod
    def build(
        cls, rows: Iterable[tuple[str, str, Mapping[str, Any]]], tokenizer: ZosTokenizer | None = None
    ) -> Bm25Index:
        """Build from (id, embed_text, metadata) rows."""
        tokenizer = tokenizer or ZosTokenizer()
        ids, tiers, kinds, tokenized = [], [], [], []
        for chunk_id, text, meta in rows:
            ids.append(chunk_id)
            tiers.append(int(meta["tier"]))
            kinds.append(str(meta.get("chunk_type", "")))
            tokenized.append(tokenizer.tokenize(text))
        return cls(ids, tiers, kinds, tokenized, tokenizer)

    @classmethod
    def build_from_store(cls, store: ChunkStore) -> Bm25Index:
        """Rebuild from Chroma alone: the embed text is reconstructed from the stored metadata."""

        def rows() -> Iterable[tuple[str, str, Mapping[str, Any]]]:
            for chunk_id, text, meta in store.iter_all():
                embed = EmbedText.compose(
                    str(meta.get("manual_title", "")),
                    str(meta.get("section", "")),
                    text,
                    str(meta.get("chunk_type", "")),
                )
                yield chunk_id, embed, meta

        return cls.build(rows())

    def __len__(self) -> int:
        return len(self.ids)

    def search(
        self, query: str, scope: TierScope, k: int, exclude_chunk_types: Sequence[str] = ()
    ) -> list[tuple[str, float]]:
        if self._bm25 is None:
            return []
        scores = np.asarray(self._bm25.get_scores(self.tokenizer.tokenize(query)), dtype=float)
        mask = np.isin(self.tiers, sorted(scope.tiers))
        if exclude_chunk_types:
            mask &= ~np.isin(self.chunk_types, list(exclude_chunk_types))
        scores = np.where(mask, scores, -np.inf)
        top = np.argsort(-scores, kind="stable")[:k]
        return [(self.ids[i], float(scores[i])) for i in top if np.isfinite(scores[i]) and scores[i] > 0]

    @staticmethod
    def path_for(settings: Settings, chunker: str) -> Path:
        return settings.index_dir / f"bm25_{chunker}.json.gz"

    def save(self, path: Path) -> None:
        """Plain data only (gzipped JSON); BM25's statistics are recomputed on load in seconds."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.VERSION,
            "ids": self.ids,
            "tiers": [int(t) for t in self.tiers],
            "chunk_types": [str(c) for c in self.chunk_types],
            "tokenized": self._tokenized,
        }
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            json.dump(payload, handle)

    @classmethod
    def load(cls, path: Path) -> Bm25Index:
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found; run `python -m assistant.ingest` to build it.")
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
        if payload.get("version") != cls.VERSION:
            raise ValueError(f"{path} was built by another index version; re-run ingestion.")
        return cls(payload["ids"], payload["tiers"], payload["chunk_types"], payload["tokenized"])


class Bm25Retriever(Retriever):
    """Keyword retrieval over the same chunks; half of the day-3 hybrid stage."""

    name = "bm25"

    def __init__(
        self,
        store: ChunkStore,
        index: Bm25Index | Callable[[], Bm25Index],
        exclude_chunk_types: Sequence[str] = (),
    ) -> None:
        # A callable defers loading (or building) the index to the first search, so constructing
        # a pipeline never touches the store.
        self.store = store
        self._index = index
        self.exclude_chunk_types = tuple(exclude_chunk_types)

    @property
    def index(self) -> Bm25Index:
        if not isinstance(self._index, Bm25Index):
            self._index = self._index()
        return self._index

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:
        scope = TierScope.for_role(role)
        depth = k * 10 if document else k
        hits = self.index.search(query, scope, depth, self.exclude_chunk_types)
        found = self.store.get([chunk_id for chunk_id, _ in hits])
        results: list[RetrievedChunk] = []
        for chunk_id, score in hits:
            if chunk_id not in found:
                continue
            text, meta = found[chunk_id]
            if document and meta.get("document") != document:
                continue
            results.append(RetrievedChunk(chunk_id, text, meta, score, len(results) + 1, "bm25"))
            if len(results) == k:
                break
        return results
