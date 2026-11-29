"""The agent's router: identifier questions go to exact lookups before semantic search.

A rule in code, not an LLM router (ADR 0004): it is deterministic, free, unit-testable,
and its tool-routing accuracy is measured on the identifier goldens. Only things that look
like identifiers route to a lookup: message IDs, `$` JES2 commands, `KEYWORD=value`, and
UPPERCASE or `backticked` names the command index knows. Plain-English verbs ("allocate",
"delete") go to `search_docs`, so a newcomer gets the User's Guide procedure, not raw syntax.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from assistant.toolbox.command_index import CommandIndex

RouteKind = Literal["message", "command", "search"]


@dataclass(frozen=True)
class Route:
    kind: RouteKind
    identifiers: tuple[str, ...] = ()


class QuestionRouter:
    MAX_IDENTIFIERS = 3
    MESSAGE_ID = re.compile(
        r"(?<![\w$])((?:ADF|COF|ICQ|IDY|IKJ|INM|IRX|ISP|ISR)[A-Z]{0,3}\d{2,5}[A-Z]?)\b", re.IGNORECASE
    )
    JES2_COMMAND = re.compile(r"(?<![\w$])(\$[A-Za-z]{1,8})(?![0-9])(?:[ \t]+([A-Za-z][A-Za-z0-9]{0,7})\b)?")
    KEYWORD_VALUE = re.compile(r"\b([A-Z][A-Z0-9]{1,7})=")  # DISP=MOD -> DISP (as typed: upper case)
    BACKTICKED = re.compile(r"`([^`]{1,40})`")
    UPPER_WORD = re.compile(r"(?<![\w$/])([A-Z][A-Z0-9]{1,15})(?![\w/])")

    def __init__(self, commands: CommandIndex | Callable[[], CommandIndex] | None = None) -> None:
        # A callable defers building the index (it reads every command chunk) to the first route.
        self._commands = commands

    @property
    def commands(self) -> CommandIndex | None:
        if callable(self._commands):
            self._commands = self._commands()
        return self._commands

    def route(self, question: str) -> Route:
        messages = self._unique(match.upper() for match in self.MESSAGE_ID.findall(question))
        if messages:
            return Route("message", messages)
        explicit = [f"{verb} {operand}".strip().upper() for verb, operand in self.JES2_COMMAND.findall(question)]
        explicit += self.KEYWORD_VALUE.findall(question)
        implicit = [*self.BACKTICKED.findall(question), *self.UPPER_WORD.findall(question)]
        index = self.commands
        if index is None:  # no index yet: only unmistakable identifier syntax routes to a lookup
            names = explicit
        else:
            names = [name for candidate in [*explicit, *implicit] if (name := index.resolve(candidate))]
        commands = self._unique(names)
        return Route("command", commands) if commands else Route("search")

    def _unique(self, items: Iterable[str]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(items))[: self.MAX_IDENTIFIERS]
