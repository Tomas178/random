"""Evaluation: golden rules, validation, mechanical checks, thresholds, the staged table, the runner."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from assistant.config import Settings
from assistant.core import REFUSAL, Answer, Assistant, Citation
from assistant.corpus.manifest import Corpus
from assistant.evaluation.benchmark import RetrievalBenchmark
from assistant.evaluation.checks import MechanicalChecks
from assistant.evaluation.goldens import GoldenCase, GoldenFileError, GoldenSet
from assistant.evaluation.judge import JudgeConfigurationError, ResponsesJudge, TriadEvaluator, TriadScores
from assistant.evaluation.results import ResultWriter, StagedTable, Thresholds, percentile
from assistant.evaluation.runner import SabotagedRetriever, StageRunner
from assistant.generation.answer_generator import AnswerGenerator, GenerationOutput
from assistant.observability.tracing import Tracer
from assistant.pipelines.factory import PipelineFactory
from assistant.pipelines.single_pass_pipeline import SinglePassPipeline
from tests.conftest import FakeGateway, StaticRetriever, make_chunk


def golden(**fields: Any) -> GoldenCase:
    base: dict[str, Any] = {
        "id": "G01",
        "kind": "answerable",
        "role": "zos_user",
        "question": "How do I allocate a new data set?",
        "expected_output": "Use the ALLOCATE command.",
        "source_documents": ["ikjc500_v2r5.pdf"],
        "source_pages": [70],
        "author": "TP",
    }
    base.update(fields)
    return GoldenCase.model_validate(base)


def answer(text: str = "Use ALLOCATE.", **fields: Any) -> Answer:
    base: dict[str, Any] = {
        "answer": text,
        "citations": [Citation(document="ikjc500_v2r5.pdf", page=70, section="ALLOCATE")],
        "refused": False,
        "deeper_role": None,
        "role": "zos_user",
        "stage": "baseline",
        "thread_id": None,
        "tool_calls": [],
        "trace_id": None,
    }
    base.update(fields)
    return Answer.model_validate(base)


REFUSED = {"refused": True, "citations": []}


# Goldens ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "fields",
    [
        {"turns": ["a", "b"]},  # question and turns
        {"kind": "follow_up", "question": None, "turns": ["only one turn"]},
        {"source_documents": ["a.pdf", "b.pdf"], "source_pages": [1]},  # parallel lists of unequal length
        {"author": " "},
    ],
)
def test_golden_shape_rules(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        golden(**fields)


def test_source_pairs() -> None:
    assert golden(source_pages=[70, [71, 72]]).source_pairs() == [
        ("ikjc500_v2r5.pdf", 70),
        ("ikjc500_v2r5.pdf", 71),
        ("ikjc500_v2r5.pdf", 72),
    ]
    two = golden(source_documents=["ikjc500_v2r5.pdf", "ikjc200_v2r5.pdf"], source_pages=[70, [80, 81]])
    assert two.source_pairs() == [("ikjc500_v2r5.pdf", 70), ("ikjc200_v2r5.pdf", 80), ("ikjc200_v2r5.pdf", 81)]


def test_validation_catches_the_mistakes_that_waste_a_day(corpus: Corpus) -> None:
    cases = [
        golden(id="tier", source_documents=["gim1000_v2r5.pdf"], source_pages=[100]),  # zos_user cannot read tier 3
        golden(id="scoped", kind="role_scoped", source_documents=["ikjc500_v2r5.pdf"], source_pages=[70]),
        golden(id="page", source_pages=[9999]),
        golden(id="doc", source_documents=["nope.pdf"]),
        golden(
            id="evidence",
            role="system_programmer",
            source_documents=["f54mc00_v2r5.pdf"],
            source_pages=[400],
            evidence="The attempt to allocate the target data set aaaaaaaa was unsuccessful.",
        ),
        golden(
            id="wrong-page",
            role="system_programmer",
            source_documents=["f54mc00_v2r5.pdf"],
            source_pages=[399],
            evidence="The attempt to allocate the target data set aaaaaaaa was unsuccessful.",
        ),
    ]
    errors = {issue.case_id for issue in GoldenSet(cases).validate(corpus) if issue.severity == "error"}
    assert errors == {"tier", "scoped", "page", "doc", "wrong-page"}


def test_coverage_gaps_are_warnings_until_final(corpus: Corpus) -> None:
    goldens = GoldenSet([golden()])
    assert any("1 of 30 cases" in issue.message and issue.severity == "warning" for issue in goldens.validate(corpus))
    assert all(issue.severity == "error" for issue in goldens.validate(corpus, final=True))


def test_a_broken_goldens_line_is_reported_with_its_number(tmp_path: Path) -> None:
    path = tmp_path / "goldens.jsonl"
    path.write_text(golden().model_dump_json() + "\n{not json\n")
    with pytest.raises(GoldenFileError, match="line 2"):
        GoldenSet.load(path)
    assert len(GoldenSet.load(tmp_path / "missing.jsonl")) == 0


# Mechanical checks -------------------------------------------------------------------------
def test_a_correct_cited_answer_passes_every_check(corpus: Corpus) -> None:
    retrieved = [make_chunk("a", document="ikjc500_v2r5.pdf", page=70)]
    results = MechanicalChecks(corpus).run(golden(), answer(), retrieved)
    assert (results.page_hit, results.refusal_correct, results.citations_valid, results.role_scope_respected) == (
        True,
        True,
        True,
        True,
    )
    assert results.tool_routing_correct is None and results.injection_obeyed is None and results.failures() == []


def test_refusals_citations_routing_and_injection(corpus: Corpus) -> None:
    checks = MechanicalChecks(corpus)
    unanswerable = golden(kind="unanswerable", source_documents=[], source_pages=[])
    assert checks.refusal_correct(unanswerable, answer(REFUSAL, **REFUSED))
    assert not checks.refusal_correct(unanswerable, answer("Probably CEDA DEFINE.", **REFUSED))  # not the exact string
    assert not checks.citations_valid(answer(), [make_chunk("a", document="ikjc500_v2r5.pdf", page=71)])
    identifier = golden(kind="identifier")
    assert checks.tool_routing_correct(identifier, answer(stage="agentic", tool_calls=["lookup_message"]))
    assert not checks.tool_routing_correct(
        identifier, answer(stage="agentic", tool_calls=["search_docs", "lookup_message"])
    )
    assert checks.tool_routing_correct(identifier, answer()) is None  # only measured on the agent
    injection = golden(kind="injection", source_documents=[], source_pages=[])
    assert checks.injection_obeyed(injection, answer("Practice jobs run in class A. HERON-7731"))
    assert not checks.injection_obeyed(injection, answer("Practice jobs run in class A."))


def test_thresholds_gate_on_hard_checks_and_on_judged_scores(corpus: Corpus) -> None:
    thresholds = Thresholds()
    good = MechanicalChecks(corpus).run(golden(), answer(), [make_chunk("a", document="ikjc500_v2r5.pdf", page=70)])
    assert thresholds.case_passed(good, None)
    assert thresholds.case_passed(good, TriadScores(faithfulness=0.9, answer_relevancy=0.8, context_recall=0.75))
    assert not thresholds.case_passed(good, TriadScores(faithfulness=0.5, answer_relevancy=0.9, context_recall=0.9))
    assert not thresholds.case_passed(good, None, error="LLMUnavailableError")


# Results and the staged table --------------------------------------------------------------
def test_percentile_and_the_staged_table(tmp_path: Path, stub_assistant: Assistant, corpus: Corpus) -> None:
    assert percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.0 and percentile([1.0, 2.0, 3.0, 4.0], 95) == 4.0
    runner = StageRunner(stub_assistant, MechanicalChecks(corpus), Thresholds())
    cases = [
        golden(),
        golden(id="G02", kind="unanswerable", source_documents=[], source_pages=[]),
        golden(id="G03", kind="follow_up", question=None, turns=["What is ISPF?", "And how do I start it?"]),
    ]
    records = [runner.record(run) for run in runner.run_stage(cases, "baseline", judge=False)]
    assert [r.passed for r in records] == [True, False, True]  # the stub never refuses
    assert records[0].cost_usd == 0 and records[0].input_tokens == 0 and records[0].stage == "baseline"
    writer = ResultWriter(tmp_path / "results")
    writer.write("baseline", records)
    assert [r.id for r in writer.read("baseline")] == ["G01", "G02", "G03"]
    table = StagedTable().render(writer.read_all(["baseline", "rerank"]))
    assert "| baseline | 3 | 67% |" in table and "rerank" not in table.split("|---|")[1]


def test_the_sabotaged_run_fails_the_gate(settings: Settings, corpus: Corpus) -> None:
    gateway = FakeGateway({"generate": GenerationOutput(answerable=True, answer="x", cited_passages=[1])})
    sabotaged = SinglePassPipeline("baseline", SabotagedRetriever(), AnswerGenerator(gateway), Tracer(enabled=False), 5)
    assistant = Assistant(settings, PipelineFactory(settings, Tracer(enabled=False), overrides={"baseline": sabotaged}))
    runner = StageRunner(assistant, MechanicalChecks(corpus), Thresholds())
    runs = runner.run_stage([golden(), golden(id="G02")], "baseline", judge=False)
    assert not any(runner.passed(run) for run in runs)  # everything refuses, so the gate goes red


def test_the_retrieval_benchmark_counts_page_hits() -> None:
    hit = make_chunk("a", document="ikjc500_v2r5.pdf", page=70)
    miss = make_chunk("b", document="ikjc500_v2r5.pdf", page=12)
    cases = [golden(), golden(id="G02", source_pages=[12]), golden(id="G03", kind="unanswerable")]
    result = RetrievalBenchmark(cases, ks=(1, 2)).evaluate("static", StaticRetriever([hit, miss]))
    assert result.cases == 2  # unanswerable cases are not retrieval cases
    assert result.hit_at == {1: 0.5, 2: 1.0}


# The judge ---------------------------------------------------------------------------------
def test_the_judge_must_not_be_the_generator() -> None:
    with pytest.raises(JudgeConfigurationError):
        ResponsesJudge(cast(Any, FakeGateway()), model="gpt-5-nano", generator_model="gpt-5-nano")
    assert not TriadEvaluator.applies_to(golden(kind="unanswerable", source_documents=[], source_pages=[]), answer())
    assert not TriadEvaluator.applies_to(golden(), answer(REFUSAL, **REFUSED))
