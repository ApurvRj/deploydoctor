---
title: Incident #1093 - CI Runner Disk Full (No Space Left on Device)
category: infra
doc_type: incident
---

## Incident Summary

On 2026-12-04, Docker build and artifact upload failed with:
`ERROR: failed to solve: write /var/lib/docker/tmp/...: no space left on device`

## Root Cause

Accumulated Docker BuildKit cache layers and previous workspace artifacts filled the 14 GB ephemeral runner root volume.

## Resolution

1. Added `docker builder prune -af --filter "until=24h"` and `rm -rf ~/.cache` before large multi-stage builds, or enabled BuildKit cache limits (`--mount=type=cache`).
2. Free disk space on GitHub-hosted runners (`jlumbroso/free-disk-space` or removing unused toolchains like `/opt/hostedtoolcache` / Android SDKs when not needed).
