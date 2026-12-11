---
title: Incident #1058 - Python Wheel Build Failed on Missing System Build Headers
category: build
doc_type: incident
---

## Incident Summary

On 2026-11-22, `billing-worker` Docker build failed during `pip install -r requirements.txt` with:
`error: command 'gcc' failed: No such file or directory` / `Failed building wheel for psycopg2`

## Root Cause

Base image switched from `python:3.11` to `python:3.11-slim`, removing `gcc` and `libpq-dev` needed to compile `psycopg2` from source.

## Resolution

1. Switched dependency to `psycopg[binary]` (or `psycopg2-binary`), or installed `gcc` and `libpq-dev` in the builder stage of a multi-stage `Dockerfile`.
