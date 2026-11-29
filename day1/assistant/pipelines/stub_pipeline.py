"""The walking skeleton: proves both front doors reach the same core. No index, no model, no API calls."""

from __future__ import annotations

from assistant.core import ROLE_TIERS
from assistant.pipelines.base import PipelineResult, Query, StagePipeline


class StubPipeline(StagePipeline):
    """Answers every stage with a note of what reached the core."""

    def run(self, query: Query) -> PipelineResult:
        tiers = ", ".join(str(tier) for tier in sorted(ROLE_TIERS[query.role]))
        return PipelineResult(
            answer=(
                f"[stub] The core received your question as {query.role} (tiers {tiers}) "
                f"at stage {query.stage}. Real answers arrive when that stage is built."
            )
        )
