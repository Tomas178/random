"""The agentic stage: runs the LangGraph agent and maps its state onto the contract."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from assistant.core import REFUSAL, ROLES, Citation, Stage, as_role
from assistant.pipelines.base import PipelineResult, StagePipeline

if TYPE_CHECKING:
    from assistant.agent.agent_graph import AgentGraph
    from assistant.pipelines.base import Query


class AgenticPipeline(StagePipeline):
    """The LangGraph agent: routing, lookups, grading, a capped retry loop, memory and the approval gate."""

    stage: Stage = "agentic"

    def __init__(self, graph: AgentGraph) -> None:
        self.graph = graph

    def run(self, query: Query) -> PipelineResult:
        from assistant.retrievers.base import RetrievedChunk

        thread_id = query.thread_id or f"oneoff-{uuid.uuid4().hex}"
        try:
            state = self.graph.run(query.question, query.role, thread_id, query.approve)
        finally:
            if query.thread_id is None:
                self.graph.forget(thread_id)  # a one-off question keeps no memory
        deeper = state.get("deeper_role")
        return PipelineResult(
            answer=state.get("answer") or REFUSAL,
            citations=[Citation(**c) for c in state.get("citations", [])],
            refused=bool(state.get("refused", True)),
            retrieved=[RetrievedChunk.from_dict(c) for c in state.get("retrieved", [])],
            deeper_role=as_role(deeper) if deeper in ROLES else None,
            tool_calls=list(state.get("tool_calls", [])),
        )
