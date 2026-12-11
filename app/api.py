from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.schemas import RCAReport

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
SAMPLE_LOGS_DIR = APP_DIR.parent / "data" / "logs"

app = FastAPI(
    title="DeployDoctor API",
    description="CI/CD Failure Root Cause Analysis Agent",
    version="0.1.0",
)


def _serve_static_html(filename: str, fallback_title: str) -> HTMLResponse:
    """Serve a static HTML page from app/static or a clean fallback."""
    target = STATIC_DIR / filename
    if not target.exists():
        return HTMLResponse(
            f"<h1>{fallback_title}</h1><p>Visit <a href='/docs'>/docs</a>.</p>"
        )
    return HTMLResponse(target.read_text(encoding="utf-8"))


class DiagnoseRequest(BaseModel):
    raw_log: str = Field(min_length=1, description="Raw CI/CD failure log text.")
    pipeline_source: str | None = Field(
        default=None,
        description="Optional CI system hint (e.g. github_actions, jenkins, harness).",
    )


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return _serve_static_html("index.html", "DeployDoctor API")


@app.get("/info", response_class=HTMLResponse)
def info() -> HTMLResponse:
    return _serve_static_html("info.html", "DeployDoctor Project Info")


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
