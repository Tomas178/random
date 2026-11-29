"""Token counting with bge-small's own tokenizer, so chunk sizes match what the embedder reads."""

from __future__ import annotations

from functools import cached_property
from typing import Any, Protocol


class TokenCounting(Protocol):
    """What chunkers need from a tokenizer (tests pass a word-count stand-in)."""

    def count(self, text: str) -> int: ...

    def windows(self, text: str, size: int, overlap: int) -> list[str]: ...


class TokenCounter:
    """bge-small's own tokenizer, so chunk sizes match what the embedder reads."""

    def __init__(self, model_name: str, revision: str | None = None) -> None:
        self.model_name = model_name
        self.revision = revision  # a pinned Hugging Face commit: the same tokenizer for everyone, every time

    @cached_property
    def tokenizer(self) -> Any:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(self.model_name, revision=self.revision)
        tokenizer.model_max_length = 10**9  # we count long texts on purpose; silence the length warning
        return tokenizer

    def count(self, text: str) -> int:
        return len(self.tokenizer.tokenize(text))

    def windows(self, text: str, size: int, overlap: int) -> list[str]:
        """Cut `text` into windows of at most `size` tokens, overlapping by `overlap` tokens."""
        if not text.strip():
            return []
        offsets = self.tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
        if len(offsets) <= size:
            return [text.strip()]
        step = max(size - overlap, 1)
        windows = []
        for start in range(0, len(offsets), step):
            end = min(start + size, len(offsets))
            windows.append(text[offsets[start][0] : offsets[end - 1][1]].strip())
            if end == len(offsets):
                break
        return [w for w in windows if w]
