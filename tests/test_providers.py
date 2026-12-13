from __future__ import annotations

import math
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.config import get_settings
from app.embeddings import _l2_normalize, embed_query


def test_settings_skip_dotenv_and_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = get_settings()
    assert cfg.gemini_api_key == ""
    assert cfg.supabase_service_role_key == ""

    monkeypatch.setenv("GOOGLE_API_KEY", "test-google-key")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    get_settings.cache_clear()

    cfg2 = get_settings()
    assert cfg2.gemini_api_key == "test-google-key"
    assert cfg2.supabase_service_role_key == "sb_secret_test"


def test_l2_normalize_and_gemini_embedding_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    normed = _l2_normalize([3.0, 4.0])
    assert math.isclose(normed[0], 0.6, rel_tol=1e-6)
    assert math.isclose(normed[1], 0.8, rel_tol=1e-6)
    assert _l2_normalize([0.0, 0.0]) == [0.0, 0.0]

    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    fake_client = MagicMock()
    fake_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[3.0, 4.0])]
    )
    with patch("app.embeddings._get_genai_client", return_value=fake_client):
        vec = embed_query("helm yaml error")

    assert len(vec) == 2
    assert math.isclose(vec[0], 0.6, rel_tol=1e-6)
    assert math.isclose(vec[1], 0.8, rel_tol=1e-6)
