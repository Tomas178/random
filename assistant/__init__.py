"""An agentic RAG assistant over the 33 pinned IBM z/OS 2.5 manuals.

Import the contract from here; heavy modules (Docling, Chroma, models) load only when used.
"""

from assistant.core import (
    REFUSAL,
    ROLE_TIERS,
    ROLES,
    STAGES,
    Answer,
    Assistant,
    Citation,
    Role,
    Stage,
    answer,
)

__all__ = [
    "REFUSAL",
    "ROLES",
    "ROLE_TIERS",
    "STAGES",
    "Answer",
    "Assistant",
    "Citation",
    "Role",
    "Stage",
    "answer",
]
