"""The pipeline interface: a query in, a result out; one strategy class per kind of stage."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from assistant.core import Citation, Role, Stage

if TYPE_CHECKING:
    from assistant.core import ApprovalCallback
    from assistant.retrievers.base import RetrievedChunk


SINGLE_PASS_STAGES: tuple[Stage, ...] = ("baseline", "hybrid", "rerank", "query_translation")


@dataclass(frozen=True)
class Query:
    question: str
    role: Role
    stage: Stage
    thread_id: str | None = None
    approve: ApprovalCallback | None = None


@dataclass
class PipelineResult:
    answer: str
    citations: list[Citation]
    refused: bool
    retrieved: list[RetrievedChunk] = field(default_factory=list)
    deeper_role: Role | None = None
    tool_calls: list[str] = field(default_factory=list)


class StagePipeline(ABC):
    stage: Stage

    @abstractmethod
    def run(self, query: Query) -> PipelineResult: ...
