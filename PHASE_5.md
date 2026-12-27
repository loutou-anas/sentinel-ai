# Phase 5 — Recorded-flow replay and streaming inference

Phase 4 was committed at 4c7ea02 (v0.5.0) on the Windows project. The
100,000-row-per-day development retrain completed in 708.59 seconds and
reproduced the baseline grouped-development F1 of 99.30%. The prior independent
evaluation still failed; the experimental frozen model remains not approved.

## Scope and design

This phase replays **recorded** authorized flow CSVs already validated in
ML analysis. It does not capture the local network, transmit packets, emulate
attacks, create security incidents, or perform automatic remediation.
The replay re-runs inference on small chunks of the retained original CSV;
it does not merely animate previously computed predictions. A Celery Beat tick
every five seconds schedules a short task on the existing ordinary worker.
Actual pacing depends on worker availability, model loading and processing.
The UI uses admin-only SSE invalidations and REST with a polling fallback.
No GPU, additional service, dependency, credential, or cloud account needed.

The existing model and its original deployment status remain unchanged.
Recorded-flow candidate counts are kept apart from synthetic alerts and the
existing batch monitoring totals to prevent double counting.

## Safety, storage and limitations

- One active replay globally; 50, 100 or 250 records per tick.
- The original source is a completed batch, maximum 10 MiB / 10,000 flows.
- Pin the source SHA-256 at replay creation and verify it during every tick.
  This detects subsequent local mutation, not malicious host control or
  mutation before replay creation. The original batch model version and
  hash are verified again each tick; the trusted frozen model is loaded
  locally, never from an upload.
- A 60-second claim lease, token and cursor check prevent duplicate commits
  or late commits after stop. On a hard worker kill, the next eligible tick
  can reclaim; three expired claims fail safely. The task has a 40-second
  soft and 45-second hard execution limit.
- A maximum of 25 retained replay sessions and one active slot bound history.
  Keep last 20 scored rows and 24 chunk summaries, plus aggregate counters.
  No raw network identifiers, labels or packet payloads are copied to the
  replay table. Existing uploaded CSV storage is unchanged.
- Stop records a terminal state; an in-flight computation may finish but
  cannot update the stopped session. To replay from the beginning, start
  another session. Delete a completed/failed/stopped replay before deleting
  its source batch; the database foreign key protects that source.
- Re-read the bounded input and load the model each tick for simplicity and
  integrity. This is deliberately not an optimized high-throughput stream.
- At the end compare benign/attack/abstention aggregate counts against the
  original completed batch. MATCH is aggregate reproducibility, not a
  per-flow proof or measured attack detection accuracy.
- Real NIC/PCAP ingestion is not implemented. Only use authorized CSVs.
  Production network deployment is inappropriate for the unapproved model.

## Install

From the project's PowerShell terminal (v0.5.0 already tagged):

```powershell
cd E:\sentinel-ai
git status --short
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_5.zip" -DestinationPath . -Force
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

No Compose or existing .env changes required. Optional configuration:

```dotenv
SENTINEL_REPLAY_ENABLED=1
```

If disabling later, stop an active replay in the UI first, set the option to 0,
then recreate backend, worker and beat. The app and historical data stay.

## Automated checks

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose exec frontend node --test tests/sse.test.js
docker compose exec frontend npm run build
```

Expected 69 backend tests (52 prior, 4 replay ingestion and 13 replay API/worker),
4 JS SSE tests, successful build, no migration differences. The code was
syntax-checked and 16 dependency-independent Python tests and 4 JS tests
passed in the authoring environment; full Docker/Django and Vite validation
must be performed locally.

## Demonstration

1. Open http://localhost:5173, refresh and sign in with the ADMIN account.
2. Open Traffic replay from the Security operations header.
3. Choose the existing sample_flows.csv (1,000 rows, previous batch completed).
   If the batch was deleted, score the local authorized CSV in ML analysis first.
4. Use 100 flows per tick and Start replay. Confirm the action. On an idle
   worker, 10 ticks are expected. This generally takes around a minute or
   longer; it is not an exact throughput guarantee.
5. The progress increases in chunks and shows live counts and recent results.
   Final expected counts for the same unchanged sample/model: 1,000 flows,
   985 benign candidates, 15 attack candidates, 0 abstained, MATCH parity.
6. Start a second replay and stop it mid-run to validate stop; counters should
   not change after the stopped status. Delete this extra replay if desired.
7. Sign out and sign in as ANALYST: Traffic replay is absent and API denied.

Monitoring terminal:

```powershell
docker compose logs -f --tail 30 worker beat
```

Ctrl+C stops logs only. If stalled, see worker/beat logs and ensure the
worker and beat are running. The task is registered as replay.tasks.replay_tick.

## Endpoints

All require ADMIN:
- GET /api/data/replays/ — retained sessions and completed batch sources
- POST /api/data/replays/ — {source: batch UUID, chunk_size: 50/100/250}
- POST /api/data/replays/{id}/stop/ — stop current replay
- DELETE /api/data/replays/{id}/ — remove terminal replay history

## Acceptance

- [ ] All automated checks succeed.
- [ ] Replay is isolated from the synthetic alert stream.
- [ ] Original 1,000 flows are rescored in 10 chunks.
- [ ] Aggregate counts match the original batch, with 985/15/0.
- [ ] Frozen model run and status remain unchanged.
- [ ] Stop prevents late writes; a new session is possible.
- [ ] Analyst cannot use replay endpoints.

## Rollback before commit

Stop any active replay in the UI first, then preserve Phase 5 changes and rebuild:

```powershell
git stash push -u -m "phase-5 rollback"
docker compose up --build -d
```

The new replay database table may remain. If reverting only the code, the
old application does not know about the replay foreign key. Before deleting
a batch referenced by a replay, restore Phase 5 and delete its replay history
through the UI. Do not use docker compose down -v or delete artifacts.
