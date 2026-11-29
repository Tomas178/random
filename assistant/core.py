"""The contract and the one core both front doors call.

`Answer`, `Citation`, `ROLE_TIERS`, the refusal string and the `answer()` signature are
exactly the brief's (docs/brief.md, "The contract"). `answer()` adds one keyword-only
argument, `approve`, for the approval gate (ADR 0001): the console passes a y/N prompt;
MCP and the eval pass nothing, so a side effect can never run from them.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, get_args

from pydantic import BaseModel

if TYPE_CHECKING:
    from assistant.config import Settings
    from assistant.llm.usage import LLMUsage
    from assistant.observability.tracing import Tracer
    from assistant.pipelines.factory import PipelineFactory
    from assistant.retrievers.base import RetrievedChunk

Stage = Literal["baseline", "hybrid", "rerank", "query_translation", "agentic"]
Role = Literal["zos_user", "developer_operator", "system_programmer"]

STAGES: tuple[Stage, ...] = get_args(Stage)
ROLES: tuple[Role, ...] = get_args(Role)

ROLE_TIERS: dict[Role, set[int]] = {
    "zos_user": {1},
    "developer_operator": {1, 2},
    "system_programmer": {1, 2, 3},
}

REFUSAL = "I could not find this in the z/OS documentation."


class Citation(BaseModel):
    document: str  # file name, e.g. "ieab600_v2r5.pdf"
    page: int  # 1-based PDF page within that file
    section: str  # heading path, e.g. "Chapter 12. DD statement > DISP parameter"


class Answer(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool
    deeper_role: Role | None  # set only when refused because the answer lies above the user's role
    role: Role
    stage: Stage
    thread_id: str | None
    tool_calls: list[str]  # tool names the agent called, in order; empty before the agentic stage
    trace_id: str | None  # the Langfuse trace for this answer


ApprovalCallback = Callable[[dict], bool]


class AssistantError(Exception):
    """Base class for errors the front doors show to the user."""


class InvalidRequestError(AssistantError, ValueError):
    """The question, role, stage or thread id is not acceptable."""


class StageNotImplementedError(AssistantError, NotImplementedError):
    """The stage exists in the contract but has not been built yet."""


class IndexNotBuiltError(AssistantError, RuntimeError):
    """The vector store has no collection yet: run `python -m assistant.ingest`."""


def as_role(value: str) -> Role:
    """Validate a role name coming from outside (CLI, MCP, env) and narrow its type."""
    if value not in ROLES:
        raise InvalidRequestError(f"Unknown role {value!r}; expected one of {', '.join(ROLES)}.")
    return value  # narrowed to Role by the membership test


def as_stage(value: str) -> Stage:
    """Validate a stage name coming from outside and narrow its type."""
    if value not in STAGES:
        raise InvalidRequestError(f"Unknown stage {value!r}; expected one of {', '.join(STAGES)}.")
    return value  # narrowed to Stage by the membership test


@dataclass
class AnswerRun:
    """An answer plus what the evaluation needs: the retrieved chunks, token usage and latency."""

    answer: Answer
    retrieved: list[RetrievedChunk] = field(default_factory=list)
    usage: LLMUsage | None = None
    latency_s: float = 0.0


class Assistant:
    """The core. Validates the request, runs the stage's pipeline inside a trace, returns an `Answer`."""

    _default: Assistant | None = None
    _default_lock = threading.Lock()

    def __init__(
        self,
        settings: Settings | None = None,
        pipelines: PipelineFactory | None = None,
        tracer: Tracer | None = None,
    ) -> None:
        from assistant.config import Settings
        from assistant.observability.tracing import Tracer
        from assistant.pipelines.factory import PipelineFactory

        self.settings = settings or Settings.load()
        if self.settings.default_stage not in STAGES:
            raise InvalidRequestError(f"ZOS_DEFAULT_STAGE={self.settings.default_stage!r} is not a stage")
        self.tracer = tracer or Tracer()
        self.pipelines = pipelines or PipelineFactory(self.settings, self.tracer)

    @classmethod
    def default(cls) -> Assistant:
        """The process-wide assistant behind `answer()`, built on first use."""
        if cls._default is None:
            with cls._default_lock:
                if cls._default is None:
                    cls._default = cls()
        return cls._default

    @classmethod
    def set_default(cls, assistant: Assistant | None) -> None:
        """Swap the process-wide assistant (tests, the eval sabotage run)."""
        with cls._default_lock:
            cls._default = assistant

    @classmethod
    def flush_default(cls) -> None:
        """Send the default assistant's buffered traces before a short-lived process exits."""
        if cls._default is not None:
            cls._default.tracer.flush()

    def validate(self, question: str, stage: str, role: str, thread_id: str | None) -> str:
        if not isinstance(question, str) or not question.strip():
            raise InvalidRequestError("The question is empty.")
        question = question.strip()
        if len(question) > self.settings.max_question_chars:
            raise InvalidRequestError(f"The question is longer than {self.settings.max_question_chars} characters.")
        if stage not in STAGES:
            raise InvalidRequestError(f"Unknown stage {stage!r}; expected one of {', '.join(STAGES)}.")
        if role not in ROLES:
            raise InvalidRequestError(f"Unknown role {role!r}; expected one of {', '.join(ROLES)}.")
        if thread_id is not None and (not thread_id or len(thread_id) > 64):
            raise InvalidRequestError("thread_id must be 1-64 characters.")
        return question

    def run(
        self,
        question: str,
        thread_id: str | None = None,
        stage: Stage = "agentic",
        role: Role = "zos_user",
        *,
        approve: ApprovalCallback | None = None,
    ) -> AnswerRun:
        from assistant.llm.usage import UsageMeter
        from assistant.pipelines.base import Query

        question = self.validate(question, stage, role, thread_id)
        pipeline = self.pipelines.get(stage)  # raises StageNotImplementedError for planned stages
        query = Query(question=question, role=role, stage=stage, thread_id=thread_id, approve=approve)
        meter = UsageMeter()
        started = time.perf_counter()
        with (
            meter.activate(),
            self.tracer.trace(
                "answer",
                input={"question": question, "role": role, "stage": stage},
                metadata={"stage": stage, "role": role, "thread_id": thread_id},
                session_id=thread_id,
                tags=[f"stage:{stage}", f"role:{role}"],
            ) as span,
        ):
            result = pipeline.run(query)
            answer = Answer(
                answer=result.answer,
                citations=result.citations,
                refused=result.refused,
                deeper_role=result.deeper_role,
                role=role,
                stage=stage,
                thread_id=thread_id,
                tool_calls=result.tool_calls,
                trace_id=self.tracer.current_trace_id(),
            )
            span.update(output=answer.model_dump(exclude={"trace_id"}))
        return AnswerRun(answer, result.retrieved, meter.total, time.perf_counter() - started)

    def answer(
        self,
        question: str,
        thread_id: str | None = None,
        stage: Stage = "agentic",
        role: Role = "zos_user",
        *,
        approve: ApprovalCallback | None = None,
    ) -> Answer:
        return self.run(question, thread_id=thread_id, stage=stage, role=role, approve=approve).answer


def answer(
    question: str,
    thread_id: str | None = None,
    stage: Stage = "agentic",
    role: Role = "zos_user",
    *,
    approve: ApprovalCallback | None = None,
) -> Answer:
    """The contract. Both front doors (cli.py, mcp_server.py) call this function."""
    return Assistant.default().answer(question, thread_id=thread_id, stage=stage, role=role, approve=approve)
