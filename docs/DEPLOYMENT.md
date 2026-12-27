# Deployment preparation

## Supported: local production-build preview

The optional Compose overlay replaces only the frontend development server
with the React production build served by Nginx. The API and SSE are
reverse-proxied on the same origin, with response buffering disabled.
The original local ports, database, Redis, workers and trusted model remain
unchanged. The proxy adds restrictive browser security headers; inline styles
are allowed for React progress/charts.

```powershell
docker compose -f compose.yaml -f compose.demo.yaml config --quiet
docker compose -f compose.yaml -f compose.demo.yaml up --build -d frontend
docker compose -f compose.yaml -f compose.demo.yaml ps
python scripts/smoke_demo.py
```

Test sign-in, alert status, and one recorded replay from the actual browser.
The smoke test verifies static assets, health via the proxy and unauthenticated
route rejection; it does not prove authenticated SSE latency. If the backend
is recreated and its Compose IP changes, recreate the demo frontend too.

Restore Vite development mode:

```powershell
docker compose up --build -d --no-deps frontend
```

No public hostname, domain, cloud account or payment is needed. Do not
forward ports from your router. Do not copy your local .env to GitHub.

## Before an external deployment

This repository is not production-hardened. A public operational deployment
is not a project goal while the candidate fails independent research targets.

Required work before a future authorized production release:

- Independently validated model, explicit review and acceptance gates.
- Debug disabled, verified host configuration and TLS, secure reverse proxy,
  secrets management and authentication/authorization threat model.
- Database backups and restore testing, encrypted storage per policy,
  retention and deletion policies, and Redis access control.
- Rate limits and upload quotas, operational logs, monitoring, incident
  response and recovery procedures; review worker time limits.
- Dependency resolution lockfiles, pinned base-image digests, vulnerability
  scanning and patch process; no claim CI covers all vulnerabilities.
- Restrict trainer permissions and dataset access; isolated workers with
  resource quotas; provenance and safe artifact distribution/signatures.
- Load testing, resource sizing, CI/CD release approval, staging and rollback.
- Do not ship the failed model to a live security environment.

The local preview is sufficient for a recorded demonstration and interview.
