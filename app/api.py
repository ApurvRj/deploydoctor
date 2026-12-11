from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.graph import run_rca
from app.schemas import RCAReport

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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/diagnose", response_model=RCAReport)
def diagnose(payload: DiagnoseRequest) -> RCAReport:
    try:
        return run_rca(
            raw_log=payload.raw_log,
            pipeline_source=payload.pipeline_source,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
