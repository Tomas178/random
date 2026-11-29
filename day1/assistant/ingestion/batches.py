"""Splitting the conversion between members: batches of similar page count, one per member."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from string import ascii_uppercase

from assistant.corpus.manifest import Manual


@dataclass(frozen=True)
class Batch:
    name: str
    manuals: tuple[Manual, ...]

    @property
    def pages(self) -> int:
        return sum(manual.pages for manual in self.manuals)

    @property
    def files(self) -> list[str]:
        return [manual.file for manual in self.manuals]

    def command(self) -> str:
        """The command its member runs."""
        return "python -m assistant.ingest --convert-only --files " + " ".join(self.files)


class BatchPlanner:
    """Largest manual first, each into the batch with the fewest pages so far: close to even, and deterministic."""

    def plan(self, manuals: Sequence[Manual], members: int) -> list[Batch]:
        if not 1 <= members <= len(ascii_uppercase):
            raise ValueError(f"members must be between 1 and {len(ascii_uppercase)}")
        loads = [0] * members
        groups: list[list[Manual]] = [[] for _ in range(members)]
        for manual in sorted(manuals, key=lambda m: (-m.pages, m.file)):
            lightest = min(range(members), key=lambda index: (loads[index], index))
            groups[lightest].append(manual)
            loads[lightest] += manual.pages
        return [Batch(ascii_uppercase[index], tuple(group)) for index, group in enumerate(groups)]
