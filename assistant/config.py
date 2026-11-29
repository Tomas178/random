"""Runtime settings: one frozen object, read once from the environment and `.env`."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from assistant.core import Stage, as_stage

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value.strip() == "" else value.strip()


def _env_int(name: str, default: int) -> int:
    return int(_env(name, str(default)))


def _env_float(name: str, default: float) -> float:
    return float(_env(name, str(default)))


def _env_bool(name: str, default: bool) -> bool:
    return _env(name, "1" if default else "0").lower() in {"1", "true", "yes", "on"}


def _env_tuple(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = _env(name, ",".join(default))
    return tuple(part.strip() for part in raw.split(",") if part.strip())


@dataclass(frozen=True)
class Settings:
    """Everything the core needs to know about its environment.

    Defaults follow the brief: `gpt-5-nano` generates, a *different* model judges
    (`gpt-6-luna` while iterating, `gpt-5-mini` for the final table), and
    `BAAI/bge-small-en-v1.5` embeds. Override any value with a `ZOS_*` variable.
    """

    root: Path = PROJECT_ROOT
    # Models
    generator_model: str = "gpt-5-nano"
    judge_model: str = "gpt-6-luna"
    final_judge_model: str = "gpt-5-mini"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # The tokenizer's Hugging Face commit (unchanged since 2024-02-22): pinned, so a changed upstream
    # model can never silently change chunk sizes, and the download is reproducible (bandit B615).
    embedding_model_revision: str = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    reasoning_effort: str = "low"
    # Retrieval and generation
    chunker: str = "docling"  # which Chroma collection the retrievers read
    top_k: int = 5
    exclude_chunk_types: tuple[str, ...] = ()  # e.g. ("boilerplate", "index") after the day-3 measurement
    rrf_k: int = 60  # reciprocal rank fusion constant
    hybrid_depth: int = 40  # candidates per retriever before fusion
    rerank_depth: int = 30  # fused candidates the cross-encoder re-scores
    translation_queries: int = 2  # rewrites added to the original question (query_translation stage)
    max_question_chars: int = 2000
    max_output_tokens: int = 2000
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 2
    # Chunking (bge-small reads at most 512 tokens; leave room for the title and section path)
    chunk_max_tokens: int = 450
    pypdf_window_tokens: int = 450
    pypdf_overlap_tokens: int = 50
    # The agent
    agent_retrieval_stage: Stage = "rerank"  # the retrieval the agent's search_docs uses (best measured)
    agent_max_iterations: int = 3  # retrieve-grade rounds before an honest refusal (the brief's cap)
    agent_history_turns: int = 6  # conversation turns kept for contextualising follow-ups
    # Front doors
    default_stage: Stage = "agentic"
    stub: bool = False  # walking-skeleton answers: no index, no API calls
    zos_release: str = "2.5"

    # Paths -------------------------------------------------------------------------
    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def corpus_extra_dir(self) -> Path:
        return self.root / "corpus_extra"

    @property
    def build_dir(self) -> Path:
        return self.root / "build"

    @property
    def docling_dir(self) -> Path:
        return self.build_dir / "docling"

    @property
    def index_dir(self) -> Path:
        return self.build_dir / "indexes"

    @property
    def report_dir(self) -> Path:
        return self.build_dir / "reports"

    @property
    def chroma_dir(self) -> Path:
        return self.root / "chroma"

    @property
    def results_dir(self) -> Path:
        return self.root / "results"

    @property
    def goldens_path(self) -> Path:
        return self.root / "goldens.jsonl"

    @property
    def thresholds_path(self) -> Path:
        return self.root / "eval_thresholds.yaml"

    @property
    def doc_gaps_path(self) -> Path:
        return self.root / "doc_gaps.jsonl"

    def collection_name(self, chunker: str | None = None) -> str:
        return f"zos_{chunker or self.chunker}"

    # Construction --------------------------------------------------------------------
    @classmethod
    def load(cls, **overrides: Any) -> Settings:
        """Read `.env` (without overriding real environment variables), then `ZOS_*` variables."""
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        values: dict[str, Any] = {
            "generator_model": _env("ZOS_GENERATOR_MODEL", cls.generator_model),
            "judge_model": _env("ZOS_JUDGE_MODEL", cls.judge_model),
            "final_judge_model": _env("ZOS_FINAL_JUDGE_MODEL", cls.final_judge_model),
            "reranker_model": _env("ZOS_RERANKER_MODEL", cls.reranker_model),
            "reasoning_effort": _env("ZOS_REASONING_EFFORT", cls.reasoning_effort),
            "chunker": _env("ZOS_CHUNKER", cls.chunker),
            "top_k": _env_int("ZOS_TOP_K", cls.top_k),
            "exclude_chunk_types": _env_tuple("ZOS_EXCLUDE_CHUNK_TYPES", cls.exclude_chunk_types),
            "rrf_k": _env_int("ZOS_RRF_K", cls.rrf_k),
            "hybrid_depth": _env_int("ZOS_HYBRID_DEPTH", cls.hybrid_depth),
            "rerank_depth": _env_int("ZOS_RERANK_DEPTH", cls.rerank_depth),
            "translation_queries": _env_int("ZOS_TRANSLATION_QUERIES", cls.translation_queries),
            "max_output_tokens": _env_int("ZOS_MAX_OUTPUT_TOKENS", cls.max_output_tokens),
            "llm_timeout_s": _env_float("ZOS_LLM_TIMEOUT_S", cls.llm_timeout_s),
            "llm_max_retries": _env_int("ZOS_LLM_MAX_RETRIES", cls.llm_max_retries),
            "agent_retrieval_stage": as_stage(_env("ZOS_AGENT_RETRIEVAL_STAGE", cls.agent_retrieval_stage)),
            "agent_max_iterations": _env_int("ZOS_AGENT_MAX_ITERATIONS", cls.agent_max_iterations),
            "default_stage": as_stage(_env("ZOS_DEFAULT_STAGE", cls.default_stage)),
            "stub": _env_bool("ZOS_STUB", cls.stub),
        }
        values.update(overrides)
        return cls(**values)

    def with_changes(self, **changes: Any) -> Settings:
        return replace(self, **changes)
