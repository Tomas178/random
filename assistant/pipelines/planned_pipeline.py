"""Stands in for a stage this build does not provide, with a clear error."""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import Stage, StageNotImplementedError
from assistant.pipelines.base import StagePipeline

if TYPE_CHECKING:
    from assistant.pipelines.base import PipelineResult, Query


class PlannedPipeline(StagePipeline):
    """A stage in the contract that this build does not provide."""

    def __init__(self, stage: Stage, reason: str) -> None:
        self.stage = stage
        self.reason = reason

    def run(self, query: Query) -> PipelineResult:
        raise StageNotImplementedError(f"Stage {self.stage!r} is not available: {self.reason}")
