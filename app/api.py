from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.schemas import RCAReport

APP_DIR = Path(__file__).resolve().parent
STATIC_INDEX = APP_DIR / "static" / "index.html"
SAMPLE_LOGS_DIR = APP_DIR.parent / "data" / "logs"

app = FastAPI(
    title="DeployDoctor API",
    description="CI/CD Failure Root Cause Analysis Agent",
    version="0.1.0",
)


class DiagnoseRequest(BaseModel):
    raw_log: str = Field(min_length=1, description="Raw CI/CD failure log text.")
    pipeline_source: str | None = Field(
        default=None,
        description="Optional CI system hint (e.g. github_actions, jenkins, harness).",
    )


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    if not STATIC_INDEX.exists():
        return HTMLResponse("<h1>DeployDoctor API</h1><p>Visit <a href='/docs'>/docs</a>.</p>")
    return HTMLResponse(STATIC_INDEX.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/samples")
def list_samples() -> list[dict[str, str]]:
    if not SAMPLE_LOGS_DIR.exists():
        return []
    return [
        {"name": path.name, "content": path.read_text(encoding="utf-8")}
        for path in sorted(SAMPLE_LOGS_DIR.glob("*.log"))
    ]


@app.post("/diagnose", response_model=RCAReport)
def diagnose(payload: DiagnoseRequest) -> RCAReport:
    try:
        from app.graph import run_rca

        return run_rca(
            raw_log=payload.raw_log,
            pipeline_source=payload.pipeline_source,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
