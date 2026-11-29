"""The z/OS documentation assistant.

The contract lives in `assistant.core` and is re-exported here for callers outside the package.
Inside the package, import from the precise module instead.
"""

from assistant.core import REFUSAL, ROLE_TIERS, ROLES, STAGES, Answer, Citation, Role, Stage, answer

__all__ = ["REFUSAL", "ROLES", "ROLE_TIERS", "STAGES", "Answer", "Citation", "Role", "Stage", "answer"]
