---
title: Kubernetes RBAC Forbidden / Container Registry Auth Failure
category: auth/RBAC
doc_type: runbook
---

## Symptoms

Deployment or image pull fails with:
- `Error from server (Forbidden): deployments.apps "payments-api" is forbidden: User "system:serviceaccount:ci-runner:deployer" cannot patch resource "deployments" in API group "apps" in the namespace "production"`
- Or `401 Unauthorized` / `403 Forbidden` when pushing/pulling from ECR/GCR/GHCR.

## Root Cause

The CI/CD ServiceAccount lacks a `RoleBinding` or `ClusterRoleBinding` granting `get`, `list`, `create`, `update`, and `patch` on `deployments` in the target namespace, or the short-lived OIDC/registry token expired before the push/deploy step ran.

## Resolution Steps

1. Verify permissions for the deployer ServiceAccount:
   `kubectl auth can-i patch deployments -n production --as=system:serviceaccount:ci-runner:deployer`
2. Apply or update the `Role` and `RoleBinding` in the `production` namespace to grant `apps/deployments` write verbs (`get`, `list`, `watch`, `create`, `update`, `patch`).
3. If caused by registry auth, refresh the OIDC / `aws ecr get-login-password` step immediately before `docker push` / `helm upgrade`.
