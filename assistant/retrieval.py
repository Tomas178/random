"""Retrieval: dense, BM25, RRF, the reranker and query translation (the brief's assistant/retrieval.py).

Each strategy lives in its own module under assistant/retrievers/; this module is the public
entry point the brief's standard layout names, and re-exports them.
"""

from assistant.retrievers.base import QueryTranslator, RetrievedChunk, Retriever, TierScope
from assistant.retrievers.bm25 import Bm25Index, Bm25Retriever, ZosTokenizer
from assistant.retrievers.dense_retriever import DenseRetriever
from assistant.retrievers.fusion import ReciprocalRankFusion
from assistant.retrievers.hybrid_retriever import HybridRetriever
from assistant.retrievers.rerank_retriever import CrossEncoderReranker, Reranker, RerankingRetriever
from assistant.retrievers.translating_retriever import TranslatingRetriever

__all__ = [
    "Bm25Index",
    "Bm25Retriever",
    "CrossEncoderReranker",
    "DenseRetriever",
    "HybridRetriever",
    "QueryTranslator",
    "ReciprocalRankFusion",
    "Reranker",
    "RerankingRetriever",
    "RetrievedChunk",
    "Retriever",
    "TierScope",
    "TranslatingRetriever",
    "ZosTokenizer",
]
