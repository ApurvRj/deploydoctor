---
title: Incident #1084 - Jest / Node Unit Tests Failed After Snapshot & Import Rename
category: test
doc_type: incident
---

## Incident Summary

On 2026-12-01, GitHub Actions `unit-tests` job failed with:
`FAIL src/components/__tests__/OrderCard.test.tsx` -> `Cannot find module '../../utils/currency' from 'src/components/OrderCard.tsx'`

## Root Cause

A file rename (`currency.ts` -> `formatCurrency.ts`) was committed without updating relative imports or running `npm test` before pushing.

## Resolution

1. Updated import paths in `OrderCard.tsx` and ran `npm test -- --watchAll=false` locally.
2. Enabled TypeScript typecheck (`tsc --noEmit`) in pre-commit / CI lint stage.
