from __future__ import annotations

from pathlib import Path
import sys
import traceback

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from app.api import app
except Exception as exc:
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    _err = str(exc)
    _tb = traceback.format_exc()
    app = FastAPI(title="DeployDoctor Startup Error")

    @app.api_route("/{full_path:path}", methods=["GET", "POST"])
    def startup_error(full_path: str = ""):
        return JSONResponse(
            status_code=500,
            content={"error": _err, "traceback": _tb},
        )

__all__ = ["app"]
