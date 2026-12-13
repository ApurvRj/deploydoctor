from __future__ import annotations

import os
import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def _isolate_env_settings(monkeypatch: pytest.MonkeyPatch):
    """Isolate unit tests from local .env secrets."""
    monkeypatch.setenv("DEPLOYDOCTOR_SKIP_DOTENV", "1")
    for key in (
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "JWT_SECRET",
        "WEBHOOK_SECRET",
    ):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
