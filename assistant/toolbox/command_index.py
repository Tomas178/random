"""Every command, statement and keyword name the command references define; longest whole-token match."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from assistant.toolbox.results import ChunkSource


class CommandIndex:
    """Every command, statement and keyword name the command references define, with their tiers."""

    def __init__(self, names: Mapping[str, Iterable[int]]) -> None:
        self._tiers: dict[str, set[int]] = {}
        for name, tiers in names.items():
            self._tiers.setdefault(self.normalise(name), set()).update(tiers)

    @classmethod
    def from_store(cls, store: ChunkSource) -> CommandIndex:
        names: dict[str, set[int]] = {}
        for _chunk_id, _text, meta in store.iter_all(where={"chunk_type": {"$in": ["command", "jcl_statement"]}}):
            if meta.get("command"):
                names.setdefault(str(meta["command"]), set()).add(int(meta["tier"]))
        return cls(names)

    @staticmethod
    def normalise(name: str) -> str:
        return " ".join(part for part in re.split(r"[\s,;]+", name.upper()) if part)

    def __len__(self) -> int:
        return len(self._tiers)

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and self.normalise(name) in self._tiers

    def tiers(self, name: str) -> set[int]:
        return set(self._tiers.get(self.normalise(name), set()))

    def resolve(self, candidate: str) -> str | None:
        """The longest known name that matches the candidate's leading tokens, whole tokens only.

        `$D JES2` resolves to `$D JES2`, never to `$D J`: "J" and "JES2" are different tokens.
        """
        tokens = self.normalise(candidate).split()
        best: str | None = None
        for name in self._tiers:
            parts = name.split()
            if parts == tokens[: len(parts)] and (best is None or len(parts) > len(best.split())):
                best = name
        return best
