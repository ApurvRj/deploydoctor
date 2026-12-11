# DeployDoctor Execution Flow

This document describes the end-to-end data and agent execution flow across **ingestion**, **online RCA (LangGraph)**, **hybrid retrieval (Supabase `pgvector` + FTS)**, and **UI/API delivery**.

---

## 1. High-Level Architecture Flow

```mermaid
flowchart TD
    subgraph Offline["Offline Ingestion (scripts/ingest.py)"]
        R["data/runbooks/*.md"] --> P1["parse_markdown_doc + chunk_text"]
        I["data/incidents/*.md"] --> P1
        P1 --> E1["embed_documents()\nQwen/Qwen3-Embedding-0.6B (1024-dim)"]
        E1 --> DB1[("Supabase public.knowledge_docs\nVECTOR(1024) + TSVECTOR")]
    end

    subgraph Online["Online Diagnosis (FastAPI -> LangGraph)"]
        UI["Streamlit UI (ui/streamlit_app.py)"] -->|"POST /diagnose"| API["FastAPI (app/api.py -> run_rca)"]
        API --> N1["1. parse_node\n(app/nodes/parse.py)"]
        N1 --> N2["2. classify_node\n(app/nodes/classify.py)"]
        N2 --> N3["3. retrieve_node\n(app/nodes/retrieve.py)"]
        DB1 <-->|"match_knowledge_docs RPC"| N3
        N3 --> N4["4. diagnose_node\n(app/nodes/diagnose.py)"]
        N4 --> G{"Confidence Gate\n_route_confidence_gate"}
        G -->|"needs_human_review = False"| F["5a. finalize_report_node"]
        G -->|"needs_human_review = True"| ESC["5b. escalate_node"]
        F --> OUT["RCAReport JSON"]
        ESC --> OUT
        OUT --> API
        API --> UI
    end
```

---

## 2. Offline Knowledge Ingestion Flow (`scripts/ingest.py`)

1. **Discover Markdown Sources:** Scans `data/runbooks/` and `data/incidents/` recursively for `*.md` files.
2. **Parse Frontmatter & Chunk (`parse_markdown_doc`, `chunk_text`):**
   - Reads optional YAML-style frontmatter (`title`, `category`, `doc_type`: `runbook` or `incident`).
   - Splits body text along paragraph boundaries into overlapping chunks (`max_chars=1800`, `overlap_chars=200`), assigning deterministic IDs (`<relative_path>#chunk-<idx>`).
3. **Embed (`app/embeddings.py -> embed_documents`):**
   - Loads `Qwen/Qwen3-Embedding-0.6B` (cached locally via `local_files_only=True` when present, `truncate_dim=1024`, left-padded tokenization).
   - Normalizes vectors (`normalize_embeddings=True`) for cosine similarity.
4. **Upsert (`app/db.py -> upsert_knowledge_docs`):**
   - Upserts records into `public.knowledge_docs` on `doc_id`.
   - Postgres automatically maintains the `fts` generated `tsvector` column and indexes both `embedding` (HNSW `vector_cosine_ops`) and `fts` (GIN).

---

## 3. Online LangGraph RCA Flow (`app/graph.py`)

Shared state (`AgentState` in `app/schemas.py`) flows sequentially through 4 core nodes and 1 conditional branch:

```mermaid
sequenceDiagram
    participant Client as Streamlit / Client
    participant API as FastAPI (/diagnose)
    participant Parse as parse_node
    participant Classify as classify_node (Gemini)
    participant Retrieve as retrieve_node (Qwen3 + pgvector)
    participant Diagnose as diagnose_node (Gemini)
    participant Gate as Gate (finalize / escalate)

    Client->>API: POST /diagnose {raw_log, pipeline_source}
    API->>Parse: AgentState(raw_log)
    Parse-->>Classify: ParsedLog(failing_stage, error_summary, redacted_secrets_count)
    Classify-->>Retrieve: FailureCategory + reasoning
    Retrieve-->>Diagnose: top-k RetrievedDoc[] (with cosine similarity)
    Diagnose-->>Gate: DiagnosisLLMOutput + needs_human_review
    Gate-->>API: RCAReport
    API-->>Client: JSON response
```

### Step-by-Step Node Details

1. **`parse_node` (`app/nodes/parse.py -> parse_log_text`)**
   - Pure Python, deterministic (zero LLM cost).
   - `strip_ansi()` removes terminal escape sequences.
   - `redact_secrets()` masks Bearer tokens, GitHub PATs (`ghp_...`, `github_pat_...`), AWS keys (`AKIA...`), `sk-...` API keys, and credential assignments (`password=`, `token=`, `secret=`, `api_key=`).
   - Strips leading ISO timestamps before matching stage headers across GitHub Actions (`##[group]...`), Jenkins (`[Pipeline] stage (...)`), Harness (`Executing step [...]` / `Failed step [...]`), and generic `Stage:`/`Step:`/`Job:` markers.
   - Extracts merged context windows (`before=3`, `after=8` lines) around error/stack-trace signals (falling back to the last 60 lines if no explicit error token matches), capped at `140` lines / `8000` chars.

2. **`classify_node` (`app/nodes/classify.py`)**
   - Calls `gemini-3.5-flash-lite` via `get_structured_llm(ClassificationResult)` (`method="json_schema"`).
   - Buckets the failure into `FailureCategory`: `build`, `test`, `config/YAML`, `auth/RBAC`, `infra`, `deployment/verification`, or `unknown`.

3. **`retrieve_node` (`app/nodes/retrieve.py`)**
   - Embeds `Stage + Category + error_summary` using `embed_query()` with `prompt_name="query"` and `normalize_embeddings=True`.
   - Calls Supabase RPC `match_knowledge_docs` (`app/db.py -> search_knowledge_docs`) with `match_count=TOP_K` (`5`), filtered by `failure_category` (unless `unknown`).
   - Ranks results by cosine similarity `1 - (embedding <=> query_embedding)` plus a `0.15 * ts_rank(...)` lexical boost when `error_summary[:500]` matches Postgres `fts` tokens.
   - If the category-filtered search returns 0 rows, automatically retries without the category filter.

4. **`diagnose_node` (`app/nodes/diagnose.py`)**
   - Sends `failure_category`, `failing_stage`, `error_summary`, and formatted retrieved chunks (`[doc_id]`, `doc_type`, `similarity`, `content`) to `gemini-3.5-flash-lite` using `DiagnosisLLMOutput`.
   - Produces `root_cause`, `confidence` (`0.0–1.0`), `suggested_fix`, `evidence`, optional `clarifying_questions`, and optional `yaml_patch` (for `config/YAML` failures).
   - Evaluates the **Confidence Gate**:
     ```python
     needs_review = (
         diagnosis.confidence < settings.min_confidence           # default 0.65
         or top_similarity < settings.min_retrieval_similarity  # default 0.45
         or not docs
     )
     ```

5. **Conditional Routing (`_route_confidence_gate` in `app/graph.py`)**
   - `needs_human_review == False` -> **`finalize_report_node`**: returns `RCAReport` marked auto-approved (`needs_human_review=False`, `clarifying_questions=[]`).
   - `needs_human_review == True` -> **`escalate_node`**: returns `RCAReport` flagged for human review (`needs_human_review=True`) with `clarifying_questions` so the agent escalates instead of guessing on ungrounded/unseen failures.
