"""The contract, and the one core both front doors call.

`Stage`, `Role`, `ROLE_TIERS`, `Citation`, `Answer`, the refusal string and the `answer()` signature are
exactly the brief's (docs/brief.md, "The contract"): never change them. Merge this before anyone builds
against it, so every workstream can start in parallel against the same interface.

On day 1 every stage answers through `StubPipeline`, so a question from the console or the MCP Inspector
reaches this core and comes back. A stage gets real answers later by handing `Assistant` its own
`StagePipeline`, without touching `answer()` or either front door.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from typing import TYPE_CHECKING, Literal, Protocol, get_args

from pydantic import BaseModel

if TYPE_CHECKING:
    from assistant.pipelines.base import Query, StagePipeline

Stage = Literal["baseline", "hybrid", "rerank", "query_translation", "agentic"]
Role = Literal["zos_user", "developer_operator", "system_programmer"]

ROLE_TIERS: dict[Role, set[int]] = {
    "zos_user": {1},
    "developer_operator": {1, 2},
    "system_programmer": {1, 2, 3},
}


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


REFUSAL = "I could not find this in the z/OS documentation."  # exact; code writes it, never the model

STAGES: tuple[Stage, ...] = get_args(Stage)
ROLES: tuple[Role, ...] = get_args(Role)

MAX_QUESTION_CHARS = 2000
MAX_THREAD_ID_CHARS = 64


class AnswerFn(Protocol):
    """Anything with `answer()`'s signature: the function itself, `Assistant.answer`, or a test's fake."""

    def __call__(
        self, question: str, thread_id: str | None = None, stage: Stage = "agentic", role: Role = "zos_user"
    ) -> Answer: ...


class AssistantError(Exception):
    """Base class for errors a front door shows the user instead of an answer."""


class InvalidRequestError(AssistantError, ValueError):
    """The question, role, stage or thread id is not acceptable."""


def as_role(value: str) -> Role:
    """Check a role name from outside (console input, MCP, the environment) and narrow its type."""
    if value not in ROLES:
        raise InvalidRequestError(f"Unknown role {value!r}; expected one of {', '.join(ROLES)}.")
    return value


def as_stage(value: str) -> Stage:
    """Check a stage name from outside and narrow its type."""
    if value not in STAGES:
        raise InvalidRequestError(f"Unknown stage {value!r}; expected one of {', '.join(STAGES)}.")
    return value


class Assistant:
    """The core: checks the request, runs the stage's pipeline, and builds the `Answer` itself.

    The pipeline decides the text, citations and refusal; the core stamps the role, stage, thread id
    and trace id, and makes every refusal the exact string with no citations, whatever the stage.
    """

    _default: Assistant | None = None
    _default_lock = threading.Lock()

    def __init__(self, pipelines: Mapping[Stage, StagePipeline] | None = None) -> None:
        from assistant.pipelines.stub_pipeline import StubPipeline  # imported here: the pipelines import this module

        stub = StubPipeline()
        self._pipelines: dict[Stage, StagePipeline] = {stage: stub for stage in STAGES}
        self._pipelines.update(pipelines or {})

    @classmethod
    def default(cls) -> Assistant:
        """The process-wide core behind `answer()`, built on first use."""
        if cls._default is None:
            with cls._default_lock:
                if cls._default is None:
                    cls._default = cls()
        return cls._default

    @classmethod
    def set_default(cls, assistant: Assistant | None) -> None:
        """Swap the core behind `answer()`, for example in a test. `None` rebuilds the default on next use."""
        with cls._default_lock:
            cls._default = assistant

    @staticmethod
    def validate(question: str, thread_id: str | None, stage: str, role: str) -> Query:
        """Reject what no stage could answer, before any pipeline runs."""
        from assistant.pipelines.base import Query

        question = question.strip()
        if not question:
            raise InvalidRequestError("The question is empty.")
        if len(question) > MAX_QUESTION_CHARS:
            raise InvalidRequestError(f"The question is longer than {MAX_QUESTION_CHARS} characters.")
        if thread_id is not None and not 0 < len(thread_id) <= MAX_THREAD_ID_CHARS:
            raise InvalidRequestError(f"thread_id must be 1-{MAX_THREAD_ID_CHARS} characters.")
        return Query(question=question, role=as_role(role), stage=as_stage(stage), thread_id=thread_id)

    def answer(
        self,
        question: str,
        thread_id: str | None = None,
        stage: Stage = "agentic",
        role: Role = "zos_user",
    ) -> Answer:
        query = self.validate(question, thread_id, stage, role)
        result = self._pipelines[query.stage].run(query)
        return Answer(
            answer=REFUSAL if result.refused else result.answer,
            citations=[] if result.refused else result.citations,
            refused=result.refused,
            deeper_role=result.deeper_role if result.refused else None,
            role=query.role,
            stage=query.stage,
            thread_id=query.thread_id,
            tool_calls=result.tool_calls,
            trace_id=None,  # Langfuse is wired on day 2
        )


def answer(
    question: str,
    thread_id: str | None = None,
    stage: Stage = "agentic",
    role: Role = "zos_user",
) -> Answer:
    """The contract. Both front doors (cli.py, mcp_server.py) call this function."""
    return Assistant.default().answer(question, thread_id=thread_id, stage=stage, role=role)
