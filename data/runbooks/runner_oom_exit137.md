---
title: Container / CI Runner OOMKilled (Exit Code 137)
category: infra
doc_type: runbook
---

## Symptoms

Build or container execution aborts abruptly with:
- `The command '/bin/sh -c ...' returned a non-zero code: 137`
- `Exit code 137` / `Killed` / `OOMKilled` in Kubernetes pod events or CI runner logs.

## Root Cause

The process exceeded the container or CI runner cgroup memory limit (SIGKILL = 128 + 9 = 137), commonly triggered by parallel bundler workers (`webpack`/`vite`), JVM heap defaults, or unconstrained `cargo`/`go` build concurrency.

## Resolution Steps

1. Confirm memory exhaustion via `kubectl describe pod <pod>` (`Reason: OOMKilled`) or runner metrics.
2. Cap runtime memory and worker concurrency in CI (e.g., `NODE_OPTIONS="--max-old-space-size=3072"`, `MAVEN_OPTS="-Xmx2g"`, or `--jobs=2`).
3. Increase the CI runner size or Kubernetes pod `resources.limits.memory` / `requests.memory` in the deployment/runner spec.
