---
title: Incident #1042 - Prod Helm Rollout Blocked by Missing Values Key
category: config/YAML
doc_type: incident
---

## Incident Summary

On 2026-11-18, `checkout-api` production deployment failed in Harness during `Helm Deploy` with:
`Error: template: checkout-api/templates/ingress.yaml:18:24: executing "checkout-api/templates/ingress.yaml" at <.Values.ingress.tls.secretName>: nil pointer evaluating interface {}.secretName`

## Root Cause

`values-prod.yaml` omitted the `ingress.tls` block after a chart refactor, causing Go template dereferencing to fail.

## Resolution

1. Added guarded `{{- if and .Values.ingress.tls .Values.ingress.tls.secretName }}` check in `templates/ingress.yaml`.
2. Added `values-prod.yaml` schema validation via `values.schema.json` in CI.
