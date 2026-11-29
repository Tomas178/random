"""Model-call failures. They are `AssistantError`s, so the front doors report them cleanly."""

from __future__ import annotations

from assistant.core import AssistantError


class LLMError(AssistantError):
    """Base class for model-call failures (an `AssistantError`, so front doors report it cleanly)."""


class LLMUnavailableError(LLMError):
    """No key, no network, rate limited or timed out after the client's retries."""


class LLMOutputError(LLMError):
    """The model answered, but not with usable output (incomplete or unparsable)."""
