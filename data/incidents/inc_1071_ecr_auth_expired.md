---
title: Incident #1071 - AWS ECR Push Rejected with 403 / Denied
category: auth/RBAC
doc_type: incident
---

## Incident Summary

On 2026-11-27, Jenkins release pipeline failed on `docker push 123456789012.dkr.ecr.us-east-1.amazonaws.com/orders:v2.1.0`:
`denied: Your authorization token has expired. Reauthenticate and try again.` or `no basic auth credentials`.

## Root Cause

The ECR temporary authorization token (12-hour TTL) was cached on the static Jenkins agent or `aws ecr get-login-password` was skipped before `docker push`.

## Resolution

1. Added `aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <registry>` immediately before `docker push` in the pipeline stage.
2. Verified the CI IAM role has `ecr:GetAuthorizationToken`, `ecr:BatchCheckLayerAvailability`, `ecr:PutImage`, and `ecr:InitiateLayerUpload`.
