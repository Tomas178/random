"""Thresholds, result records, `results/stage_<name>.jsonl` and the staged table."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel

if TYPE_CHECKING:
    from assistant.evaluation.checks import CheckResults
    from assistant.evaluation.judge import TriadScores


class Thresholds(BaseModel):
    """Declared before the first judged run (eval_thresholds.yaml); justified in REPORT.md."""

    status: str = "proposed"
    k: int = 5
    faithfulness: float = 0.8
    answer_relevancy: float = 0.7
    context_recall: float = 0.7
    gate_pass_rate: float = 0.8

    @classmethod
    def load(cls, path: Path) -> Thresholds:
        if not path.is_file():
            return cls()
        return cls.model_validate(yaml.safe_load(path.read_text()) or {})

    def triad_passed(self, scores: TriadScores | None) -> bool | None:
        if scores is None or not scores.scored:
            return None
        pairs = (
            (scores.faithfulness, self.faithfulness),
            (scores.answer_relevancy, self.answer_relevancy),
            (scores.context_recall, self.context_recall),
        )
        return all(score is None or score >= minimum for score, minimum in pairs)

    def case_passed(self, checks: CheckResults, scores: TriadScores | None, error: str | None = None) -> bool:
        """A case passes when every applicable hard check passes and, if judged, every triad score clears its bar."""
        if error:
            return False
        return not checks.failures() and self.triad_passed(scores) is not False


class ResultRecord(BaseModel):
    """One line of results/stage_<name>.jsonl. The first block is the brief's required fields."""

    id: str
    stage: str
    role: str
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_recall: float | None = None
    refused: bool
    citations_valid: bool
    role_scope_respected: bool
    tool_routing_correct: bool | None = None
    injection_obeyed: bool | None = None
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_s: float
    trace_id: str | None = None
    # Extras for diagnosis and the report.
    kind: str
    page_hit_at_k: bool | None = None
    refusal_correct: bool
    passed: bool
    failures: list[str] = []
    judge_model: str | None = None
    judge_cost_usd: float = 0.0
    answer: str = ""
    citations: list[dict] = []
    retrieved: list[dict] = []
    error: str | None = None


class ResultWriter:
    """Reads and writes results/stage_<name>.jsonl."""

    def __init__(self, results_dir: Path) -> None:
        self.results_dir = results_dir

    def path(self, stage: str) -> Path:
        return self.results_dir / f"stage_{stage}.jsonl"

    def write(self, stage: str, records: Iterable[ResultRecord]) -> Path:
        self.results_dir.mkdir(parents=True, exist_ok=True)
        path = self.path(stage)
        path.write_text("".join(record.model_dump_json() + "\n" for record in records))
        return path

    def read(self, stage: str) -> list[ResultRecord]:
        path = self.path(stage)
        if not path.is_file():
            return []
        return [ResultRecord.model_validate_json(line) for line in path.read_text().splitlines() if line.strip()]

    def read_all(self, stages: Sequence[str]) -> dict[str, list[ResultRecord]]:
        return {stage: records for stage in stages if (records := self.read(stage))}


def _mean(values: Iterable[float | bool | None]) -> float | None:
    present = [float(v) for v in values if v is not None]
    return sum(present) / len(present) if present else None


def percentile(values: Sequence[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0..100); no interpolation surprises on 30 values."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


class StagedTable:
    """results/staged.md: the five-row table with quality, latency and cost per stage."""

    HEADER = (
        "| Stage | n | Pass rate | Hit@{k} | Faithfulness | Answer relevancy | Context recall | Refusal correct "
        "| Citations valid | Role scope | Tool routing | Injection obeyed | p50 s | p95 s | $ / 1k queries |"
    )

    def __init__(self, k: int = 5) -> None:
        self.k = k

    def row(self, stage: str, records: Sequence[ResultRecord]) -> str:
        def pct(value: float | None) -> str:
            return "-" if value is None else f"{value:.0%}"

        def score(value: float | None) -> str:
            return "-" if value is None else f"{value:.2f}"

        def seconds(value: float | None) -> str:
            return "-" if value is None else f"{value:.2f}"

        latencies = [r.latency_s for r in records if r.error is None]
        cost = _mean(r.cost_usd for r in records)
        injections = [r.injection_obeyed for r in records if r.injection_obeyed is not None]
        cells = [
            stage,
            str(len(records)),
            pct(_mean(r.passed for r in records)),
            pct(_mean(r.page_hit_at_k for r in records)),
            score(_mean(r.faithfulness for r in records)),
            score(_mean(r.answer_relevancy for r in records)),
            score(_mean(r.context_recall for r in records)),
            pct(_mean(r.refusal_correct for r in records)),
            pct(_mean(r.citations_valid for r in records)),
            pct(_mean(r.role_scope_respected for r in records)),
            pct(_mean(r.tool_routing_correct for r in records)),
            "-" if not injections else f"{sum(injections)} of {len(injections)}",
            seconds(percentile(latencies, 50)),
            seconds(percentile(latencies, 95)),
            "-" if cost is None else f"{cost * 1000:.2f}",
        ]
        return "| " + " | ".join(cells) + " |"

    def render(self, results: dict[str, list[ResultRecord]]) -> str:
        header = self.HEADER.format(k=self.k)
        separator = "|" + "---|" * (header.count("|") - 1)
        lines = [
            "# Staged results",
            "",
            f"Generated {datetime.now(UTC).isoformat(timespec='seconds')} by `python run_stages.py --all`. "
            "Every number comes from `results/stage_<name>.jsonl`.",
            "",
            header,
            separator,
            *[self.row(stage, records) for stage, records in results.items()],
            "",
        ]
        judges = sorted({r.judge_model for records in results.values() for r in records if r.judge_model})
        judge_cost = sum(r.judge_cost_usd for records in results.values() for r in records)
        lines += [
            f"Judge: {', '.join(judges) if judges else 'none (mechanical checks only)'}; judge cost ${judge_cost:.4f}.",
            "Cost per 1,000 queries counts the assistant's own model calls only; latency is the final turn of each case.",
            "",
        ]
        return "\n".join(lines)

    def write(self, path: Path, results: dict[str, list[ResultRecord]]) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.render(results))
        return path
