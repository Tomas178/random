"""The vector store: one Chroma collection per chunker, rebuilt cleanly and queried within a tier scope."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from assistant.core import IndexNotBuiltError
from assistant.store.embeddings import FastEmbedEmbeddingFunction

if TYPE_CHECKING:
    from assistant.config import Settings
    from assistant.ingestion.chunk import Chunk
    from assistant.retrievers.base import RetrievedChunk, TierScope


class ChunkStore:
    """A Chroma collection of chunks: rebuilt cleanly by ingestion, queried within a tier scope."""

    def __init__(
        self,
        settings: Settings,
        chunker: str | None = None,
        embedding_function: FastEmbedEmbeddingFunction | None = None,
        client: Any = None,
    ) -> None:
        self.settings = settings
        self.chunker = chunker or settings.chunker
        self.name = settings.collection_name(self.chunker)
        self.embedding_function = embedding_function or FastEmbedEmbeddingFunction(settings.embedding_model)
        self._client = client
        self._collection: Any = None

    # Chroma plumbing -------------------------------------------------------------------
    @property
    def client(self) -> Any:
        if self._client is None:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            self.settings.chroma_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self.settings.chroma_dir), settings=ChromaSettings(anonymized_telemetry=False)
            )
        return self._client

    def exists(self) -> bool:
        return self.name in {getattr(c, "name", c) for c in self.client.list_collections()}

    @property
    def collection(self) -> Any:
        if self._collection is None:
            if not self.exists():
                raise IndexNotBuiltError(
                    f"Collection {self.name!r} not found in {self.settings.chroma_dir}. "
                    f"Run `python -m assistant.ingest --chunker {self.chunker}` first."
                )
            self._collection = self.client.get_collection(self.name, embedding_function=self.embedding_function)
        return self._collection

    def _create(self) -> Any:
        self._collection = self.client.create_collection(
            self.name,
            embedding_function=self.embedding_function,
            configuration={"hnsw": {"space": "cosine"}},
            metadata={
                "chunker": self.chunker,
                "embedding_model": self.settings.embedding_model,
                "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
            },
        )
        return self._collection

    # Writing ---------------------------------------------------------------------------
    def rebuild(self, chunks: Iterable[Chunk], batch_size: int = 256) -> int:
        """Replace the whole collection: delete it, create it, add every chunk. No orphans can survive."""
        if self.exists():
            self.client.delete_collection(self.name)
        self._collection = None
        self._create()
        return self._add(chunks, batch_size)

    def replace_documents(self, chunks: Sequence[Chunk], documents: Iterable[str], batch_size: int = 256) -> int:
        """Replace only the given manuals' chunks (partial ingests), leaving the rest of the index alone."""
        if not self.exists():
            self._create()
        documents = sorted(set(documents))
        if documents:
            self.collection.delete(where={"document": {"$in": documents}})
        return self._add(chunks, batch_size)

    def _add(self, chunks: Iterable[Chunk], batch_size: int) -> int:
        added = 0
        batch: list[Chunk] = []
        for chunk in chunks:
            batch.append(chunk)
            if len(batch) >= batch_size:
                added += self._add_batch(batch)
                batch = []
        if batch:
            added += self._add_batch(batch)
        return added

    def _add_batch(self, batch: list[Chunk]) -> int:
        # Embed the contextual text (title > section > text) but store the plain text for readers.
        embeddings = self.embedding_function([chunk.embed_text for chunk in batch])
        self.collection.add(
            ids=[chunk.chunk_id for chunk in batch],
            embeddings=embeddings,
            documents=[chunk.text for chunk in batch],
            metadatas=[chunk.metadata.to_chroma() for chunk in batch],
        )
        return len(batch)

    # Reading ---------------------------------------------------------------------------
    def count(self) -> int:
        return self.collection.count()

    def query(
        self,
        text: str,
        scope: TierScope,
        k: int,
        *,
        exclude_chunk_types: Sequence[str] = (),
        document: str | None = None,
    ) -> list[RetrievedChunk]:
        from assistant.retrievers.base import RetrievedChunk

        result = self.collection.query(
            query_texts=[text],
            n_results=k,
            where=scope.where(exclude_chunk_types=exclude_chunk_types, document=document),
            include=["documents", "metadatas", "distances"],
        )
        hits = []
        for rank, (chunk_id, doc, meta, distance) in enumerate(
            zip(result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0], strict=True),
            start=1,
        ):
            hits.append(RetrievedChunk(chunk_id, doc, dict(meta), 1.0 - float(distance), rank, "dense"))
        return hits

    def get(self, ids: Sequence[str]) -> dict[str, tuple[str, dict[str, Any]]]:
        if not ids:
            return {}
        result = self.collection.get(ids=list(ids), include=["documents", "metadatas"])
        return {
            chunk_id: (doc, dict(meta))
            for chunk_id, doc, meta in zip(result["ids"], result["documents"], result["metadatas"], strict=True)
        }

    def get_where(self, where: dict[str, Any], limit: int = 50) -> list[tuple[str, str, dict[str, Any]]]:
        result = self.collection.get(where=where, limit=limit, include=["documents", "metadatas"])
        rows = list(zip(result["ids"], result["documents"], result["metadatas"], strict=True))
        return [(chunk_id, doc, dict(meta)) for chunk_id, doc, meta in rows]

    def iter_all(
        self, batch_size: int = 5000, where: dict[str, Any] | None = None
    ) -> Iterator[tuple[str, str, dict[str, Any]]]:
        """Every (id, text, metadata) in the collection (optionally filtered), page by page."""
        offset = 0
        while True:
            result = self.collection.get(
                where=where, include=["documents", "metadatas"], limit=batch_size, offset=offset
            )
            if not result["ids"]:
                return
            for chunk_id, doc, meta in zip(result["ids"], result["documents"], result["metadatas"], strict=True):
                yield chunk_id, doc, dict(meta)
            offset += len(result["ids"])
