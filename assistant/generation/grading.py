"""Retrieval grading: which retrieved passages actually help answer the question.

The agent generates only from passages that pass; when none pass it rewrites the query
and retries (at most `agent_max_iterations` times), then refuses. All passages are graded
in one structured call, so grading costs one small request per iteration.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from assistant.generation.context import ContextFormatter
from assistant.generation.prompt_library import PromptLibrary
from assistant.retrievers.base import RetrievedChunk

if TYPE_CHECKING:
    from assistant.llm.gateway import ModelGateway


class GradeOutput(BaseModel):
    relevant_passages: list[int] = Field(
        description="Numbers of the passages that contain information needed to answer the question; empty if none do."
    )


class RetrievalGrader:
    PROMPT = ("grade", 1)

    def __init__(
        self,
        gateway: ModelGateway,
        prompts: PromptLibrary | None = None,
        formatter: ContextFormatter | None = None,
        zos_release: str = "2.5",
    ) -> None:
        self.gateway = gateway
        self.prompts = prompts or PromptLibrary()
        self.formatter = formatter or ContextFormatter()
        self.zos_release = zos_release

    def grade(self, question: str, chunks: Sequence[RetrievedChunk]) -> list[RetrievedChunk]:
        if not chunks:
            return []
        output = self.gateway.parse(
            instructions=self.prompts.render(*self.PROMPT, zos_release=self.zos_release),
            input=f"<question>\n{question}\n</question>\n\n<passages>\n{self.formatter.format(chunks)}\n</passages>",
            schema=GradeOutput,
            name="grade",
        )
        keep = {number for number in output.relevant_passages if 1 <= number <= len(chunks)}
        return [chunk for number, chunk in enumerate(chunks, start=1) if number in keep]
