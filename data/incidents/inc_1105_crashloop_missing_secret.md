---
title: Incident #1105 - CrashLoopBackOff Due to Missing Secrets / Env Config
category: deployment/verification
doc_type: incident
---

## Incident Summary

On 2026-12-06, Harness `Verify Deployment` failed because new pods entered `CrashLoopBackOff`:
`Back-off restarting failed container api in pod auth-svc-7d9c8b-xk2lp` and previous pod logs showed `KeyError: 'JWT_SIGNING_KEY'`.

## Root Cause

A newly added required environment variable `JWT_SIGNING_KEY` was referenced in `deployment.yaml` via `secretKeyRef`, or omitted from the Kubernetes `Secret` in the target namespace.

## Resolution

1. Inspect crashing container logs: `kubectl logs -l app=auth-svc -n <ns> --previous`.
2. Add the missing key to the Kubernetes `Secret` / ExternalSecret / SealedSecret in the target namespace before re-running rollout.
3. Add a deployment pre-flight check verifying all referenced `secretKeyRef` keys exist.
