# DeployDoctor: CI/CD Failure RCA Agent

> An agentic AI assistant that diagnoses failed deployments, finds the root cause, and suggests a fix in seconds instead of hours.

![status](https://img.shields.io/badge/status-in%20progress-orange) ![python](https://img.shields.io/badge/python-3.11+-blue)

## Problem Statement

When a CI/CD pipeline fails, engineers spend hours scrolling through thousands of log lines, searching old tickets and runbooks, and pinging teammates. In large release pipelines this delays releases, inflates production-support effort, and repeats the same investigations for failures that were already solved before.

## Solution

DeployDoctor ingests a failed pipeline log, classifies the failure, retrieves similar past incidents and runbook steps (RAG), and returns a structured report: **root cause, confidence, suggested fix, and the evidence it used.**

## Architecture

```mermaid
flowchart LR
    A[Failed pipeline log] --> B[Log Parser<br/>trim and extract errors]
    B --> C[Classifier Node<br/>failure category]
    C --> D[Retriever Node<br/>pgvector search]
    D --> E[(Runbooks and<br/>past incidents)]
    E --> D
    D --> F[Diagnosis Node<br/>LLM reasoning]
    F --> G{Confidence<br/>high enough?}
    G -- Yes --> H[RCA Report<br/>cause, fix, evidence]
    G -- No --> I[Ask for more context<br/>or escalate]
    H --> J[FastAPI / Streamlit UI]
    I --> J
```

**Agent flow (LangGraph):**

1. **Parse:** strip noise, redact secrets, keep error blocks, stack traces, and the failing stage.
2. **Classify:** bucket the failure (`build`, `test`, `config/YAML`, `auth/RBAC`, `infra`, `deployment/verification`).
3. **Retrieve:** embed the error summary with `Qwen/Qwen3-Embedding-0.6B` and fetch top-k similar incidents and runbook sections from Supabase `pgvector`.
4. **Diagnose:** Gemini produces root cause, fix steps, and cites retrieved evidence.
5. **Gate:** low-confidence or poorly grounded results are flagged for human review instead of guessed.

## Tech Stack

| Layer | Choice |
|---|---|
| Agent orchestration | LangGraph |
| LLM | Gemini (via Google AI Studio) |
| Embeddings | `Qwen/Qwen3-Embedding-0.6B` (Hugging Face, 1024 dims) |
| Vector store | Supabase / PostgreSQL + `pgvector` |
| API | FastAPI |
| Demo UI | Streamlit |
| Eval | pytest + labelled failure set (`eval/cases.jsonl`) |

## Project Structure

```
deploydoctor/
├── app/
│   ├── config.py         # Environment configuration
│   ├── schemas.py        # Pydantic models & graph state
│   ├── llm.py            # Gemini structured-output LLM helper
│   ├── embeddings.py     # Qwen3-Embedding-0.6B wrapper
│   ├── db.py             # Supabase pgvector client
│   ├── graph.py          # LangGraph workflow
│   ├── nodes/            # parse, classify, retrieve, diagnose
│   ├── prompts/          # system and task prompts
│   └── api.py            # FastAPI endpoints
├── data/
│   ├── incidents/        # past incident postmortems used for RAG
│   ├── logs/             # sample failed pipeline logs (GitHub Actions, Jenkins, Harness)
│   └── runbooks/         # fix guides used for RAG
├── eval/
│   ├── cases.jsonl       # labelled failures (log, true cause)
│   └── run_eval.py       # accuracy and latency report
├── scripts/
│   └── ingest.py         # chunk & embed runbooks and incidents into Supabase
├── supabase/
│   └── migrations/       # pgvector schema & RPC functions
├── tests/
│   ├── test_graph.py
│   └── test_parse.py
├── ui/
│   └── streamlit_app.py
├── .env.example
├── requirements.txt
└── README.md
```

## Getting Started

1. **Create a Python 3.11+ virtual environment and install dependencies:**

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

2. **Configure environment variables:**

```bash
cp .env.example .env
# Fill in GEMINI_API_KEY, SUPABASE_URL, and SUPABASE_SECRET_KEY (or SUPABASE_SERVICE_ROLE_KEY)
```

3. **Set up Supabase pgvector:**

Run [001_init_pgvector.sql](supabase/migrations/001_init_pgvector.sql) in your Supabase SQL Editor.

4. **Ingest runbooks & past incidents, then start the API and UI:**

```bash
python scripts/ingest.py
uvicorn app.api:app --reload
streamlit run ui/streamlit_app.py
```

## Example Output

```json
{
  "failure_category": "config/YAML",
  "failing_stage": "Deploy to staging cluster",
  "root_cause": "<what the agent found>",
  "confidence": 0.90,
  "needs_human_review": false,
  "suggested_fix": ["<step 1>", "<step 2>"],
  "yaml_patch": "<optional YAML fix snippet for config/YAML failures>",
  "evidence": ["<runbook or incident reference>"]
}
```

## Evaluation

Measured across **21 labelled CI/CD failure cases** (`eval/cases.jsonl`) covering GitHub Actions, Jenkins, and Harness logs with `12` indexed chunks (`6` runbooks + `6` past incidents) using `Qwen/Qwen3-Embedding-0.6B` and `gemini-3.5-flash-lite`:

| Metric | Result |
|---|---|
| Failure category accuracy | **21 / 21** (100%) |
| Confidence gate accuracy (`needs_human_review`) | **21 / 21** (100%) |
| Fix / root-cause keyword match | **18 / 18** (100%) |
| Avg. diagnosis latency | **5.41s** |

Run the evaluation suite yourself:

```bash
python eval/run_eval.py
pytest -v
```

## Business Impact

- Faster root-cause analysis, lower mean time to resolve (MTTR)
- Fewer repeated investigations through reusable runbook and incident knowledge
- Less on-call and production-support effort, with human escalation on low-confidence failures

## Roadmap

- [x] Parse logs from Harness, Jenkins, and GitHub Actions (with secret redaction)
- [x] Ingest runbooks and past incidents into Supabase `pgvector` + `tsvector` hybrid search
- [x] LangGraph workflow with grounded confidence gate
- [x] FastAPI backend & Streamlit demo UI
- [x] 21-case evaluation set and benchmark results
- [x] Auto-suggest YAML patch snippets for `config/YAML` failures
- [ ] Slack / Teams alert integration

## Author

**Apurv Raj**: AI/ML Engineer | [LinkedIn](#) | [GitHub](#) | [Portfolio](#)
