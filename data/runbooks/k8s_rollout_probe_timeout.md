---
title: Kubernetes Rollout Timeout & Readiness Probe Failure
category: deployment/verification
doc_type: runbook
---

## Symptoms

Deployment stage hangs and fails during rollout verification with:
- `error: deployment "checkout-svc" exceeded its progress deadline`
- `Readiness probe failed: Get "http://10.42.0.19:8080/healthz": dial tcp 10.42.0.19:8080: connect: connection refused`
- Pods enter `CrashLoopBackOff` or stay `0/1 Ready`.

## Root Cause

The application is listening on a different port or path than the Kubernetes `readinessProbe` (`containerPort` / `httpGet.port` mismatch), or startup takes longer than `initialDelaySeconds + failureThreshold * periodSeconds`.

## Resolution Steps

1. Inspect pod status and events:
   `kubectl describe pod -l app=checkout-svc -n staging` and `kubectl logs -l app=checkout-svc -n staging --previous`
2. Verify the app listen port (`PORT` env var / `--port` flag) matches `spec.template.spec.containers[].ports[].containerPort` and `readinessProbe.httpGet.port`.
3. Add a `startupProbe` or increase `readinessProbe.initialDelaySeconds` if the app needs extra warm-up time before serving `/healthz`.
