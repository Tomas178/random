"""Tracing adapter over Langfuse.

Every answer, eval case and MCP call opens one trace; retrieval, grading, rewriting and
generation are spans inside it. Without Langfuse keys the tracer is a no-op, so offline
runs and tests never fail because of tracing. Nothing outside this module imports langfuse.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Protocol

log = logging.getLogger(__name__)

_ENTRYPOINT: ContextVar[str] = ContextVar("zos_entrypoint", default="library")


@contextmanager
def entrypoint(name: str) -> Generator[None, None, None]:
    """Tag every trace opened inside this block with where the request came from (cli, mcp, eval)."""
    token = _ENTRYPOINT.set(name)
    try:
        yield
    finally:
        _ENTRYPOINT.reset(token)


def current_entrypoint() -> str:
    return _ENTRYPOINT.get()


class Span(Protocol):
    def update(self, **fields: Any) -> None: ...


class NullSpan:
    """Stands in for a Langfuse observation when tracing is off."""

    def update(self, **fields: Any) -> None:  # noqa: D401 - deliberately does nothing
        return None


class _ObservationSpan:
    """Wraps a Langfuse observation so a tracing failure can never break an answer."""

    def __init__(self, observation: Any) -> None:
        self._observation = observation

    def update(self, **fields: Any) -> None:
        try:
            self._observation.update(**fields)
        except Exception:  # pragma: no cover - tracing must not take the assistant down
            log.debug("Langfuse update failed", exc_info=True)


def _as_str_dict(values: dict[str, Any] | None) -> dict[str, str] | None:
    if not values:
        return None
    return {key: str(value) for key, value in values.items() if value is not None}


class Tracer:
    """Opens traces, spans and generations in Langfuse, or does nothing when keys are missing."""

    def __init__(self, enabled: bool | None = None) -> None:
        if enabled is None:
            enabled = (
                bool(os.environ.get("LANGFUSE_PUBLIC_KEY"))
                and bool(os.environ.get("LANGFUSE_SECRET_KEY"))
                and os.environ.get("LANGFUSE_TRACING_ENABLED", "true").lower() != "false"
            )
        self.enabled = enabled
        self._client: Any = None

    @property
    def client(self) -> Any:
        if self._client is None:
            from langfuse import get_client

            self._client = get_client()
        return self._client

    @contextmanager
    def trace(
        self,
        name: str,
        *,
        input: Any = None,
        metadata: dict[str, Any] | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
    ) -> Generator[Span, None, None]:
        """Open a root trace. Tags always include the entrypoint (cli, mcp, eval, library)."""
        if not self.enabled:
            yield NullSpan()
            return
        from langfuse import propagate_attributes

        where = current_entrypoint()
        all_tags = sorted({*(tags or []), f"entrypoint:{where}"})
        meta = {"entrypoint": where, **(metadata or {})}
        with propagate_attributes(trace_name=name, session_id=session_id, tags=all_tags, metadata=_as_str_dict(meta)):
            with self.client.start_as_current_observation(
                as_type="span", name=name, input=input, metadata=meta
            ) as observation:
                yield _ObservationSpan(observation)

    @contextmanager
    def span(
        self, name: str, *, input: Any = None, metadata: dict[str, Any] | None = None
    ) -> Generator[Span, None, None]:
        """A child span (retrieval, grading, rewriting...) inside the current trace."""
        if not self.enabled:
            yield NullSpan()
            return
        with self.client.start_as_current_observation(
            as_type="span", name=name, input=input, metadata=metadata
        ) as observation:
            yield _ObservationSpan(observation)

    @contextmanager
    def generation(
        self, name: str, *, model: str, input: Any = None, metadata: dict[str, Any] | None = None
    ) -> Generator[Span, None, None]:
        """A model call. Update it with `usage_details` and `cost_details` when the call returns."""
        if not self.enabled:
            yield NullSpan()
            return
        with self.client.start_as_current_observation(
            as_type="generation", name=name, model=model, input=input, metadata=metadata
        ) as observation:
            yield _ObservationSpan(observation)

    def current_trace_id(self) -> str | None:
        if not self.enabled:
            return None
        try:
            return self.client.get_current_trace_id()
        except Exception:  # pragma: no cover
            log.debug("Could not read the current Langfuse trace id", exc_info=True)
            return None

    def flush(self) -> None:
        """Send buffered traces. Short-lived scripts must call this before they exit."""
        if self.enabled and self._client is not None:
            try:
                self._client.flush()
            except Exception:  # pragma: no cover
                log.warning("Langfuse flush failed", exc_info=True)
