from __future__ import annotations

from functools import lru_cache
from typing import Any

from supabase import Client, create_client

from app.config import get_settings
from app.schemas import FailureCategory, RetrievedDoc


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """Create and cache a Supabase client using service role credentials."""
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise ValueError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in environment / .env"
        )
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def upsert_knowledge_docs(records: list[dict[str, Any]]) -> None:
    """Upsert chunked runbook or incident records into Supabase."""
    if not records:
        return
    client = get_supabase_client()
    client.table("knowledge_docs").upsert(records, on_conflict="doc_id").execute()


def search_knowledge_docs(
    query_embedding: list[float],
    *,
    match_count: int = 5,
    category: FailureCategory | None = None,
    min_similarity: float = 0.0,
    query_text: str | None = None,
) -> list[RetrievedDoc]:
    """Query Supabase pgvector via the match_knowledge_docs RPC."""
    client = get_supabase_client()
    filter_category = (
        category.value
        if category and category != FailureCategory.UNKNOWN
        else None
    )
    payload: dict[str, Any] = {
        "query_embedding": query_embedding,
        "match_count": match_count,
        "filter_category": filter_category,
        "min_similarity": min_similarity,
        "query_text": query_text,
    }
    response = client.rpc("match_knowledge_docs", payload).execute()
    rows = response.data or []
    return [RetrievedDoc(**row) for row in rows]
