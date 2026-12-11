from __future__ import annotations

from app.config import get_settings
from app.db import search_knowledge_docs
from app.embeddings import embed_query
from app.schemas import AgentState


def retrieve_node(state: AgentState) -> AgentState:
    """Embed the parsed error summary and retrieve top-k docs from Supabase pgvector."""
    settings = get_settings()
    parsed = state["parsed_log"]
    category = state.get("failure_category")

    query_text = (
        f"Stage: {parsed.failing_stage or 'unknown'}\n"
        f"Category: {category.value if category else 'unknown'}\n"
        f"{parsed.error_summary}"
    )
    query_embedding = embed_query(query_text)

    docs = search_knowledge_docs(
        query_embedding,
        match_count=settings.top_k,
        category=category,
        min_similarity=0.0,
        query_text=parsed.error_summary[:500],
    )

    # Fallback: if category filter returned nothing, retry across all categories.
    if not docs and category is not None:
        docs = search_knowledge_docs(
            query_embedding,
            match_count=settings.top_k,
            category=None,
            min_similarity=0.0,
            query_text=parsed.error_summary[:500],
        )

    return {"retrieved_docs": docs}
