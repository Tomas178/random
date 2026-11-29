"""The one gateway to the OpenAI Responses API.

Every model call in the project goes through `LLMGateway`: structured outputs, low
reasoning effort, timeouts and retries, and a token and cost tally (`UsageMeter`).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

from pydantic import BaseModel

from assistant.llm.errors import LLMError, LLMOutputError, LLMUnavailableError
from assistant.llm.usage import PRICES, LLMUsage, UsageMeter

if TYPE_CHECKING:
    from assistant.config import Settings
    from assistant.observability.tracing import Tracer

log = logging.getLogger(__name__)


T = TypeVar("T", bound=BaseModel)


class ModelGateway(Protocol):
    """The one call generation code needs: a structured output (tests pass a scripted fake)."""

    def parse(
        self,
        *,
        instructions: str,
        input: str,
        schema: type[T],
        name: str = "llm",
        model: str | None = None,
        max_output_tokens: int | None = None,
    ) -> T: ...


class LLMGateway:
    """Calls the Responses API for the generator and the judge."""

    def __init__(self, settings: Settings, tracer: Tracer, client: Any = None) -> None:
        self.settings = settings
        self.tracer = tracer
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            import openai

            try:
                self._client = openai.OpenAI(
                    timeout=self.settings.llm_timeout_s, max_retries=self.settings.llm_max_retries
                )
            except openai.OpenAIError as exc:  # raised when OPENAI_API_KEY is missing
                raise LLMUnavailableError(f"OpenAI client unavailable: {exc}. Add OPENAI_API_KEY to .env.") from exc
        return self._client

    def parse(
        self,
        *,
        instructions: str,
        input: str,
        schema: type[T],
        name: str = "llm",
        model: str | None = None,
        max_output_tokens: int | None = None,
    ) -> T:
        """One structured-output call: returns an instance of `schema` or raises an `LLMError`."""
        model = model or self.settings.generator_model
        with self.tracer.generation(name, model=model, input={"instructions": instructions, "input": input}) as span:
            response = self._call(
                "parse",
                model=model,
                instructions=instructions,
                input=input,
                text_format=schema,
                reasoning={"effort": self.settings.reasoning_effort},
                max_output_tokens=max_output_tokens or self.settings.max_output_tokens,
                store=False,
            )
            usage = self._record(model, response, span)
            parsed = getattr(response, "output_parsed", None)
            span.update(output=parsed.model_dump() if isinstance(parsed, BaseModel) else None)
        if parsed is None:
            status = getattr(response, "status", "unknown")
            raise LLMOutputError(f"{model} returned no parsable output (status={status}, usage={usage}).")
        return parsed

    def text(
        self,
        *,
        instructions: str,
        input: str,
        name: str = "llm",
        model: str | None = None,
        max_output_tokens: int | None = None,
    ) -> str:
        """One plain-text call (used by the judge when a schema cannot be sent as strict JSON)."""
        model = model or self.settings.generator_model
        with self.tracer.generation(name, model=model, input={"instructions": instructions, "input": input}) as span:
            response = self._call(
                "create",
                model=model,
                instructions=instructions,
                input=input,
                reasoning={"effort": self.settings.reasoning_effort},
                max_output_tokens=max_output_tokens or self.settings.max_output_tokens,
                store=False,
            )
            self._record(model, response, span)
            text = getattr(response, "output_text", "") or ""
            span.update(output=text)
        if not text.strip():
            raise LLMOutputError(f"{model} returned an empty response.")
        return text

    # Internals -------------------------------------------------------------------------
    def _call(self, method: str, **kwargs: Any) -> Any:
        import openai

        try:
            return getattr(self.client.responses, method)(**kwargs)
        except (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError) as exc:
            raise LLMUnavailableError(f"OpenAI call failed after retries: {exc}") from exc
        except openai.AuthenticationError as exc:
            raise LLMUnavailableError("OpenAI rejected the API key (check OPENAI_API_KEY in .env).") from exc
        except openai.APIStatusError as exc:
            raise LLMError(f"OpenAI returned HTTP {exc.status_code}: {exc.message}") from exc

    def _record(self, model: str, response: Any, span: Any) -> LLMUsage:
        usage = self.usage_of(model, response)
        UsageMeter.record(usage)
        span.update(
            usage_details={
                "input": usage.input_tokens,
                "output": usage.output_tokens,
                "cached_input": usage.cached_tokens,
                "reasoning": usage.reasoning_tokens,
            },
            cost_details={"total": usage.cost_usd},
        )
        return usage

    @staticmethod
    def usage_of(model: str, response: Any) -> LLMUsage:
        raw = getattr(response, "usage", None)
        if raw is None:
            return LLMUsage(calls=1)
        input_tokens = int(getattr(raw, "input_tokens", 0) or 0)
        output_tokens = int(getattr(raw, "output_tokens", 0) or 0)
        input_details = getattr(raw, "input_tokens_details", None)
        output_details = getattr(raw, "output_tokens_details", None)
        cached = int(getattr(input_details, "cached_tokens", 0) or 0)
        reasoning = int(getattr(output_details, "reasoning_tokens", 0) or 0)
        price = PRICES.get(model)
        if price is None:
            log.warning("No price for model %s; cost recorded as 0", model)
            cost = 0.0
        else:
            cost = price.cost(input_tokens, cached, output_tokens)
        return LLMUsage(input_tokens, cached, output_tokens, reasoning, cost, calls=1)
