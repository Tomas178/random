"""Stage pipelines: one strategy class per kind of stage, built by `PipelineFactory`."""

from assistant.pipelines.agentic_pipeline import AgenticPipeline
from assistant.pipelines.base import SINGLE_PASS_STAGES, PipelineResult, Query, StagePipeline
from assistant.pipelines.factory import PipelineFactory
from assistant.pipelines.planned_pipeline import PlannedPipeline
from assistant.pipelines.retriever_factory import RetrieverFactory
from assistant.pipelines.single_pass_pipeline import SinglePassPipeline
from assistant.pipelines.stub_pipeline import StubPipeline

__all__ = [
    "AgenticPipeline",
    "PipelineFactory",
    "PipelineResult",
    "PlannedPipeline",
    "Query",
    "RetrieverFactory",
    "SINGLE_PASS_STAGES",
    "SinglePassPipeline",
    "StagePipeline",
    "StubPipeline",
]
