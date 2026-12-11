---
title: Docker / Node Dependency Build Failure (npm ERESOLVE & Lockfile Drift)
category: build
doc_type: runbook
---

## Symptoms

Pipeline fails during `docker build` or `npm ci` with:
- `npm error code ERESOLVE` / `npm error unable to resolve dependency tree`
- Or `npm ci` fails because `package.json` and `package-lock.json` are out of sync.

## Root Cause

A direct or transitive dependency version in `package.json` conflicts with peer dependencies, or `package-lock.json` was not regenerated after editing `package.json`.

## Resolution Steps

1. Run `npm install` locally to regenerate a consistent `package-lock.json` and commit the updated lockfile.
2. Inspect the conflicting peer dependency reported after `Conflicting peer dependency:` and align the version range in `package.json`.
3. Avoid adding `--legacy-peer-deps` permanently in the `Dockerfile` unless the upstream peer constraint is a known false positive.
4. Re-run `docker build --no-cache` in CI to ensure clean layer resolution.
