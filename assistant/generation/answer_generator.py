"""Answer generation: role-pitched, grounded in numbered passages, cited by code.

The model returns which passage numbers it used; code writes the citations and the refusal.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from assistant.core import REFUSAL, Citation
from assistant.generation.citations import CitationBuilder
from assistant.generation.context import ContextFormatter
from assistant.generation.prompt_library import PromptLibrary
from assistant.generation.roles import RoleProfile
from assistant.retrievers.base import RetrievedChunk, TierScope

if TYPE_CHECKING:
    from assistant.llm.gateway import ModelGateway


class GenerationOutput(BaseModel):
    """The structured output the generator must return."""

    answerable: bool = Field(description="True only if the numbered passages contain the answer to the question.")
    answer: str = Field(
        description="The answer, written for the reader described in the instructions. Empty when answerable is false."
    )
    cited_passages: list[int] = Field(
        description="Numbers of the passages the answer relies on. Empty when answerable is false."
    )


@dataclass(frozen=True)
class GeneratedAnswer:
    answer: str
    citations: list[Citation]
    refused: bool
    used_chunks: list[RetrievedChunk] = field(default_factory=list)

    @classmethod
    def refusal(cls) -> GeneratedAnswer:
        return cls(answer=REFUSAL, citations=[], refused=True)


class AnswerGenerator:
    """Generates one grounded answer from retrieved chunks (the single-pass stages)."""

    PROMPT = ("generate", 1)

    def __init__(
        self,
        gateway: ModelGateway,
        prompts: PromptLibrary | None = None,
        formatter: ContextFormatter | None = None,
        citations: CitationBuilder | None = None,
        zos_release: str = "2.5",
    ) -> None:
        self.gateway = gateway
        self.prompts = prompts or PromptLibrary()
        self.formatter = formatter or ContextFormatter()
        self.citations = citations or CitationBuilder()
        self.zos_release = zos_release

    @property
    def prompt_version(self) -> str:
        return PromptLibrary.template_id(*self.PROMPT)

    def instructions(self, role: str) -> str:
        return self.prompts.render(*self.PROMPT, profile=RoleProfile.for_role(role), zos_release=self.zos_release)

    def generate(self, question: str, role: str, chunks: Sequence[RetrievedChunk]) -> GeneratedAnswer:
        if not chunks:
            return GeneratedAnswer.refusal()  # nothing retrieved: refuse without spending a call
        scope = TierScope.for_role(role)
        user_input = f"<question>\n{question}\n</question>\n\n<passages>\n{self.formatter.format(chunks)}\n</passages>"
        output = self.gateway.parse(
            instructions=self.instructions(role), input=user_input, schema=GenerationOutput, name="generate"
        )
        if not output.answerable or not output.answer.strip():
            return GeneratedAnswer.refusal()
        citations, used = self.citations.build(output.cited_passages, chunks, scope)
        if not citations:
            return GeneratedAnswer.refusal()  # an answer that cites nothing it was given is not trusted
        return GeneratedAnswer(answer=output.answer.strip(), citations=citations, refused=False, used_chunks=used)
