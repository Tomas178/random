"""The contract is exactly the brief's, and `answer()` reaches the one core."""

from __future__ import annotations

import pytest

from assistant import REFUSAL, ROLE_TIERS, ROLES, STAGES, Answer, Citation, answer
from assistant.core import Assistant, InvalidRequestError, StageNotImplementedError, as_role, as_stage
from assistant.pipelines.base import Query
from assistant.pipelines.planned_pipeline import PlannedPipeline


def test_answer_has_exactly_the_briefs_fields() -> None:
    assert list(Answer.model_fields) == [
        "answer",
        "citations",
        "refused",
        "deeper_role",
        "role",
        "stage",
        "thread_id",
        "tool_calls",
        "trace_id",
    ]
    assert list(Citation.model_fields) == ["document", "page", "section"]


def test_roles_tiers_stages_and_refusal_are_the_briefs() -> None:
    assert ROLE_TIERS == {"zos_user": {1}, "developer_operator": {1, 2}, "system_programmer": {1, 2, 3}}
    assert ROLES == ("zos_user", "developer_operator", "system_programmer")
    assert STAGES == ("baseline", "hybrid", "rerank", "query_translation", "agentic")
    assert REFUSAL == "I could not find this in the z/OS documentation."


def test_answer_reaches_the_default_assistant(stub_assistant: Assistant) -> None:
    result = answer("How do I allocate a new data set?", role="developer_operator", stage="baseline")
    assert isinstance(result, Answer)
    assert (result.role, result.stage, result.refused) == ("developer_operator", "baseline", False)
    assert result.answer.startswith("[stub]")
    assert result.trace_id is None  # tracing is off without Langfuse keys


def test_the_contract_default_stage_is_agentic(stub_assistant: Assistant) -> None:
    assert answer("What is ISPF?").stage == "agentic"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 2001},
        {"question": "q", "role": "administrator"},
        {"question": "q", "stage": "turbo"},
        {"question": "q", "thread_id": "x" * 65},
    ],
)
def test_bad_requests_are_rejected(stub_assistant: Assistant, kwargs: dict) -> None:
    with pytest.raises(InvalidRequestError):
        answer(**kwargs)


def test_role_and_stage_validators() -> None:
    assert as_role("system_programmer") == "system_programmer"
    assert as_stage("rerank") == "rerank"
    with pytest.raises(InvalidRequestError):
        as_role("root")
    with pytest.raises(InvalidRequestError):
        as_stage("final")


def test_a_planned_stage_says_so() -> None:
    pipeline = PlannedPipeline("agentic", "not built in this test")
    with pytest.raises(StageNotImplementedError, match="not built"):
        pipeline.run(Query("q", "zos_user", "agentic"))
