---
title: CI Test Stage Failure (Missing Test Environment Variable / Database Connection Refused)
category: test
doc_type: runbook
---

## Symptoms

Pipeline passes the build stage but fails during `pytest` or integration tests with:
- `psycopg.OperationalError: connection to server at "localhost" (127.0.0.1), port 5432 failed: Connection refused`
- Or `KeyError` / `ValidationError` for a test environment variable.

## Root Cause

The CI test job started `pytest` without a PostgreSQL service container (or before the service container passed its readiness healthcheck), or required test environment variables were not wired into the CI workflow `env:` block.

## Resolution Steps

1. Add a `services: postgres:` container with `options: >- --health-cmd pg_isready --health-interval 10s --health-retries 5` in the CI workflow.
2. Export `DATABASE_URL` pointing to the service container host/port in the test step `env:` block.
3. Run database migrations (e.g., `alembic upgrade head`) before invoking `pytest`.
