"""`python run_stages.py`: run the goldens through a stage and write results/.

    python run_stages.py --stage baseline                 # mechanical checks only (about $0.02)
    python run_stages.py --stage baseline --judge luna    # + the triad, gpt-6-luna judging (about $0.07)
    python run_stages.py --all --judge mini               # the final five-row table, once, on day 4
    python run_stages.py --compare-chunkers               # retrieval-only hit@k, free (ADR 0002)
    python run_stages.py --stage baseline --role-override system_programmer --ids G01 G02

Writes results/stage_<name>.jsonl (one record per golden); --all also writes results/staged.md.
Only one team member runs judged runs (see TEAM_PROCESS.md); every record carries its cost.
"""

from __future__ import annotations

import argparse
import sys
from typing import TYPE_CHECKING

from assistant.config import Settings
from assistant.core import ROLES, STAGES, Assistant, StageNotImplementedError
from assistant.corpus.manifest import Corpus
from assistant.evaluation import (
    GoldenFileError,
    GoldenSet,
    MechanicalChecks,
    ResultWriter,
    RetrievalBenchmark,
    SabotagedRetriever,
    StagedTable,
    StageRunner,
    Thresholds,
)
from assistant.llm.gateway import LLMGateway
from assistant.llm.usage import UsageMeter
from assistant.observability.tracing import Tracer
from assistant.pipelines.factory import PipelineFactory

if TYPE_CHECKING:
    from assistant.evaluation.judge import TriadEvaluator  # imports DeepEval: only load it when judging


def build_assistant(settings: Settings, sabotage: bool) -> Assistant:
    tracer = Tracer()
    pipelines = PipelineFactory(settings, tracer, retriever=SabotagedRetriever() if sabotage else None)
    return Assistant(settings, pipelines=pipelines, tracer=tracer)


def build_triad(choice: str, settings: Settings, assistant: Assistant, thresholds: Thresholds) -> TriadEvaluator | None:
    if choice == "none":
        return None
    from assistant.evaluation.judge import ResponsesJudge, TriadEvaluator

    model = settings.judge_model if choice == "luna" else settings.final_judge_model
    judge = ResponsesJudge(
        LLMGateway(settings, assistant.tracer), model=model, generator_model=settings.generator_model
    )
    return TriadEvaluator(judge, thresholds)


def compare_chunkers(settings: Settings, goldens: GoldenSet, role_override: str | None) -> int:
    from assistant.retrievers.base import Retriever
    from assistant.retrievers.bm25 import Bm25Index, Bm25Retriever
    from assistant.retrievers.dense_retriever import DenseRetriever
    from assistant.store.chunk_store import ChunkStore

    retrievers: dict[str, Retriever] = {}
    for chunker in ("docling", "pypdf"):
        store = ChunkStore(settings, chunker=chunker)
        if not store.exists():
            print(f"skip {chunker}: no collection (run python -m assistant.ingest --chunker {chunker})")
            continue
        retrievers[f"{chunker} dense"] = DenseRetriever(store, settings.exclude_chunk_types)
        index_path = Bm25Index.path_for(settings, chunker)
        if index_path.is_file():
            retrievers[f"{chunker} bm25"] = Bm25Retriever(
                store, Bm25Index.load(index_path), settings.exclude_chunk_types
            )
    if not retrievers:
        print("No index to compare: run python -m assistant.ingest first.", file=sys.stderr)
        return 2
    benchmark = RetrievalBenchmark(goldens.cases, ks=(1, 3, 5))
    if not benchmark.cases:
        print("No goldens with source pages yet: write goldens.jsonl first (docs/goldens-guide.md).", file=sys.stderr)
        return 2
    results = benchmark.compare(retrievers, role_override=role_override)  # type: ignore[arg-type]
    title = "Chunker comparison" + (f" (role override: {role_override})" if role_override else "")
    path = benchmark.write(settings.results_dir / "chunker_comparison.md", results, title)
    print(benchmark.markdown(results, title))
    print(f"wrote {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    settings = Settings.load()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", choices=STAGES, default=settings.default_stage)
    parser.add_argument("--all", action="store_true", help="every implemented stage, then results/staged.md")
    parser.add_argument("--judge", choices=("none", "luna", "mini"), default="none")
    parser.add_argument("--limit", type=int, help="first N goldens only (smoke runs)")
    parser.add_argument("--ids", nargs="+", help="only these golden ids")
    parser.add_argument(
        "--role-override", choices=ROLES, help="ask every golden under this role (role-scoping measurement)"
    )
    parser.add_argument(
        "--compare-chunkers", action="store_true", help="retrieval-only hit@k for each chunker, no API calls"
    )
    parser.add_argument("--sabotage", action="store_true", help="retrieve nothing: proves the gate can fail")
    args = parser.parse_args(argv)

    corpus = Corpus.load(settings.data_dir)
    try:
        goldens = GoldenSet.load(settings.goldens_path)
    except GoldenFileError as exc:
        print(exc, file=sys.stderr)
        return 2
    if not goldens:
        print("goldens.jsonl is empty: the team writes the goldens first (docs/goldens-guide.md).", file=sys.stderr)
        return 2
    errors = [issue for issue in goldens.validate(corpus, check_evidence=False) if issue.severity == "error"]
    if errors:
        print(
            "Fix the goldens first (python scripts/validate_goldens.py):",
            *map(str, errors),
            sep="\n  ",
            file=sys.stderr,
        )
        return 2
    if args.compare_chunkers:
        return compare_chunkers(settings, goldens, args.role_override)

    thresholds = Thresholds.load(settings.thresholds_path)
    assistant = build_assistant(settings, args.sabotage)
    triad = build_triad(args.judge, settings, assistant, thresholds)
    runner = StageRunner(
        assistant, MechanicalChecks(corpus, k=thresholds.k), thresholds, triad=triad, role_override=args.role_override
    )
    cases = goldens.select(ids=args.ids, limit=args.limit)
    stages = assistant.pipelines.implemented() if args.all else [args.stage]
    writer = ResultWriter(settings.results_dir)
    spend = UsageMeter()
    try:
        with spend.activate():
            for stage in stages:
                runs = runner.run_stage(cases, stage, judge=triad is not None)
                records = [runner.record(run) for run in runs]
                path = writer.write(stage, records)
                passed = sum(r.passed for r in records)
                print(f"{stage}: {passed}/{len(records)} passed (gate {thresholds.gate_pass_rate:.0%}) -> {path}")
    except StageNotImplementedError as exc:
        print(exc, file=sys.stderr)
        return 2
    finally:
        assistant.tracer.flush()
    if args.all:
        table = StagedTable(k=thresholds.k).write(settings.results_dir / "staged.md", writer.read_all(STAGES))
        print(f"wrote {table}")
    print(f"spend this run: ${spend.total.cost_usd:.4f} over {spend.total.calls} model calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
