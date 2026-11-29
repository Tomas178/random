"""Ingestion: Docling conversion, chunk data and metadata, the chunkers, and the quality report.

The pipeline behind `python -m assistant.ingest` is `assistant.ingestion.pipeline.IngestionPipeline`
(not imported here: it loads Chroma).
"""

from assistant.ingestion.builder import ChunkBuilder
from assistant.ingestion.chunk import CHUNK_TYPES, REQUIRED_METADATA, Chunk, ChunkDraft, ChunkMetadata, EmbedText
from assistant.ingestion.conversion import ConversionError, ConversionOptions, DoclingConverter
from assistant.ingestion.metadata import ChunkTypeClassifier, CommandNameResolver, IdentifierExtractor
from assistant.ingestion.quality import ChunkQualityReport
from assistant.ingestion.tokens import TokenCounter, TokenCounting

__all__ = [
    "CHUNK_TYPES",
    "Chunk",
    "ChunkBuilder",
    "ChunkDraft",
    "ChunkMetadata",
    "ChunkQualityReport",
    "ChunkTypeClassifier",
    "CommandNameResolver",
    "ConversionError",
    "ConversionOptions",
    "DoclingConverter",
    "EmbedText",
    "IdentifierExtractor",
    "REQUIRED_METADATA",
    "TokenCounter",
    "TokenCounting",
]
