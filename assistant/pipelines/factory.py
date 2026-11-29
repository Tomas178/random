"""Builds (once) the pipeline for each stage, with overrides for tests and the gate's sabotage run."""

from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from assistant.agent.deeper_role import DeeperRoleFinder
from assistant.agent.routing import QuestionRouter
from assistant.agent.toolkit import AgentToolkit
from assistant.core import STAGES, Stage
from assistant.generation.grading import RetrievalGrader
from assistant.generation.translation import FollowUpContextualizer, MultiQueryTranslator
from assistant.pipelines.agentic_pipeline import AgenticPipeline
from assistant.pipelines.base import SINGLE_PASS_STAGES, StagePipeline
from assistant.pipelines.planned_pipeline import PlannedPipeline
from assistant.pipelines.retriever_factory import RetrieverFactory
from assistant.pipelines.single_pass_pipeline import SinglePassPipeline
from assistant.pipelines.stub_pipeline import StubPipeline
from assistant.toolbox.lookup_command import LookupCommandTool
from assistant.toolbox.lookup_message import LookupMessageTool
from assistant.toolbox.report_doc_gap import ReportDocGapTool

if TYPE_CHECKING:
    from assistant.agent.agent_graph import AgentGraph
    from assistant.config import Settings
    from assistant.generation.answer_generator import AnswerGenerator
    from assistant.llm.gateway import LLMGateway
    from assistant.observability.tracing import Tracer
    from assistant.retrievers.base import Retriever


class PipelineFactory:
    """Builds (once) the pipeline for each stage.

    `overrides` replaces whole pipelines (tests); `retriever` replaces every stage's retriever
    (the gate's deliberately failing run).
    """

    def __init__(
        self,
        settings: Settings,
        tracer: Tracer,
        *,
        overrides: dict[str, StagePipeline] | None = None,
        retriever: Retriever | None = None,
        gateway: LLMGateway | None = None,
    ) -> None:
        self.settings = settings
        self.tracer = tracer
        self._pipelines: dict[str, StagePipeline] = dict(overrides or {})
        self._retriever_override = retriever
        self._gateway = gateway

    def get(self, stage: Stage) -> StagePipeline:
        if stage not in self._pipelines:
            self._pipelines[stage] = self._build(stage)
        return self._pipelines[stage]

    def implemented(self) -> list[Stage]:
        """The stages that can run (building a pipeline is cheap: models and indexes load on first use)."""
        return [stage for stage in STAGES if not isinstance(self.get(stage), PlannedPipeline)]

    def _build(self, stage: Stage) -> StagePipeline:
        if self.settings.stub:
            return StubPipeline(stage)
        if stage in SINGLE_PASS_STAGES:
            return SinglePassPipeline(
                stage, self.retriever_for(stage), self.generator(), self.tracer, self.settings.top_k
            )
        if stage == "agentic":
            return AgenticPipeline(self.agent_graph())
        return PlannedPipeline(stage, "unknown stage")

    # Shared components -------------------------------------------------------------------
    @property
    def gateway(self) -> LLMGateway:
        if self._gateway is None:
            from assistant.llm.gateway import LLMGateway

            self._gateway = LLMGateway(self.settings, self.tracer)
        return self._gateway

    @cached_property
    def retrievers(self) -> RetrieverFactory:
        return RetrieverFactory(self.settings, self.gateway)

    def retriever_for(self, stage: Stage) -> Retriever:
        return self._retriever_override or self.retrievers.for_stage(stage)

    def retriever(self) -> Retriever:
        """The retrieval MCP's `search_docs` and the agent use: the best measured stage."""
        return self.retriever_for(self.settings.agent_retrieval_stage)

    def generator(self) -> AnswerGenerator:
        from assistant.generation.answer_generator import AnswerGenerator

        return AnswerGenerator(self.gateway, zos_release=self.settings.zos_release)

    def agent_graph(self) -> AgentGraph:
        from assistant.agent.agent_graph import AgentGraph

        settings = self.settings
        lookup_command = LookupCommandTool(self.retrievers.store)
        grader = RetrievalGrader(self.gateway, zos_release=settings.zos_release)
        search = self.retriever()
        tools = AgentToolkit(
            router=QuestionRouter(lambda: lookup_command.index),
            search=search,
            lookup_message=LookupMessageTool(self.retrievers.store),
            lookup_command=lookup_command,
            grader=grader,
            rewriter=MultiQueryTranslator(self.gateway, 1, zos_release=settings.zos_release),
            contextualizer=FollowUpContextualizer(self.gateway),
            generator=self.generator(),
            deeper_roles=DeeperRoleFinder(search, grader, settings.top_k),
            doc_gaps=ReportDocGapTool(settings.doc_gaps_path, settings.zos_release),
            k=settings.top_k,
            max_iterations=settings.agent_max_iterations,
            history_turns=settings.agent_history_turns,
        )
        return AgentGraph(tools, self.tracer)
