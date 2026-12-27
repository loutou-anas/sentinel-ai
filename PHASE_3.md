# Phase 3 — Live dashboard updates (SSE + Redis)

## Scope and design

Phase 2B was successfully demonstrated locally with 1,000 flows:
985 benign candidates, 15 attack candidates, zero abstentions. These are model
predictions, not verified incidents. The frozen Random Forest candidate remains
NOT_APPROVED. Synthetic alerts and experimental ML results stay separate.

This phase uses Django ASGI via Uvicorn, Redis Pub/Sub, Celery and streaming
fetch with bearer authentication. No new containers, databases, schemas,
ports or frontend dependencies are needed.

Celery / Django write to MySQL -> transaction commits -> publish a minimal
invalidation on Redis -> authenticated SSE stream -> React refetches the
relevant REST endpoint. MySQL is the authoritative state; Redis events contain
only the changed topic, never alert details, IPs, filenames or model scores.

ADMIN subscribes to the common alerts channel and admin batch channel.
ANALYST subscribes to the common alerts channel and its own batch channel.
Both retain the original REST permissions. Tokens remain in memory and are
sent in Authorization headers, not URL parameters. Streams close after at most
60 seconds or at JWT expiration; reconnections reauthenticate. The UI displays
Live only after confirmed Redis subscriptions. It resyncs on connection,
uses a 60-second safety refresh while live, and falls back to 10-second alerts
or 5-second batch polling when disconnected. Redis errors do not undo database
writes. Notifications do not create, validate or block malicious traffic.

## Install

In PowerShell at E:\sentinel-ai, checkpoint Phase 2B first:

```powershell
git check-ignore .env data/raw/ artifacts/
git add .
git status --short
git commit -m "feat: integrate authenticated experimental ML batch inference"
git tag v0.3.0
```

Skip the commit/tag if they already exist. Inspect staged files before committing.

Then extract this overlay to the project root:

```powershell
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_3.zip" -DestinationPath . -Force
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

The .env file and all volumes remain unchanged. The optional setting, already
defaulted to enabled, is:

```dotenv
SENTINEL_REALTIME_ENABLED=1
```

No new migrations are expected.

## Automated verification

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose exec frontend node --test tests/sse.test.js
docker compose exec frontend npm run build
```

## Manual live verification

1. Open http://localhost:5173, hard refresh and sign in as an ADMIN.
2. Confirm the Live indicator. The Network tab in browser developer tools
   (F12) should show an open /api/events/ request with status 200 and
   Content-Type text/event-stream. Depending on the browser it may appear as a
   pending request; that is normal.
3. In a second PowerShell terminal run:
   `docker compose exec backend python manage.py shell -c "from alerts.tasks import generate_synthetic_alert; print(generate_synthetic_alert.delay().id)"`
4. Without clicking Refresh, verify a new synthetic alert appears within a
   few seconds and the total updates. The event stream should show a change
   event with topic alerts. (The periodic synthetic beat also keeps running.)
5. In ML analysis upload data/sample_flows.csv again, watch its job status
   change automatically, and download the result CSV. Very fast jobs may go
   straight from queued to completed; this is normal.
6. Verify the analyst sees only their own batch results and cannot download an
   administrator's batch.
7. Optional fallback test, only in this local development project: set
   SENTINEL_REALTIME_ENABLED=0 in .env and run
   `docker compose up -d --force-recreate backend worker beat`. Verify Polling
   fallback and current dashboard data. Restore 1 and recreate again. No need
   to stop Redis or interrupt other services.

## Acceptance

- [ ] All 41 backend tests pass and 4 JavaScript parser tests pass.
- [ ] Vite production build succeeds.
- [ ] All original authentication, health, alert and CSV inference features work.
- [ ] Live status follows a confirmed stream connection.
- [ ] Actual Celery alert creation updates the open dashboard without manual refresh.
- [ ] ML job changes appear without manual refresh; CSV download still works.
- [ ] Analyst privacy and admin permissions remain enforced.
- [ ] Lost/reconnected streams resync using REST; polling fallback works.
- [ ] No production model deployment or automatic response actions.

## Limitations and rollback

Redis Pub/Sub has no durable replay. The connection handshake and periodic
REST snapshot reconcile missed messages, but do not guarantee delivery of
every intermediate state. One live stream per open workspace, bounded to 60
seconds, reauthenticates; role revocation can take up to one stream lease to
close an existing stream. This is for local development; production needs
TLS, proxy streaming limits, per-user connection quotas, multi-worker testing,
observability and a durable outbox if exact event history is required.

If the upgrade fails before commit, preserve its changes and return to the
Phase 2B checkpoint:

```powershell
git stash push -u -m "phase-3 rollback"
docker compose up --build -d
```

For a quick fallback without code rollback, set SENTINEL_REALTIME_ENABLED=0
and recreate backend/worker/beat. Never use docker compose down -v: preserve
MySQL and CSV upload volumes. Preserve all dataset and model artifacts.
