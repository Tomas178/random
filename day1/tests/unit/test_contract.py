"""The contract is exactly the brief's, and `answer()` reaches the one core."""

from __future__ import annotations

import inspect

import pytest

from assistant import REFUSAL, ROLE_TIERS, ROLES, STAGES, Answer, Citation, answer
from assistant.core import Assistant, InvalidRequestError, as_role, as_stage
from assistant.pipelines.base import PipelineResult, Query, StagePipeline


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


def test_answer_has_the_briefs_signature() -> None:
    parameters = inspect.signature(answer).parameters.values()
    assert [(p.name, p.default) for p in parameters] == [
        ("question", inspect.Parameter.empty),
        ("thread_id", None),
        ("stage", "agentic"),
        ("role", "zos_user"),
    ]


def test_the_stub_reports_what_reached_the_core() -> None:
    result = answer("How do I allocate a new data set?", thread_id="t-1", stage="baseline", role="developer_operator")
    assert (result.role, result.stage, result.thread_id, result.refused) == (
        "developer_operator",
        "baseline",
        "t-1",
        False,
    )
    assert result.answer.startswith("[stub]") and "(tiers 1, 2)" in result.answer
    assert result.citations == [] and result.tool_calls == [] and result.trace_id is None


def test_the_defaults_are_the_narrowest_role_and_the_agentic_stage() -> None:
    result = answer("What is ISPF?")
    assert (result.role, result.stage, result.thread_id) == ("zos_user", "agentic", None)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 2001},
        {"question": "q", "role": "administrator"},
        {"question": "q", "stage": "turbo"},
        {"question": "q", "thread_id": ""},
        {"question": "q", "thread_id": "x" * 65},
    ],
)
def test_bad_requests_are_rejected(kwargs: dict) -> None:
    with pytest.raises(InvalidRequestError):
        answer(**kwargs)


def test_role_and_stage_checks_narrow_outside_strings() -> None:
    assert as_role("system_programmer") == "system_programmer"
    assert as_stage("rerank") == "rerank"
    with pytest.raises(InvalidRequestError):
        as_role("root")
    with pytest.raises(InvalidRequestError):
        as_stage("final")


class Refusing(StagePipeline):
    def run(self, query: Query) -> PipelineResult:
        cited = [Citation(document="ref3.pdf", page=2, section="Higher tier")]
        return PipelineResult(
            answer="Sorry, in my own words.", citations=cited, refused=True, deeper_role="system_programmer"
        )


class Answering(StagePipeline):
    def run(self, query: Query) -> PipelineResult:
        return PipelineResult(answer="An answer.", deeper_role="system_programmer")


def test_every_refusal_is_the_exact_string_and_cites_nothing() -> None:
    result = Assistant({"baseline": Refusing()}).answer("q", stage="baseline")
    assert result.refused and result.answer == REFUSAL and result.citations == []
    assert result.deeper_role == "system_programmer"


def test_deeper_role_is_kept_only_on_a_refusal() -> None:
    assert Assistant({"hybrid": Answering()}).answer("q", stage="hybrid").deeper_role is None


def test_a_stage_without_its_own_pipeline_keeps_the_stub() -> None:
    assert Assistant({"baseline": Answering()}).answer("q", stage="rerank").answer.startswith("[stub]")


def test_set_default_swaps_the_core_behind_answer() -> None:
    Assistant.set_default(Assistant({"agentic": Answering()}))
    assert answer("q").answer == "An answer."
