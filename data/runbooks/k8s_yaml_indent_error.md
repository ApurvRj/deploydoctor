---
title: Helm / Kubernetes YAML Parse Error (did not find expected key)
category: config/YAML
doc_type: runbook
---

## Symptoms

Pipeline fails during `helm upgrade` or `kubectl apply` with:
- `Error: UPGRADE FAILED: YAML parse error on <chart>/templates/deployment.yaml: error converting YAML to JSON: yaml: line <N>: did not find expected key`

## Root Cause

A Helm Go template expression (`{{ ... }}`) or manual edit introduced mismatched indentation, a missing space after `:`, or an unquoted colon/special character in `values-*.yaml` or `templates/*.yaml`.

## Resolution Steps

1. Render templates locally to inspect the generated YAML around the reported line:
   `helm template orders-api ./charts/orders-api -f charts/orders-api/values-staging.yaml --debug`
2. Check indentation on `nindent` / `indent` helpers (for example, `{{- toYaml .Values.resources | nindent 10 }}` vs `nindent 8`).
3. Verify keys containing colons or wildcards in `values-*.yaml` are quoted.
4. Run `helm lint ./charts/orders-api` in CI before the deploy stage.
