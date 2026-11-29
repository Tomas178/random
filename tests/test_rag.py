"""The eval gate (brief: tests/test_rag.py): the suite fails below the declared pass rate.

Every golden runs through the core once (one module-scoped run). Then:

* `test_mechanical_gate`: page hit@k, exact refusals, citations, role scope, tool routing and
  the planted injection: no judge, a cent or two of generation.
* `test_judged_gate` (marked `judged`): adds DeepEval's faithfulness, answer relevancy and
  context recall, scored by a judge that differs from the generator.

Environment:
    EVAL_STAGE=agentic|baseline|...   the stage to gate (default: ZOS_DEFAULT_STAGE)
    EVAL_JUDGE=luna|mini|none         gpt-6-luna while iterating, gpt-5-mini for the final table
    EVAL_SABOTAGE=empty_context       retrieve nothing: proves the gate goes red (save that output)
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from assistant.config import Settings
from assistant.core import Assistant, as_stage
from assistant.corpus.manifest import Corpus
from assistant.evaluation.checks import MechanicalChecks
from assistant.evaluation.goldens import GoldenSet
from assistant.evaluation.results import Thresholds
from assistant.evaluation.runner import CaseRun, SabotagedRetriever, StageRunner
from assistant.llm.gateway import LLMGateway
from assistant.observability.tracing import Tracer
from assistant.pipelines.factory import PipelineFactory

pytestmark = [pytest.mark.api, pytest.mark.integration]


@dataclass
class GateRun:
    runner: StageRunner
    runs: list[CaseRun]
    thresholds: Thresholds
    settings: Settings
    assistant: Assistant


@pytest.fixture(scope="module")
def gate() -> Iterator[GateRun]:
    settings = Settings.load()
    goldens = GoldenSet.load(settings.goldens_path)
    if not goldens:
        pytest.skip("goldens.jsonl is empty: the team writes the goldens first (docs/goldens-guide.md)")
    thresholds = Thresholds.load(settings.thresholds_path)
    tracer = Tracer()
    sabotage = os.environ.get("EVAL_SABOTAGE") == "empty_context"
    pipelines = PipelineFactory(settings, tracer, retriever=SabotagedRetriever() if sabotage else None)
    assistant = Assistant(settings, pipelines=pipelines, tracer=tracer)
    runner = StageRunner(assistant, MechanicalChecks(Corpus.load(settings.data_dir), k=thresholds.k), thresholds)
    stage = as_stage(os.environ.get("EVAL_STAGE", settings.default_stage))
    try:
        yield GateRun(runner, runner.run_stage(goldens.cases, stage, judge=False), thresholds, settings, assistant)
    finally:
        tracer.flush()


def verdict(gate: GateRun) -> tuple[float, str]:
    passed = [gate.runner.passed(run) for run in gate.runs]
    rate = sum(passed) / len(passed)
    failures = "\n".join(
        f"  {run.case.id} ({run.case.kind}): {run.error or ', '.join(gate.runner.record(run).failures) or 'triad below threshold'}"
        for run, ok in zip(gate.runs, passed, strict=True)
        if not ok
    )
    return rate, f"pass rate {rate:.0%} is below the declared gate {gate.thresholds.gate_pass_rate:.0%}:\n{failures}"


def test_mechanical_gate(gate: GateRun) -> None:
    rate, message = verdict(gate)
    assert rate >= gate.thresholds.gate_pass_rate, message


@pytest.mark.judged
def test_judged_gate(gate: GateRun) -> None:
    choice = os.environ.get("EVAL_JUDGE", "luna")
    if choice == "none":
        pytest.skip("EVAL_JUDGE=none")
    from assistant.evaluation.judge import ResponsesJudge, TriadEvaluator

    model = gate.settings.judge_model if choice == "luna" else gate.settings.final_judge_model
    judge = ResponsesJudge(LLMGateway(gate.settings, gate.assistant.tracer), model, gate.settings.generator_model)
    gate.runner.triad = TriadEvaluator(judge, gate.thresholds)
    for run in gate.runs:
        gate.runner.judge(run)
    rate, message = verdict(gate)
    assert rate >= gate.thresholds.gate_pass_rate, message
