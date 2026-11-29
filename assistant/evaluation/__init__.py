"""Evaluation: goldens, mechanical checks, the LLM judge, results and the staged table.

The judge module imports DeepEval, so it is not imported here; use
`from assistant.evaluation.judge import ResponsesJudge, TriadEvaluator` when judging.
"""

from assistant.evaluation.benchmark import BenchmarkResult, RetrievalBenchmark
from assistant.evaluation.checks import CheckResults, MechanicalChecks
from assistant.evaluation.goldens import GoldenCase, GoldenFileError, GoldenSet, ValidationIssue
from assistant.evaluation.results import ResultRecord, ResultWriter, StagedTable, Thresholds
from assistant.evaluation.runner import CaseRun, SabotagedRetriever, StageRunner

__all__ = [
    "BenchmarkResult",
    "CaseRun",
    "CheckResults",
    "GoldenCase",
    "GoldenFileError",
    "GoldenSet",
    "MechanicalChecks",
    "ResultRecord",
    "ResultWriter",
    "RetrievalBenchmark",
    "SabotagedRetriever",
    "StageRunner",
    "StagedTable",
    "Thresholds",
    "ValidationIssue",
]
