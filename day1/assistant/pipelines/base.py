"""The pipeline interface: a checked query in, a result out; one strategy class per kind of stage."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from assistant.core import Citation, Role, Stage


@dataclass(frozen=True)
class Query:
    """A checked question, as every pipeline receives it."""

    question: str
    role: Role
    stage: Stage
    thread_id: str | None = None


@dataclass(frozen=True)
class PipelineResult:
    """What a pipeline decides. The core, not the pipeline, adds the role, stage, thread id and trace id."""

    answer: str
    citations: list[Citation] = field(default_factory=list)
    refused: bool = False
    deeper_role: Role | None = None
    tool_calls: list[str] = field(default_factory=list)


class StagePipeline(ABC):
    """How one stage answers a query. Each stage brings its own subclass as it is built."""

    @abstractmethod
    def run(self, query: Query) -> PipelineResult: ...
