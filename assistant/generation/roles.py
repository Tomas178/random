"""Who is reading and how to write for them: the role goes into the generation prompt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from assistant.core import Role


@dataclass(frozen=True)
class RoleProfile:
    """Who is reading, and how to write for them. The role goes into the generation prompt."""

    role: Role
    reader: str
    style: str

    PROFILES: ClassVar[dict[str, RoleProfile]] = {}

    @classmethod
    def for_role(cls, role: str) -> RoleProfile:
        return cls.PROFILES[role]


RoleProfile.PROFILES.update(
    {
        "zos_user": RoleProfile(
            "zos_user",
            "someone new to z/OS who can log on to TSO/E and move around ISPF, but does not yet know the terminology",
            "Explain each z/OS term the first time you use it, give numbered steps where the documentation describes a "
            "procedure, and say which panel, option or command to use. Assume no prior knowledge.",
        ),
        "developer_operator": RoleProfile(
            "developer_operator",
            "a developer or operator who writes REXX, CLISTs, edit macros and JCL, and issues MVS, JES2 and z/OS UNIX commands",
            "Be concise and practical: give the exact syntax, the operands that matter and a short example when the "
            "documentation has one. Skip basic explanations.",
        ),
        "system_programmer": RoleProfile(
            "system_programmer",
            "a system programmer who installs, customises and maintains z/OS",
            "Be precise and brief: name the exact command, statement, parameter, data set or exit, with defaults and side "
            "effects where the documentation states them. No introductory explanations.",
        ),
    }
)
