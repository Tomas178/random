"""Retrieval-only page hit@k: free (no LLM), so tune chunking and retrieval on it first.

`python run_stages.py --compare-chunkers` writes results/chunker_comparison.md for ADR 0002.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from assistant.core import Role
from assistant.evaluation.goldens import GoldenCase
from assistant.retrievers.base import Retriever

RETRIEVAL_KINDS = frozenset({"answerable", "identifier", "multi_hop", "follow_up"})


@dataclass
class BenchmarkResult:
    name: str
    cases: int
    hit_at: dict[int, float]
    by_kind: dict[str, float] = field(default_factory=dict)
    mean_pages_per_chunk: float = 0.0


class RetrievalBenchmark:
    """Page hit@k over the goldens that name source pages a role can read.

    Follow-ups are searched with all their turns joined (a crude stand-in for the agent's
    contextualisation), so the comparison measures chunking, not conversation handling.
    """

    def __init__(self, goldens: Sequence[GoldenCase], ks: Sequence[int] = (1, 3, 5)) -> None:
        self.cases = [c for c in goldens if c.kind in RETRIEVAL_KINDS and c.source_pairs()]
        self.ks = tuple(sorted(ks))

    @staticmethod
    def query_for(case: GoldenCase) -> str:
        return " ".join(case.all_turns) if case.kind == "follow_up" else case.final_question

    def evaluate(self, name: str, retriever: Retriever, *, role_override: Role | None = None) -> BenchmarkResult:
        top_k = max(self.ks)
        hits: dict[int, int] = defaultdict(int)
        kind_hits: dict[str, list[bool]] = defaultdict(list)
        pages: list[int] = []
        for case in self.cases:
            retrieved = retriever.retrieve(self.query_for(case), role_override or case.role, top_k)
            pairs = case.source_pairs()
            first_hit = next(
                (rank for rank, chunk in enumerate(retrieved, start=1) if any(chunk.covers(d, p) for d, p in pairs)),
                None,
            )
            for k in self.ks:
                hits[k] += int(first_hit is not None and first_hit <= k)
            kind_hits[case.kind].append(first_hit is not None)
            pages += [chunk.page_end - chunk.page_start + 1 for chunk in retrieved]
        count = max(len(self.cases), 1)
        return BenchmarkResult(
            name=name,
            cases=len(self.cases),
            hit_at={k: hits[k] / count for k in self.ks},
            by_kind={kind: sum(v) / len(v) for kind, v in sorted(kind_hits.items())},
            mean_pages_per_chunk=sum(pages) / len(pages) if pages else 0.0,
        )

    def compare(
        self, retrievers: Mapping[str, Retriever], *, role_override: Role | None = None
    ) -> list[BenchmarkResult]:
        return [self.evaluate(name, retriever, role_override=role_override) for name, retriever in retrievers.items()]

    def markdown(self, results: Sequence[BenchmarkResult], title: str) -> str:
        kinds = sorted({kind for r in results for kind in r.by_kind})
        header = [
            "Retriever",
            "Cases",
            *[f"Hit@{k}" for k in self.ks],
            *[f"Hit@{max(self.ks)} {k}" for k in kinds],
            "Pages per chunk",
        ]
        lines = [
            f"# {title}",
            "",
            f"Generated {datetime.now(UTC).isoformat(timespec='seconds')}; retrieval only, no model calls. "
            "A hit means a top-k chunk covers one of the golden's (document, page) pairs. "
            "Report pages per chunk beside hit@k: bigger chunks cover more pages, so they hit more easily.",
            "",
            "| " + " | ".join(header) + " |",
            "|" + "---|" * len(header),
        ]
        for r in results:
            cells = [
                r.name,
                str(r.cases),
                *[f"{r.hit_at[k]:.0%}" for k in self.ks],
                *[f"{r.by_kind[k]:.0%}" if k in r.by_kind else "-" for k in kinds],
                f"{r.mean_pages_per_chunk:.2f}",
            ]
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines) + "\n"

    def write(self, path: Path, results: Sequence[BenchmarkResult], title: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.markdown(results, title))
        return path
