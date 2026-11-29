"""The LLM judge: DeepEval's triad (faithfulness, answer relevancy, context recall).

The judge must be a different model from the generator (the brief): `gpt-6-luna` while
iterating, `gpt-5-mini` for the final table. It calls the Responses API through the
project's gateway, at low reasoning effort, so its tokens and cost are tallied like any call.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

from deepeval.models import DeepEvalBaseLLM  # noqa: E402 - telemetry opt-out must be set first

from assistant.llm.errors import LLMError, LLMUnavailableError

if TYPE_CHECKING:
    from assistant.core import Answer
    from assistant.evaluation.goldens import GoldenCase
    from assistant.evaluation.results import Thresholds
    from assistant.llm.gateway import LLMGateway
    from assistant.retrievers.base import RetrievedChunk

log = logging.getLogger(__name__)


class JudgeConfigurationError(ValueError):
    """The judge would grade its own answers."""


class ResponsesJudge(DeepEvalBaseLLM):
    """A DeepEval model backed by `LLMGateway` (Responses API, structured output, cost tally)."""

    INSTRUCTIONS = (
        "You are an evaluation judge for a documentation assistant. Follow the evaluation prompt exactly "
        "and answer only in the JSON structure it asks for."
    )

    def __init__(self, gateway: LLMGateway, model: str, generator_model: str) -> None:
        if model == generator_model:
            raise JudgeConfigurationError(f"The judge ({model}) must differ from the generator ({generator_model}).")
        self.gateway = gateway
        self.model_name = model
        super().__init__(model)

    def load_model(self, *args: Any, **kwargs: Any) -> DeepEvalBaseLLM:
        return self  # the gateway does the calling; DeepEval only needs a model object

    def generate(self, prompt: str, schema: type[BaseModel] | None = None, **_: Any) -> Any:
        if schema is not None:
            try:
                return self.gateway.parse(
                    instructions=self.INSTRUCTIONS, input=prompt, schema=schema, name="judge", model=self.model_name
                )
            except LLMUnavailableError:
                raise
            except LLMError as exc:  # e.g. a DeepEval schema the API will not accept as strict JSON
                log.info("Judge falls back to JSON text for %s: %s", schema.__name__, exc)
        return self.gateway.text(
            instructions=self.INSTRUCTIONS + " Return valid JSON only, with no prose around it.",
            input=prompt,
            name="judge",
            model=self.model_name,
        )

    async def a_generate(self, prompt: str, schema: type[BaseModel] | None = None, **kwargs: Any) -> Any:
        return await asyncio.to_thread(self.generate, prompt, schema)

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        return self.model_name


class TriadScores(BaseModel):
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_recall: float | None = None
    errors: list[str] = []

    @property
    def scored(self) -> bool:
        return any(score is not None for score in (self.faithfulness, self.answer_relevancy, self.context_recall))


class TriadEvaluator:
    """Scores one answer with the three DeepEval metrics."""

    def __init__(self, judge: ResponsesJudge, thresholds: Thresholds) -> None:
        self.judge = judge
        self.thresholds = thresholds

    @staticmethod
    def applies_to(case: GoldenCase, answer: Answer) -> bool:
        """Refusals are checked mechanically (exact string), not judged."""
        return not case.expects_refusal and not answer.refused

    def evaluate(self, case: GoldenCase, answer: Answer, retrieved: Sequence[RetrievedChunk]) -> TriadScores:
        from deepeval.metrics import AnswerRelevancyMetric, ContextualRecallMetric, FaithfulnessMetric
        from deepeval.test_case import LLMTestCase

        if not self.applies_to(case, answer):
            return TriadScores()
        test_case = LLMTestCase(
            input=case.final_question,
            actual_output=answer.answer,
            expected_output=case.expected_output,
            retrieval_context=[chunk.text for chunk in retrieved] or [""],
        )
        # include_reason=False: the reasons cost judge tokens and the gate only needs scores.
        metrics: dict[str, FaithfulnessMetric | AnswerRelevancyMetric | ContextualRecallMetric] = {
            "faithfulness": FaithfulnessMetric(
                threshold=self.thresholds.faithfulness, model=self.judge, include_reason=False, async_mode=False
            ),
            "answer_relevancy": AnswerRelevancyMetric(
                threshold=self.thresholds.answer_relevancy, model=self.judge, include_reason=False, async_mode=False
            ),
            "context_recall": ContextualRecallMetric(
                threshold=self.thresholds.context_recall, model=self.judge, include_reason=False, async_mode=False
            ),
        }
        scores = TriadScores()
        for name, metric in metrics.items():
            try:
                metric.measure(test_case)
                value = metric.score
                setattr(scores, name, None if value is None else float(value))
            except Exception as exc:  # one failed metric must not lose the other two
                scores.errors.append(f"{name}: {exc}")
        return scores
