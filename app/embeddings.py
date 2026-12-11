from __future__ import annotations

from functools import lru_cache
import math
from typing import TYPE_CHECKING

from app.config import get_settings

if TYPE_CHECKING:
    from google import genai
    from sentence_transformers import SentenceTransformer


def _l2_normalize(vector: list[float]) -> list[float]:
    """Normalize an embedding vector to unit L2 length for cosine similarity."""
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0.0:
        return vector
    return [x / norm for x in vector]


@lru_cache(maxsize=1)
def _get_genai_client() -> "genai.Client":
    from google import genai

    settings = get_settings()
    if not settings.gemini_api_key:
        raise ValueError(
            "GEMINI_API_KEY (or GOOGLE_API_KEY) must be set in environment / .env"
        )
    return genai.Client(api_key=settings.gemini_api_key)


@lru_cache(maxsize=1)
def get_embedding_model() -> "SentenceTransformer":
    """Load and cache a local SentenceTransformer model when using huggingface."""
    from sentence_transformers import SentenceTransformer

    settings = get_settings()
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


def _embed_gemini(texts: list[str], *, task_type: str) -> list[list[float]]:
    from google.genai import types

    settings = get_settings()
    client = _get_genai_client()
    response = client.models.embed_content(
        model=settings.embedding_model,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=settings.embedding_dim,
        ),
    )
    return [_l2_normalize(list(emb.values)) for emb in response.embeddings]


def embed_query(text: str) -> list[float]:
    """Embed a CI/CD error query using the configured embedding provider."""
    settings = get_settings()
    if settings.embedding_provider.lower() == "gemini":
        return _embed_gemini([text], task_type="RETRIEVAL_QUERY")[0]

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
    settings = get_settings()
    if settings.embedding_provider.lower() == "gemini":
        return _embed_gemini(texts, task_type="RETRIEVAL_DOCUMENT")

    model = get_embedding_model()
    vectors = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=len(texts) > 8,
    )
    return vectors.tolist()
