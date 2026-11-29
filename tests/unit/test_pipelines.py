"""Pipelines: every stage builds without touching the store, stages stack, single pass, the core's run()."""

from __future__ import annotations

from assistant.config import Settings
from assistant.core import STAGES, Assistant
from assistant.generation.answer_generator import AnswerGenerator, GenerationOutput
from assistant.observability.tracing import Tracer
from assistant.pipelines.agentic_pipeline import AgenticPipeline
from assistant.pipelines.base import Query
from assistant.pipelines.factory import PipelineFactory
from assistant.pipelines.retriever_factory import RetrieverFactory
from assistant.pipelines.single_pass_pipeline import SinglePassPipeline
from assistant.pipelines.stub_pipeline import StubPipeline
from assistant.retrievers.dense_retriever import DenseRetriever
from assistant.retrievers.hybrid_retriever import HybridRetriever
from assistant.retrievers.rerank_retriever import RerankingRetriever
from assistant.retrievers.translating_retriever import TranslatingRetriever
from tests.conftest import FakeGateway, StaticRetriever, make_chunk

OFF = Tracer(enabled=False)


def single_pass() -> SinglePassPipeline:
    gateway = FakeGateway({"generate": GenerationOutput(answerable=True, answer="Use ALLOCATE.", cited_passages=[1])})
    return SinglePassPipeline("baseline", StaticRetriever([make_chunk("a")]), AnswerGenerator(gateway), OFF, k=5)


def test_stub_mode_answers_every_stage_without_an_index(settings: Settings) -> None:
    factory = PipelineFactory(settings.with_changes(stub=True), OFF)
    assert factory.implemented() == list(STAGES)
    assert all(isinstance(factory.get(stage), StubPipeline) for stage in STAGES)


def test_every_real_stage_builds_without_touching_the_store(settings: Settings) -> None:
    factory = PipelineFactory(settings, OFF)  # no index exists in this temp dir, and nothing may read one yet
    assert factory.implemented() == list(STAGES)
    assert isinstance(factory.get("baseline"), SinglePassPipeline)
    assert isinstance(factory.get("agentic"), AgenticPipeline)


def test_each_retrieval_stage_stacks_on_the_previous_one(settings: Settings) -> None:
    retrievers = RetrieverFactory(settings, FakeGateway())
    dense = retrievers.for_stage("baseline")
    hybrid = retrievers.for_stage("hybrid")
    rerank = retrievers.for_stage("rerank")
    translation = retrievers.for_stage("query_translation")
    assert isinstance(dense, DenseRetriever)
    assert isinstance(hybrid, HybridRetriever) and hybrid.dense is dense
    assert isinstance(rerank, RerankingRetriever) and rerank.base is hybrid
    assert isinstance(translation, RerankingRetriever) and isinstance(translation.base, TranslatingRetriever)
    assert translation.base.base is hybrid
    assert retrievers.for_stage("agentic") is rerank  # the agent searches with agent_retrieval_stage


def test_a_single_pass_retrieves_then_generates() -> None:
    result = single_pass().run(Query("How do I allocate a data set?", "zos_user", "baseline"))
    assert not result.refused and result.tool_calls == []
    assert result.citations[0].document == "ikjc500_v2r5.pdf"
    assert [c.chunk_id for c in result.retrieved] == ["a"]


def test_the_core_reports_retrieved_chunks_and_latency(settings: Settings) -> None:
    assistant = Assistant(settings, PipelineFactory(settings, OFF, overrides={"baseline": single_pass()}), OFF)
    run = assistant.run("How do I allocate a data set?", stage="baseline", role="zos_user")
    assert run.answer.stage == "baseline" and run.answer.citations
    assert [c.chunk_id for c in run.retrieved] == ["a"] and run.latency_s >= 0
    assert run.usage is not None and run.usage.calls == 0  # the fake gateway records no billed calls
