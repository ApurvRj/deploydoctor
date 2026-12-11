-- Enable pgvector extension in Supabase
CREATE EXTENSION IF NOT EXISTS vector;

-- Knowledge base table storing chunked runbooks and past incident RCAs
-- Uses 1024 dimensions to match Qwen/Qwen3-Embedding-0.6B
CREATE TABLE IF NOT EXISTS public.knowledge_docs (
    id BIGSERIAL PRIMARY KEY,
    doc_id TEXT UNIQUE NOT NULL,
    doc_type TEXT NOT NULL CHECK (doc_type IN ('runbook', 'incident')),
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    source_path TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding VECTOR(1024) NOT NULL,
    fts TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(content, ''))
    ) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- HNSW index for fast approximate cosine similarity search
CREATE INDEX IF NOT EXISTS knowledge_docs_embedding_hnsw_idx
    ON public.knowledge_docs
    USING hnsw (embedding vector_cosine_ops);

-- GIN index for lexical / error-code full-text search
CREATE INDEX IF NOT EXISTS knowledge_docs_fts_idx
    ON public.knowledge_docs
    USING gin (fts);

-- B-tree index for category pre-filtering
CREATE INDEX IF NOT EXISTS knowledge_docs_category_idx
    ON public.knowledge_docs (category);

-- Semantic + optional category-filtered & keyword-boosted retrieval RPC
CREATE OR REPLACE FUNCTION public.match_knowledge_docs(
    query_embedding VECTOR(1024),
    match_count INT DEFAULT 5,
    filter_category TEXT DEFAULT NULL,
    min_similarity FLOAT DEFAULT 0.0,
    query_text TEXT DEFAULT NULL
)
RETURNS TABLE (
    doc_id TEXT,
    doc_type TEXT,
    category TEXT,
    title TEXT,
    source_path TEXT,
    content TEXT,
    metadata JSONB,
    similarity FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        kd.doc_id,
        kd.doc_type,
        kd.category,
        kd.title,
        kd.source_path,
        kd.content,
        kd.metadata,
        (1 - (kd.embedding <=> query_embedding))::FLOAT AS similarity
    FROM public.knowledge_docs kd
    WHERE
        (filter_category IS NULL OR filter_category = '' OR kd.category = filter_category)
        AND (1 - (kd.embedding <=> query_embedding)) >= min_similarity
    ORDER BY
        -- Primary: cosine similarity, plus small lexical boost when query_text matches exact error tokens
        (
            (1 - (kd.embedding <=> query_embedding))
            + CASE
                WHEN query_text IS NOT NULL AND query_text <> ''
                THEN 0.15 * COALESCE(ts_rank(kd.fts, websearch_to_tsquery('english', query_text)), 0.0)
                ELSE 0.0
              END
        ) DESC
    LIMIT match_count;
END;
$$;

-- Ensure Supabase service_role (including sb_secret_... keys) has table, sequence, and RPC access
GRANT ALL ON TABLE public.knowledge_docs TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.knowledge_docs_id_seq TO service_role;
GRANT EXECUTE ON FUNCTION public.match_knowledge_docs(VECTOR(1024), INT, TEXT, FLOAT, TEXT) TO service_role;

