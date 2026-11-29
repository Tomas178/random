"""The vector store: one Chroma collection per chunker, embedded with fastembed's bge-small."""

from assistant.store.chunk_store import ChunkStore
from assistant.store.embeddings import FastEmbedEmbeddingFunction

__all__ = [
    "ChunkStore",
    "FastEmbedEmbeddingFunction",
]
