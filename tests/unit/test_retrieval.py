"""Retrieval: tokenizer, BM25 tier masking, RRF, hybrid, rerank pinning, query translation, the store."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from assistant.config import Settings
from assistant.core import InvalidRequestError
from assistant.ingestion.chunk import Chunk, ChunkMetadata
from assistant.retrievers.base import TierScope
from assistant.retrievers.bm25 import Bm25Index, ZosTokenizer
from assistant.retrievers.fusion import ReciprocalRankFusion
from assistant.retrievers.hybrid_retriever import HybridRetriever
from assistant.retrievers.rerank_retriever import RerankingRetriever
from assistant.retrievers.translating_retriever import TranslatingRetriever
from tests.conftest import StaticRetriever, make_chunk

TOKENS = ZosTokenizer().tokenize


def test_tokenizer_keeps_near_neighbour_identifiers_apart() -> None:
    assert "isre113" in TOKENS("What does ISRE113 mean?") and "isre114" not in TOKENS("What does ISRE113 mean?")
    assert "$d jes2" in TOKENS("$D JES2") and "$d j" not in TOKENS("$D JES2")
    assert "$d j" in TOKENS("$D J")
    assert {"disp=mod", "disp", "mod"} <= set(TOKENS("DISP=MOD")) and "disp=old" not in TOKENS("DISP=MOD")
    assert {"sys1.parmlib", "sys1", "parmlib"} <= set(TOKENS("SYS1.PARMLIB"))


def test_tokenizer_keeps_keywords_that_look_like_stopwords() -> None:
    assert TOKENS("ON OFF ALL OLD") == ["on", "off", "all", "old"]


def test_tier_scope_is_the_only_role_to_tiers_mapping() -> None:
    assert TierScope.for_role("developer_operator").tiers == frozenset({1, 2})
    assert TierScope.for_role("zos_user").where() == {"tier": {"$in": [1]}}
    where = TierScope.for_role("zos_user").where(exclude_chunk_types=["index"], document="ieab600_v2r5.pdf")
    assert where == {
        "$and": [{"tier": {"$in": [1]}}, {"chunk_type": {"$nin": ["index"]}}, {"document": "ieab600_v2r5.pdf"}]
    }
    with pytest.raises(InvalidRequestError):
        TierScope.for_role("superuser")


def bm25_rows() -> list[tuple[str, str, dict]]:
    return [
        ("a", "ISRE113 Recovery failed - Unable to allocate target data set", {"tier": 3, "chunk_type": "message"}),
        ("b", "ISRE114 Recovery failed - attributes conflict", {"tier": 3, "chunk_type": "message"}),
        ("c", "Allocate a new data set with the ALLOCATE command", {"tier": 1, "chunk_type": "prose"}),
        ("d", "Index: ALLOCATE 12, 40, 112", {"tier": 1, "chunk_type": "index"}),
    ]


def test_bm25_finds_the_exact_identifier_only_inside_the_roles_tiers() -> None:
    index = Bm25Index.build(bm25_rows())
    assert [chunk_id for chunk_id, _ in index.search("ISRE113", TierScope.for_role("system_programmer"), 3)] == ["a"]
    assert index.search("ISRE113", TierScope.for_role("zos_user"), 3) == []  # message catalogues are tier 3
    assert {c for c, _ in index.search("allocate", TierScope.for_role("zos_user"), 5)} == {"c", "d"}
    assert [c for c, _ in index.search("allocate", TierScope.for_role("zos_user"), 5, ["index"])] == ["c"]


def test_bm25_index_round_trips_through_disk(tmp_path: Path) -> None:
    path = tmp_path / "bm25.json.gz"
    Bm25Index.build(bm25_rows()).save(path)
    loaded = Bm25Index.load(path)
    assert len(loaded) == 4
    assert [c for c, _ in loaded.search("ISRE113", TierScope.for_role("system_programmer"), 3)] == ["a"]


def test_rrf_rewards_chunks_that_both_rankings_like() -> None:
    a, b, c = make_chunk("a"), make_chunk("b"), make_chunk("c")
    fused = ReciprocalRankFusion(k=60).fuse([[a, b], [b, c]], top_n=3)
    assert [chunk.chunk_id for chunk in fused] == ["b", "a", "c"]
    assert fused[0].source == "fused" and fused[0].rank == 1


def test_hybrid_fuses_dense_and_bm25() -> None:
    dense = StaticRetriever([make_chunk("a"), make_chunk("b")])
    sparse = StaticRetriever([make_chunk("b"), make_chunk("c")])
    hits = HybridRetriever(dense, sparse, ReciprocalRankFusion(), depth=10).retrieve("q", "zos_user", 2)
    assert [h.chunk_id for h in hits] == ["b", "a"]


class FakeReranker:
    def __init__(self, scores: dict[str, float]) -> None:
        self.by_text = scores

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        return [next((s for key, s in self.by_text.items() if key in text), 0.0) for text in texts]


def test_reranker_reorders_but_keeps_exact_identifier_matches_on_top() -> None:
    near = make_chunk("near", text="ISRE114 attributes conflict", identifiers="|ISRE114|")
    exact = make_chunk("exact", text="ISRE113 unable to allocate", identifiers="|ISRE113|")
    other = make_chunk("other", text="Recovery of edit data")
    base = StaticRetriever([near, exact, other])
    reranker = FakeReranker({"ISRE114": 0.9, "Recovery": 0.5, "ISRE113": 0.1})
    hits = RerankingRetriever(base, reranker, depth=10).retrieve("What does ISRE113 mean?", "zos_user", 3)
    assert [h.chunk_id for h in hits] == ["exact", "near", "other"]
    plain = RerankingRetriever(base, reranker, depth=10, pin_identifiers=False)
    assert [h.chunk_id for h in plain.retrieve("What does ISRE113 mean?", "zos_user", 3)] == ["near", "other", "exact"]


class FakeTranslator:
    def translate(self, question: str) -> list[str]:
        return ["allocate a partitioned data set", question]


def test_query_translation_searches_every_rewrite_once() -> None:
    base = StaticRetriever([make_chunk("a"), make_chunk("b")])
    hits = TranslatingRetriever(base, FakeTranslator(), ReciprocalRankFusion(), depth=5).retrieve(
        "make a PDS", "zos_user", 2
    )
    assert [q for q, _, _ in base.calls] == ["make a PDS", "allocate a partitioned data set"]  # the copy is dropped
    assert len(hits) == 2


def stored_chunk(chunk_id: str, text: str, tier: int, document: str, **extra: str) -> Chunk:
    metadata = ChunkMetadata(
        document=document,
        tier=tier,
        page_start=10,
        page_end=10,
        printed_page_start="10",
        section="Test section",
        chunk_type="message" if extra.get("message_id") else "prose",
        identifiers=(),
        zos_release="2.5",
        chunker="test",
        embedding_model="BAAI/bge-small-en-v1.5",
        ingested_at="2026-11-29T00:00:00+00:00",
        content_sha256="0" * 64,
        manual_title="Test manual",
        source_sha256="0" * 64,
        chunk_index=0,
        message_id=extra.get("message_id", ""),
    )
    return Chunk(chunk_id, text, f"Test manual > Test section\n{text}", metadata)


@pytest.mark.models
def test_chunk_store_rebuilds_cleanly_and_filters_by_tier(settings: Settings) -> None:
    from assistant.store.chunk_store import ChunkStore

    chunks = [
        stored_chunk(
            "t1", "Allocate a new partitioned data set from TSO/E with the ALLOCATE command.", 1, "ikjc200_v2r5.pdf"
        ),
        stored_chunk("t2", "Display the status of jobs with the JES2 $D J command.", 2, "hasa200_v2r5.pdf"),
        stored_chunk(
            "t3",
            "ISRE113 Recovery failed: unable to allocate the target data set.",
            3,
            "f54mc00_v2r5.pdf",
            message_id="ISRE113",
        ),
    ]
    store = ChunkStore(settings, chunker="test")
    assert store.rebuild(chunks) == 3
    assert store.rebuild(chunks) == 3 and store.count() == 3  # a re-run leaves no orphans
    widest = store.query(chunks[1].text, TierScope.for_role("system_programmer"), 3)
    assert widest[0].chunk_id == "t2"  # self-retrieval: the right embedder on both sides
    assert {hit.tier for hit in store.query("allocate", TierScope.for_role("zos_user"), 3)} == {1}
    assert [row[0] for row in store.get_where({"message_id": "ISRE113"})] == ["t3"]
    store.replace_documents([chunks[0]], ["ikjc200_v2r5.pdf"])
    assert store.count() == 3
