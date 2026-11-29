"""The single-pass stages (baseline, hybrid, rerank, query_translation): retrieve, then one grounded
generation. They differ only in their retriever.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import Stage
from assistant.pipelines.base import PipelineResult, StagePipeline

if TYPE_CHECKING:
    from assistant.generation.answer_generator import AnswerGenerator
    from assistant.observability.tracing import Tracer
    from assistant.pipelines.base import Query
    from assistant.retrievers.base import Retriever


class SinglePassPipeline(StagePipeline):
    """Retrieve top-k inside the role's tiers, then one grounded generation."""

    def __init__(self, stage: Stage, retriever: Retriever, generator: AnswerGenerator, tracer: Tracer, k: int) -> None:
        self.stage = stage
        self.retriever = retriever
        self.generator = generator
        self.tracer = tracer
        self.k = k

    def run(self, query: Query) -> PipelineResult:
        with self.tracer.span(
            "retrieve",
            input={"query": query.question, "role": query.role, "k": self.k},
            metadata={"retriever": self.retriever.name},
        ) as span:
            chunks = self.retriever.retrieve(query.question, query.role, self.k)
            span.update(
                output=[
                    {"document": c.document, "page": c.page_start, "tier": c.tier, "score": round(c.score, 4)}
                    for c in chunks
                ]
            )
        with self.tracer.span("generate", metadata={"prompt": self.generator.prompt_version}) as span:
            generated = self.generator.generate(query.question, query.role, chunks)
            span.update(output={"refused": generated.refused, "citations": len(generated.citations)})
        return PipelineResult(
            answer=generated.answer, citations=generated.citations, refused=generated.refused, retrieved=chunks
        )
