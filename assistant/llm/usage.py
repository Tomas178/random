"""Token and cost accounting for model calls: prices, usage records and the meters that tally them."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPrice:
    """USD per 1M tokens (the brief's table, November 2026). Reasoning tokens bill as output."""

    input_per_m: float
    cached_input_per_m: float
    output_per_m: float

    def cost(self, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
        uncached = max(input_tokens - cached_tokens, 0)
        return (
            uncached * self.input_per_m + cached_tokens * self.cached_input_per_m + output_tokens * self.output_per_m
        ) / 1_000_000


PRICES: dict[str, ModelPrice] = {
    "gpt-5-nano": ModelPrice(0.05, 0.005, 0.40),
    "gpt-6-luna": ModelPrice(0.10, 0.01, 0.50),
    "gpt-5-mini": ModelPrice(0.25, 0.025, 2.00),
}


@dataclass
class LLMUsage:
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: float = 0.0
    calls: int = 0

    def add(self, other: LLMUsage) -> None:
        self.input_tokens += other.input_tokens
        self.cached_tokens += other.cached_tokens
        self.output_tokens += other.output_tokens
        self.reasoning_tokens += other.reasoning_tokens
        self.cost_usd += other.cost_usd
        self.calls += other.calls

    def __add__(self, other: LLMUsage) -> LLMUsage:
        total = LLMUsage()
        total.add(self)
        total.add(other)
        return total


_ACTIVE_METERS: ContextVar[tuple[UsageMeter, ...]] = ContextVar("zos_usage_meters", default=())


class UsageMeter:
    """Collects the usage of every LLM call made while it is active.

    Meters nest: a call made inside two active meters is counted by both, so a run-wide
    meter can sit around per-answer meters.
    """

    def __init__(self) -> None:
        self.total = LLMUsage()

    @contextmanager
    def activate(self) -> Generator[UsageMeter, None, None]:
        token = _ACTIVE_METERS.set((*_ACTIVE_METERS.get(), self))
        try:
            yield self
        finally:
            _ACTIVE_METERS.reset(token)

    @staticmethod
    def record(usage: LLMUsage) -> None:
        for meter in _ACTIVE_METERS.get():
            meter.total.add(usage)
