"""After a refusal, checks without answering whether a deeper role's manuals cover the question.

Higher-tier chunks are graded, never shown to the generator and never cited (ADR 0006).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from assistant.core import ROLE_TIERS, ROLES, Role, as_role

if TYPE_CHECKING:
    from assistant.generation.grading import RetrievalGrader
    from assistant.retrievers.base import Retriever


class DeeperRoleFinder:
    """After a refusal, checks without answering whether a deeper role's manuals cover the question.

    The chunks from higher tiers are graded, never shown to the generator and never cited; only
    the name of the narrowest role that could read them is returned (ADR 0006).
    """

    def __init__(self, retriever: Retriever, grader: RetrievalGrader, k: int = 5) -> None:
        self.retriever = retriever
        self.grader = grader
        self.k = k

    def find(self, question: str, role: Role) -> Role | None:
        readable = ROLE_TIERS[role]
        if readable == ROLE_TIERS["system_programmer"]:
            return None
        widest = self.retriever.retrieve(question, "system_programmer", self.k * 3)
        above = [chunk for chunk in widest if chunk.tier not in readable][: self.k]
        relevant = self.grader.grade(question, above)
        if not relevant:
            return None
        lowest = min(chunk.tier for chunk in relevant)
        return next(as_role(r) for r in ROLES if lowest in ROLE_TIERS[as_role(r)])
