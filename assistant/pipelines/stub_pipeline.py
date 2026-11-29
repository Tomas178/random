"""The day-1 walking skeleton (`ZOS_STUB=1`): proves both front doors reach the same core."""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import Stage
from assistant.pipelines.base import PipelineResult, StagePipeline

if TYPE_CHECKING:
    from assistant.pipelines.base import Query


class StubPipeline(StagePipeline):
    """The walking skeleton: proves both front doors reach the same core. No index, no API calls."""

    def __init__(self, stage: Stage) -> None:
        self.stage = stage

    def run(self, query: Query) -> PipelineResult:
        return PipelineResult(
            answer=(
                f"[stub] The core received your question as {query.role} at stage {query.stage}. "
                "Set ZOS_STUB=0 (the default) once the index is built for real answers."
            ),
            citations=[],
            refused=False,
        )
