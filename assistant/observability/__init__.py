"""Observability: Langfuse tracing behind a small adapter that is a no-op without keys."""

from assistant.observability.tracing import NullSpan, Span, Tracer, current_entrypoint, entrypoint

__all__ = [
    "NullSpan",
    "Span",
    "Tracer",
    "current_entrypoint",
    "entrypoint",
]
