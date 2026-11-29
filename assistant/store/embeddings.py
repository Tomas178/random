"""fastembed's bge-small as a Chroma embedding function.

Chroma only ships a *sparse* FastEmbed function, so the dense one is ours. Always pass it
explicitly: Chroma's default model is also 384-dimensional, so the mistake would be silent.
"""

from __future__ import annotations

from typing import Any

from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.utils.embedding_functions import register_embedding_function


@register_embedding_function
class FastEmbedEmbeddingFunction(EmbeddingFunction[Documents]):
    """bge-small-en-v1.5 through fastembed: passages and queries use their own embed paths."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", batch_size: int = 64) -> None:
        self.model_name = model_name
        self.batch_size = batch_size
        self._model: Any = None

    @property
    def model(self) -> Any:
        if self._model is None:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.model_name)
        return self._model

    def __call__(self, input: Documents) -> Embeddings:
        return list(self.model.passage_embed(list(input), batch_size=self.batch_size))

    def embed_query(self, input: Documents) -> Embeddings:
        return list(self.model.query_embed(list(input)))

    @staticmethod
    def name() -> str:
        return "zos_fastembed"

    def default_space(self) -> str:  # type: ignore[override]
        return "cosine"

    def supported_spaces(self) -> list[str]:  # type: ignore[override]
        return ["cosine", "l2", "ip"]

    def get_config(self) -> dict[str, Any]:
        return {"model_name": self.model_name, "batch_size": self.batch_size}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> FastEmbedEmbeddingFunction:
        return FastEmbedEmbeddingFunction(**config)
