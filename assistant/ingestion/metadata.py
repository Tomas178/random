"""Metadata helpers: identifiers a chunk contains, command names from headings, chunk types."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence


class IdentifierExtractor:
    """Finds the message IDs, commands and keywords a chunk contains (the `identifiers` field)."""

    MESSAGE_ID = re.compile(
        r"(?<![\w$])(?:(?:ADF|COF|ICQ|IDY|IKJ|INM|IRX|ISP|ISR)[A-Z]{0,3}\d{2,5}[A-Z]?|\$HASP\d{3,4}[A-Z]?)\b"
    )
    DOLLAR_COMMAND = re.compile(r"(?<![\w$])(\$[A-Z]{1,8})(?![0-9])(?:[ \t]+([A-Z][A-Z0-9]{0,7})\b)?")
    KEYWORD_VALUE = re.compile(r"\b([A-Z][A-Z0-9]{1,7})=(\(?[A-Z0-9][A-Z0-9,]*\)?)")
    MAX_IDENTIFIERS = 40

    def extract(self, text: str, extra: Iterable[str] = ()) -> tuple[str, ...]:
        found: list[str] = [e for e in extra if e]
        found += self.MESSAGE_ID.findall(text)
        found += [f"{verb} {operand}".strip() for verb, operand in self.DOLLAR_COMMAND.findall(text)]
        found += [f"{key}={value}" for key, value in self.KEYWORD_VALUE.findall(text)]
        unique = dict.fromkeys(" ".join(item.upper().split()) for item in found)
        return tuple(unique)[: self.MAX_IDENTIFIERS]

    @staticmethod
    def encode(identifiers: Sequence[str]) -> str:
        return f"|{'|'.join(identifiers)}|" if identifiers else ""

    @staticmethod
    def decode(value: str) -> tuple[str, ...]:
        return tuple(part for part in value.strip("|").split("|") if part)


class CommandNameResolver:
    """Reads the command or statement a section describes from its heading path."""

    _JES2 = re.compile(r"^(\$[A-Z]+(?:\s+[A-Z][A-Z0-9]*)?)(?:\([^)]*\))?(?:\s+and\s+.+?)?\s+-\s+\S")
    _NAMED = re.compile(
        r"^([A-Z][A-Z0-9/@#$]+(?:\s+[A-Z][A-Z0-9]+)?)\s+"
        r"(?:command|subcommand|statement|parameter|keyword|operand|instruction|function|macro)s?\b"
    )
    _BARE = re.compile(r"^([A-Z][A-Z0-9]{1,15})$")  # REXX: "ADDRESS", "SUBSTR"
    _NUMBERING = re.compile(r"^(?:Chapter|Appendix|Part)\s+\w+\.\s+")  # "Chapter 12. DD statement"

    @classmethod
    def command_for(cls, titles: Sequence[str]) -> str | None:
        for title in reversed(titles):
            title = cls._NUMBERING.sub("", " ".join(title.split()))
            for pattern in (cls._JES2, cls._NAMED, cls._BARE):
                match = pattern.match(title)
                if match:
                    return " ".join(match.group(1).split())
        return None


class ChunkTypeClassifier:
    """Assigns `chunk_type`: message, command, jcl_statement, procedure, panel, table, prose, or boilerplate."""

    _PANEL = re.compile(r"===>|(?:\.\s){4,}")
    _STEP = re.compile(r"^\s*(?:\d{1,2}[.)]\s|Step\s+\d+)", re.MULTILINE)

    def classify(
        self,
        *,
        boilerplate: str | None,
        text: str,
        has_table: bool,
        command: str | None,
        manual_kind: str,
        in_message_chapter: bool = False,
    ) -> str:
        if boilerplate:
            return boilerplate
        if in_message_chapter:
            return "message"
        if self._PANEL.search(text):
            return "panel"
        if has_table:
            return "table"
        if command:
            return "jcl_statement" if manual_kind == "jcl_reference" else "command"
        if len(self._STEP.findall(text)) >= 2:
            return "procedure"
        return "prose"
