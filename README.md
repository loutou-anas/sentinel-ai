# Sentinel AI — network intrusion detection and response

Phase 0: local monorepo foundation. This is a development environment, not a production deployment. No ML predictions or real alerts are implemented in this phase.

## Stack
Django + DRF, MySQL, Celery + Redis, React + Vite + Tailwind. CPU-only; timezone Africa/Casablanca. Docker Compose isolates the database and Redis from the host.

## Run (Windows PowerShell, Docker Desktop)
Open a PowerShell window in this directory. Ensure Docker Desktop is running in Linux container mode.

```powershell
docker --version
docker compose version
Copy-Item .env.example .env
notepad .env
```

Replace the three example secrets (Django secret key and both MySQL passwords). Use unique long random values without shell metacharacters for this first local milestone. Keep .env out of Git.

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs --tail=50 backend worker beat frontend
```

Open http://localhost:5173 and http://localhost:8000/api/health/ .
The dashboard reports actual API, database and Redis checks, not fake monitoring data.

## Acceptance checks
```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py test health
docker compose exec worker celery -A config inspect ping
docker compose exec backend python manage.py shell -c "from health.tasks import smoke_test; print(smoke_test.delay().get(timeout=20))"
docker compose exec frontend npm run build
```

Expected: system check succeeds; three health unit tests pass; worker responds pong; task returns status ok; frontend builds successfully. Health endpoint returns 200 with checks true when services are healthy. If Redis or database checks fail, it returns 503 without leaking internal exceptions.

## Development notes
- Phase 0 uses Django development server and Vite dev server, bound to loopback on the host. It is intentionally not Internet-facing.
- Authentication/JWT, role-based access, alert records, file uploads, and model training are Phase 1 onward.
- The DRF default permission is authenticated. Only the minimal Django health route is intentionally public.
- Service configuration uses environment variables. Dependency versions are confined to compatible release families for Python; JavaScript direct versions are pinned. Generate and commit resolved dependency lockfiles before any production deployment.
- MySQL data is persisted in a named volume; no host ports are exposed for MySQL or Redis.
- Docker was unavailable in the authoring environment; perform the acceptance tests on your machine before progressing.

## Roadmap
1. Foundation (this archive): Compose, health, worker, frontend.
2. JWT login/refresh/me, ADMIN and ANALYST roles, alert filters/pagination, synthetic Celery feed.
3. Dataset ingestion (first CSV, optionally PCAP later), group/time-aware splits, XGBoost/RandomForest baseline, metrics and artifacts, batch scoring.
4. Deliver real-time alerts from worker through SSE.
5. Model management, operational reports, scheduled retraining; add an optional grounded AI alert explanation only after the baseline is reliable.

## Rollback
Stop containers while preserving database data:
```powershell
docker compose down
```

Rebuild after changes:
```powershell
docker compose up --build -d
```

For a deliberate destructive reset only (deletes all local MySQL data):
```powershell
docker compose down -v
```

## Phase 1 upgrade

See [PHASE_1.md](PHASE_1.md) for authentication, synthetic alerts, migration, and verification.

## Phase 2A — Offline ML pipeline

See [PHASE_2A.md](PHASE_2A.md) for a CPU-only, separate Docker Compose project,
official CSE-CIC-IDS2018 CSV acquisition, day-based splits, Random Forest and
XGBoost validation, selected-model holdout metrics, and local artifacts.
Phase 2B will connect trained inference to authenticated Django/Celery endpoints.

## Phase 2B — Experimental batch inference

See [PHASE_2B.md](PHASE_2B.md) for the frozen model's independent evaluation,
authenticated CSV batch scoring, result download, verification and rollback.
The candidate failed independent research targets and must not be deployed as
an operational intrusion detector. The existing security alert feed is synthetic.

## Phase 3 — Realtime dashboard updates

See [PHASE_3.md](PHASE_3.md) for authenticated SSE, Redis Pub/Sub,
Celery event notifications, reconnect/fallback behavior and tests.
Existing REST data and permissions remain authoritative.

## Phase 4 — Model operations

See [PHASE_4.md](PHASE_4.md) for the admin registry, report export, batch
monitoring, isolated CPU retraining and optional weekly schedule. New
development candidates are not eligible for automatic promotion.

## Phase 5 — Recorded traffic replay

See [PHASE_5.md](PHASE_5.md) for bounded microbatch inference on retained,
authorized recorded CSV flows, admin-only control, SSE updates, aggregate
reproducibility and stop/recovery checks. Not live packet capture or an
operational detector; the frozen model remains NOT APPROVED.
