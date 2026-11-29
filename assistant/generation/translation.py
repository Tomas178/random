"""Query translation with an LLM: multi-query rewrites and follow-up contextualisation.

Multi-query (the `query_translation` stage, and the agent's retry) rewrites the question
into the manuals' own vocabulary, which is the main failure for newcomers ("find my job's
output" against "SDSF ST panel"). HyDE is deliberately not used: the model "knows" z/OS,
possibly another release, and a hypothetical passage would steer retrieval towards its
memory and invent identifiers (ADR 0005).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from assistant.generation.prompt_library import PromptLibrary
from assistant.ingestion.metadata import IdentifierExtractor

if TYPE_CHECKING:
    from assistant.llm.gateway import ModelGateway


class TranslatedQueries(BaseModel):
    queries: list[str] = Field(
        description="Search queries that ask for the same thing in the vocabulary of IBM z/OS manuals."
    )


class StandaloneQuestion(BaseModel):
    question: str = Field(
        description="The latest question, rewritten so it can be understood without the conversation."
    )


class MultiQueryTranslator:
    """Rewrites a question into `n` search queries; identifiers are always kept verbatim."""

    PROMPT = ("translate", 1)

    def __init__(
        self, gateway: ModelGateway, n: int = 2, prompts: PromptLibrary | None = None, zos_release: str = "2.5"
    ) -> None:
        self.gateway = gateway
        self.n = n
        self.prompts = prompts or PromptLibrary()
        self.zos_release = zos_release
        self.extractor = IdentifierExtractor()

    def translate(self, question: str) -> list[str]:
        return self.queries(question, self.n)

    def queries(self, question: str, n: int, avoid: Sequence[str] = ()) -> list[str]:
        instructions = self.prompts.render(*self.PROMPT, n=n, avoid=list(avoid), zos_release=self.zos_release)
        output = self.gateway.parse(
            instructions=instructions,
            input=f"<question>\n{question}\n</question>",
            schema=TranslatedQueries,
            name="translate",
        )
        identifiers = self.extractor.extract(question)
        tried = {q.lower() for q in (*avoid, question)}
        results: list[str] = []
        for raw in output.queries:
            query = " ".join(raw.split())
            if not query or query.lower() in tried or query in results:
                continue
            missing = [i for i in identifiers if i.lower() not in query.lower()]
            if missing:  # never lose ISRE113 or DISP=MOD in translation
                query = f"{query} {' '.join(missing)}"
            results.append(query)
        return results[:n]

    def rewrite(self, question: str, tried: Sequence[str]) -> str:
        """One new query for the agent's retry loop; falls back to the question itself."""
        queries = self.queries(question, 1, avoid=tried)
        return queries[0] if queries else question


class FollowUpContextualizer:
    """Turns "and how do I back it out?" into a standalone question using the conversation."""

    PROMPT = ("contextualize", 1)
    ANSWER_CHARS = 600  # enough of each earlier answer to resolve "it"; keeps the call cheap

    def __init__(self, gateway: ModelGateway, prompts: PromptLibrary | None = None) -> None:
        self.gateway = gateway
        self.prompts = prompts or PromptLibrary()

    def standalone(self, question: str, history: Sequence[Mapping[str, str]]) -> str:
        if not history:
            return question
        transcript = "\n".join(
            f"User: {turn.get('question', '')}\nAssistant: {turn.get('answer', '')[: self.ANSWER_CHARS]}"
            for turn in history
        )
        output = self.gateway.parse(
            instructions=self.prompts.render(*self.PROMPT),
            input=f"<conversation>\n{transcript}\n</conversation>\n\n<latest_question>\n{question}\n</latest_question>",
            schema=StandaloneQuestion,
            name="contextualize",
        )
        return " ".join(output.question.split()) or question
