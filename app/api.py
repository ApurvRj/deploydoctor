from __future__ import annotations

import json
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings
from app.schemas import RCAReport
from app.security import (
    PayloadSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    require_admin,
    sanitize_log_filename,
    verify_webhook_signature,
)

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
SAMPLE_LOGS_DIR = APP_DIR.parent / "data" / "logs"

settings = get_settings()

app = FastAPI(
    title="DeployDoctor API",
    description="CI/CD Failure Root Cause Analysis Agent",
    version="0.1.0",
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(PayloadSizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Hub-Signature-256"],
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
    raw_log: str = Field(
        min_length=1,
        max_length=200_000,
        description="Raw CI/CD failure log text.",
    )
    pipeline_source: str | None = Field(
        default=None,
        max_length=64,
        description="Optional CI system hint (e.g. github_actions, jenkins, harness).",
    )
    filename: str | None = Field(
        default=None,
        max_length=128,
        description="Optional uploaded log filename.",
    )
    website: str = Field(
        default="",
        description="Honeypot field; must remain empty.",
    )

    @field_validator("raw_log")
    @classmethod
    def _reject_blank_log(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("raw_log must contain non-whitespace log text.")
        return value

    @field_validator("filename")
    @classmethod
    def _validate_filename(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        return sanitize_log_filename(value)


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return _serve_static_html("index.html", "DeployDoctor API")


@app.get("/info", response_class=HTMLResponse)
def info() -> HTMLResponse:
    return _serve_static_html("info.html", "DeployDoctor Project Info")


@app.get("/icon.svg")
@app.get("/favicon.ico")
def icon() -> Response:
    icon_path = STATIC_DIR / "icon.svg"
    if not icon_path.exists():
        raise HTTPException(status_code=404, detail="Icon not found.")
    return Response(content=icon_path.read_text(encoding="utf-8"), media_type="image/svg+xml")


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


@app.get("/admin/status")
def admin_status(claims: dict = Depends(require_admin)) -> dict[str, object]:
    cfg = get_settings()
    return {
        "status": "authorized",
        "subject": claims.get("sub", "admin"),
        "embedding_provider": cfg.embedding_provider,
        "gemini_model": cfg.gemini_model,
    }


@app.post("/diagnose", response_model=RCAReport)
def diagnose(payload: DiagnoseRequest) -> RCAReport:
    if payload.website:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid request.",
        )
    try:
        from app.graph import run_rca

        return run_rca(
            raw_log=payload.raw_log,
            pipeline_source=payload.pipeline_source,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/webhooks/ci", response_model=RCAReport)
async def ci_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
) -> RCAReport:
    raw_body = await request.body()
    verify_webhook_signature(
        raw_body, x_hub_signature_256, get_settings().webhook_secret
    )
    try:
        data = json.loads(raw_body)
        payload = DiagnoseRequest(**data)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid webhook payload: {exc}",
        ) from exc

    from app.graph import run_rca

    return run_rca(
        raw_log=payload.raw_log,
        pipeline_source=payload.pipeline_source,
    )
