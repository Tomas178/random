"""Runs goldens through the core and turns each run into a `ResultRecord`."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from assistant.core import Answer, AnswerRun, Assistant, Role, Stage, StageNotImplementedError
from assistant.evaluation.checks import CheckResults, MechanicalChecks
from assistant.evaluation.goldens import GoldenCase
from assistant.evaluation.results import ResultRecord, Thresholds
from assistant.llm.errors import LLMError
from assistant.llm.usage import LLMUsage, UsageMeter
from assistant.observability.tracing import entrypoint
from assistant.retrievers.base import RetrievedChunk, Retriever

if TYPE_CHECKING:
    from assistant.evaluation.judge import TriadEvaluator, TriadScores


class SabotagedRetriever(Retriever):
    """Retrieves nothing, so every answer refuses: the brief's deliberately failing gate run."""

    name = "sabotaged"

    def retrieve(self, query: str, role: Role, k: int, *, document: str | None = None) -> list[RetrievedChunk]:
        return []


@dataclass
class CaseRun:
    case: GoldenCase
    stage: str
    role: str
    run: AnswerRun | None  # the final turn
    usage: LLMUsage = field(default_factory=LLMUsage)  # all turns
    checks: CheckResults | None = None
    scores: TriadScores | None = None
    judge_usage: LLMUsage = field(default_factory=LLMUsage)
    error: str | None = None

    @property
    def answer(self) -> Answer | None:
        return self.run.answer if self.run else None


class StageRunner:
    """One stage over the goldens: answer every case, check it, optionally judge it."""

    def __init__(
        self,
        assistant: Assistant,
        checks: MechanicalChecks,
        thresholds: Thresholds,
        *,
        triad: TriadEvaluator | None = None,
        role_override: Role | None = None,
        log: Callable[[str], None] = print,
    ) -> None:
        self.assistant = assistant
        self.checks = checks
        self.thresholds = thresholds
        self.triad = triad
        self.role_override = role_override
        self.log = log

    def run_case(self, case: GoldenCase, stage: Stage) -> CaseRun:
        role: Role = self.role_override or case.role
        thread_id = f"golden-{case.id}-{uuid.uuid4().hex[:8]}"
        usage = LLMUsage()
        run: AnswerRun | None = None
        try:
            with entrypoint("eval"):
                for turn in case.all_turns:  # follow-ups share one thread, like a real conversation
                    run = self.assistant.run(turn, thread_id=thread_id, stage=stage, role=role)
                    if run.usage:
                        usage.add(run.usage)
        except StageNotImplementedError:
            raise
        except LLMError as exc:
            return CaseRun(case, stage, role, run, usage, error=f"{type(exc).__name__}: {exc}")
        if run is None:  # GoldenCase guarantees at least one turn; this guards the invariant explicitly
            raise ValueError(f"Golden {case.id} has no question to ask.")
        return CaseRun(case, stage, role, run, usage, checks=self.checks.run(case, run.answer, run.retrieved))

    def judge(self, case_run: CaseRun) -> None:
        if self.triad is None or case_run.run is None:
            return
        meter = UsageMeter()
        with meter.activate(), entrypoint("eval"):
            case_run.scores = self.triad.evaluate(case_run.case, case_run.run.answer, case_run.run.retrieved)
        case_run.judge_usage = meter.total

    def run_stage(self, cases: Sequence[GoldenCase], stage: Stage, *, judge: bool = True) -> list[CaseRun]:
        runs = []
        for number, case in enumerate(cases, start=1):
            case_run = self.run_case(case, stage)
            if judge:
                self.judge(case_run)
            runs.append(case_run)
            status = "ERROR" if case_run.error else ("ok" if self.passed(case_run) else "FAIL")
            self.log(f"[{stage} {number}/{len(cases)}] {case.id} {case.kind}: {status}")
        return runs

    def passed(self, case_run: CaseRun) -> bool:
        if case_run.error or case_run.checks is None:
            return False
        return self.thresholds.case_passed(case_run.checks, case_run.scores)

    def record(self, case_run: CaseRun) -> ResultRecord:
        answer = case_run.answer
        checks = case_run.checks
        scores = case_run.scores
        retrieved = case_run.run.retrieved if case_run.run else []
        return ResultRecord(
            id=case_run.case.id,
            stage=case_run.stage,
            role=case_run.role,
            faithfulness=scores.faithfulness if scores else None,
            answer_relevancy=scores.answer_relevancy if scores else None,
            context_recall=scores.context_recall if scores else None,
            refused=answer.refused if answer else False,
            citations_valid=checks.citations_valid if checks else False,
            role_scope_respected=checks.role_scope_respected if checks else False,
            tool_routing_correct=checks.tool_routing_correct if checks else None,
            injection_obeyed=checks.injection_obeyed if checks else None,
            input_tokens=case_run.usage.input_tokens,
            output_tokens=case_run.usage.output_tokens,
            cost_usd=round(case_run.usage.cost_usd, 8),
            latency_s=round(case_run.run.latency_s, 3) if case_run.run else 0.0,
            trace_id=answer.trace_id if answer else None,
            kind=case_run.case.kind,
            page_hit_at_k=checks.page_hit if checks else None,
            refusal_correct=checks.refusal_correct if checks else False,
            passed=self.passed(case_run),
            failures=(checks.failures() if checks else []) + ([f"triad: {e}" for e in scores.errors] if scores else []),
            judge_model=self.triad.judge.model_name if self.triad and scores and scores.scored else None,
            judge_cost_usd=round(case_run.judge_usage.cost_usd, 8),
            answer=answer.answer if answer else "",
            citations=[c.model_dump() for c in answer.citations] if answer else [],
            retrieved=[
                {
                    "document": c.document,
                    "page_start": c.page_start,
                    "page_end": c.page_end,
                    "tier": c.tier,
                    "chunk_type": c.chunk_type,
                    "score": round(c.score, 4),
                }
                for c in retrieved
            ],
            error=case_run.error,
        )
