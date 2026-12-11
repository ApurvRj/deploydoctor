from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from app.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=1)
def get_embedding_model() -> "SentenceTransformer":
    """Load and cache Qwen/Qwen3-Embedding-0.6B via sentence-transformers."""
    from sentence_transformers import SentenceTransformer

    settings = get_settings()
    # Prefer cached weights first to avoid slow HF Hub HEAD checks on startup.
    try:
        return SentenceTransformer(
            settings.embedding_model,
            truncate_dim=settings.embedding_dim,
            processor_kwargs={"padding_side": "left"},
            local_files_only=True,
        )
    except OSError:
        return SentenceTransformer(
            settings.embedding_model,
            truncate_dim=settings.embedding_dim,
            processor_kwargs={"padding_side": "left"},
        )


def embed_query(text: str) -> list[float]:
    """Embed a CI/CD error query using Qwen3's retrieval query prompt."""
    model = get_embedding_model()
    vector = model.encode(
        text,
        prompt_name="query",
        normalize_embeddings=True,
    )
    return vector.tolist()


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Embed runbook or incident document chunks for indexing."""
    if not texts:
        return []
    model = get_embedding_model()
    vectors = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=len(texts) > 8,
    )
    return vectors.tolist()
