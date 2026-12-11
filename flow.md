# DeployDoctor Execution Flow

![DeployDoctor Visual Architecture Flow](docs/flow_diagram.png)

This document describes the end-to-end data and agent execution flow across **ingestion**, **online RCA (LangGraph)**, **hybrid retrieval (Supabase `pgvector` + FTS)**, and **Vercel Web UI / API delivery**.

---

## 1. Color-Coded Pipeline Flowchart

```mermaid
flowchart TD
    classDef input fill:#1e293b,stroke:#64748b,color:#f8fafc
    classDef parse fill:#0c4a6e,stroke:#38bdf8,color:#e0f2fe
    classDef llm fill:#3b0764,stroke:#a78bfa,color:#f3e8ff
    classDef db fill:#064e3b,stroke:#34d399,color:#ecfdf5
    classDef gate fill:#172554,stroke:#60a5fa,color:#eff6ff
    classDef pass fill:#065f46,stroke:#34d399,color:#ecfdf5
    classDef warn fill:#451a03,stroke:#fbbf24,color:#fef3c7

    subgraph Offline["Offline Knowledge Ingestion (scripts/ingest.py)"]
        R["data/runbooks/*.md"]:::input --> CHK["parse_markdown_doc + chunk_text"]:::parse
        I["data/incidents/*.md"]:::input --> CHK
        CHK --> EMB["embed_documents()\ngemini-embedding-001 (1024-dim)"]:::llm
        EMB --> DB[("Supabase public.knowledge_docs\nVECTOR(1024) + TSVECTOR")]:::db
    end

    subgraph Online["Online Diagnosis (Vercel / FastAPI -> LangGraph)"]
        UI["Web UI (/) or Streamlit"]:::input -->|"POST /diagnose"| API["FastAPI (app/api.py -> run_rca)"]:::input
        API --> N1["1. parse_node\nstrip ANSI, redact secrets, extract error windows"]:::parse
        N1 --> N2["2. classify_node\nGemini 3.5 Flash Lite -> FailureCategory"]:::llm
        N2 --> N3["3. retrieve_node\n1024-dim query embed + hybrid pgvector RPC"]:::db
        DB <-->|"match_knowledge_docs"| N3
        N3 --> N4["4. diagnose_node\nGemini RCA + yaml_patch + confidence"]:::llm
        N4 --> G{"Confidence Gate\nconf >= 0.65 & top_sim >= 0.45"}:::gate
        G -->|"Pass"| F["5a. finalize_report_node\nAuto-Approved RCAReport"]:::pass
        G -->|"Escalate"| ESC["5b. escalate_node\nHuman Review + Clarifying Questions"]:::warn
        F --> OUT["RCAReport JSON"]:::input
        ESC --> OUT
        OUT --> API
        API --> UI
    end
```

---

## 2. Agent State Lifecycle (`AgentState`)

```mermaid
stateDiagram-v2
    [*] --> Parse: raw_log
    Parse --> Classify: ParsedLog (stage, error_summary, redacted_secrets_count)
    Classify --> Retrieve: failure_category + classification_reasoning
    Retrieve --> Diagnose: RetrievedDoc[] (top_k=5, similarity)
    Diagnose --> GateCheck: DiagnosisLLMOutput + needs_human_review
    GateCheck --> Finalize: needs_human_review == False
    GateCheck --> Escalate: needs_human_review == True
    Finalize --> [*]: RCAReport (Auto-Approved)
    Escalate --> [*]: RCAReport (Human Review Needed)
```

---

## 3. Sequence Diagram (API to Agent Nodes)

```mermaid
sequenceDiagram
    participant Client as Web UI / Client
    participant API as FastAPI (/diagnose)
    participant Parse as parse_node
    participant Classify as classify_node (Gemini)
    participant Retrieve as retrieve_node (Embeddings + pgvector)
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

---

## 4. Offline Knowledge Ingestion Flow (`scripts/ingest.py`)

1. **Discover Markdown Sources:** Scans `data/runbooks/` and `data/incidents/` recursively for `*.md` files.
2. **Parse Frontmatter & Chunk (`parse_markdown_doc`, `chunk_text`):**
   - Reads optional YAML-style frontmatter (`title`, `category`, `doc_type`: `runbook` or `incident`).
   - Splits body text along paragraph boundaries into overlapping chunks (`max_chars=1800`, `overlap_chars=200`), assigning deterministic IDs (`<relative_path>#chunk-<idx>`).
3. **Embed (`app/embeddings.py -> embed_documents`):**
   - Uses `gemini-embedding-001` (`output_dimensionality=1024`, `task_type="RETRIEVAL_DOCUMENT"`, L2-normalized) by default for Vercel compatibility, or `Qwen/Qwen3-Embedding-0.6B` locally when `EMBEDDING_PROVIDER=huggingface`.
4. **Upsert (`app/db.py -> upsert_knowledge_docs`):**
   - Upserts records into `public.knowledge_docs` on `doc_id`.
   - Postgres automatically maintains the `fts` generated `tsvector` column and indexes both `embedding` (HNSW `vector_cosine_ops`) and `fts` (GIN).

---

## 5. Step-by-Step Online Node Details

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
   - Embeds `Stage + Category + error_summary` using `embed_query()` (`task_type="RETRIEVAL_QUERY"` for Gemini, or `prompt_name="query"` for Qwen3) and L2-normalizes to 1024 dims.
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
