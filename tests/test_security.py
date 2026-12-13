from __future__ import annotations

import hashlib
import hmac
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.api import app
from app.config import get_settings
from app.schemas import FailureCategory, RCAReport
from app.security import (
    create_jwt,
    hash_password,
    sanitize_log_filename,
    verify_jwt,
    verify_password,
)


def _dummy_report() -> RCAReport:
    return RCAReport(
        failure_category=FailureCategory.CONFIG_YAML,
        failing_stage="Deploy",
        root_cause="Invalid YAML key",
        confidence=0.9,
        needs_human_review=False,
        suggested_fix=["Fix indentation"],
        evidence=["data/runbooks/k8s_yaml_indent_error.md#chunk-0"],
    )


def test_security_headers_and_admin_interception(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-key")
    get_settings.cache_clear()
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    assert home.headers["x-content-type-options"] == "nosniff"
    assert home.headers["x-frame-options"] == "DENY"
    assert home.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'none'" in home.headers["content-security-policy"]

    admin_no_auth = client.get("/admin/status")
    assert admin_no_auth.status_code == 401
    assert admin_no_auth.headers["cache-control"] == "no-store"


def test_admin_route_accepts_admin_and_rejects_user(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "test-jwt-secret-key"
    monkeypatch.setenv("JWT_SECRET", secret)
    get_settings.cache_clear()
    client = TestClient(app)

    admin_token = create_jwt({"sub": "apurv", "role": "admin"}, secret)
    user_token = create_jwt({"sub": "viewer", "role": "user"}, secret)

    ok_resp = client.get(
        "/admin/status",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "authorized"
    assert ok_resp.json()["subject"] == "apurv"

    forbidden_resp = client.get(
        "/admin/status",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert forbidden_resp.status_code == 403


def test_cors_origin_verification() -> None:
    client = TestClient(app)

    allowed = client.options(
        "/diagnose",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:8000"

    blocked = client.options(
        "/diagnose",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in blocked.headers


def test_jwt_password_and_filename_guards() -> None:
    secret = "unit-test-secret"
    token = create_jwt({"sub": "ci-bot", "role": "admin"}, secret, expires_in_seconds=60)
    claims = verify_jwt(token, secret)
    assert claims["sub"] == "ci-bot"

    expired = create_jwt({"sub": "ci-bot"}, secret, expires_in_seconds=-5)
    with pytest.raises(Exception):
        verify_jwt(expired, secret)

    pw_hash = hash_password("S3cur3!DeployDoctor", iterations=10_000)
    assert verify_password("S3cur3!DeployDoctor", pw_hash) is True
    assert verify_password("wrong-password", pw_hash) is False

    assert sanitize_log_filename("build_run-12.log") == "build_run-12.log"
    for bad in ("../.env", "/etc/passwd", "bad\x00.log", ".hidden.log", "payload.exe"):
        with pytest.raises(ValueError):
            sanitize_log_filename(bad)


def test_json_upload_validation_and_honeypot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_REQUEST_BYTES", "2048")
    get_settings.cache_clear()
    client = TestClient(app)

    blank = client.post("/diagnose", json={"raw_log": "   \n  "})
    assert blank.status_code == 422

    bad_file = client.post(
        "/diagnose",
        json={"raw_log": "ERROR: failed", "filename": "../../.env"},
    )
    assert bad_file.status_code == 422

    honeypot = client.post(
        "/diagnose",
        json={"raw_log": "ERROR: failed", "website": "https://spam.example"},
    )
    assert honeypot.status_code == 400

    oversized = client.post(
        "/diagnose",
        content=b'{"raw_log": "' + (b"x" * 3000) + b'"}',
        headers={"Content-Type": "application/json"},
    )
    assert oversized.status_code == 413


def test_webhook_signature_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "webhook-hmac-secret"
    monkeypatch.setenv("WEBHOOK_SECRET", secret)
    get_settings.cache_clear()
    client = TestClient(app)

    body = json.dumps({"raw_log": "Error: exit code 1", "pipeline_source": "github_actions"}).encode("utf-8")
    valid_sig = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()

    missing_sig = client.post("/webhooks/ci", content=body)
    assert missing_sig.status_code == 401

    bad_sig = client.post(
        "/webhooks/ci",
        content=body,
        headers={"X-Hub-Signature-256": "sha256=" + ("0" * 64)},
    )
    assert bad_sig.status_code == 403

    with patch("app.graph.run_rca", return_value=_dummy_report()):
        ok_resp = client.post(
            "/webhooks/ci",
            content=body,
            headers={"X-Hub-Signature-256": valid_sig},
        )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["failure_category"] == "config/YAML"
