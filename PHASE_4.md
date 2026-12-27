# Phase 4 — Model operations, monitoring and controlled retraining

## Scope

Phase 3 passed 41 Django/Python tests, four JavaScript tests and a Vite
production build. The live dashboard showed the alert count increasing
from 329 to 332 with a confirmed SSE connection.

Phase 4 adds an admin-only model operations workspace. It is a local
experimental MLOps system: no candidate is production approved.

- Versioned model catalog and comparative validation metrics.
- Development, prior held-out day and novel-unique metrics, where available.
- Integrity-checked downloadable JSON model reports.
- Operational monitoring of retained batch jobs over the last seven days.
- An isolated, resource-bounded CPU trainer and durable training-job history.
- Admin-only retraining and an optional weekly schedule.

The existing four CSE-CIC-IDS2018 development days are reused. The independent
March 2 holdout is not used during retraining, and its report is kept with the
original frozen candidate. Training never changes the active run id;
new results have NOT_INDEPENDENTLY_EVALUATED and NOT_APPROVED status.
A repeated experiment on the same data is not new independent evidence and
does not imply that the model improved.

## Safety and architecture

The separate trainer consumes only the training queue, one job at a time.
The main Celery worker consumes only the existing celery queue. A database
unique active-slot constraint protects against concurrent training requests.
The trainer mounts the source CSVs and existing artifacts read-only, and
writes new development artifacts only to the host artifacts/retraining
subdirectory via /candidate-artifacts. The existing scoring code only loads
the explicitly configured frozen model under artifacts/development; it never
looks in retraining or follows latest.json. No Docker socket is exposed.
The trainer uses the same trusted source as the existing offline ML pipeline
through a read-only source mount and identical Python package pins.

Model version lists verify report checksums, not every full model binary, to
keep the dashboard responsive. Report export additionally verifies the full
model checksum. It never deserializes arbitrary uploaded model files.
Checksums detect accidental corruption, not malicious host-side modifications.
Only trusted local artifacts belong in the model directories.

Monitoring counters come from retained jobs created within the last 7 days;
deleted jobs are excluded. Mean processing time uses at most 100 recent
completed job durations (including model loading, scoring and result writing).
Candidate rates are not measured accuracy, true attack incidence or validated
data drift. Labels are still ignored during inference.

## Install

Checkpoint the verified Phase 3 source from PowerShell:

```powershell
cd E:\sentinel-ai
git check-ignore .env data/raw/ artifacts/
git add .
git status --short
git commit -m "feat: add authenticated realtime dashboard updates"
git tag v0.4.0
```

If already committed/tagged, skip the redundant command. Verify the stage
does not contain .env, datasets or artifacts.

Extract the archive:

```powershell
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_4.zip" -DestinationPath . -Force
New-Item -ItemType Directory -Force ".\artifacts\retraining" | Out-Null
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

The new trainer container is idle until an experiment is queued. It is limited
to 3 CPUs, 4 GiB RAM, concurrency one. The original MySQL and upload volumes
are preserved. No existing .env edit is required. New training job migration
applies automatically at backend startup.

Defaults (optional environment settings):
```dotenv
SENTINEL_TRAINING_ENABLED=1
SENTINEL_SCHEDULED_TRAINING=0
```

The optional weekly scheduler queues one 100,000-row-per-file development
experiment on Sunday 03:00 Africa/Casablanca and skips if another job is active.
Keep it disabled unless you intentionally want repeated experiments; the data
does not change automatically. If toggling, recreate backend, worker, trainer
and beat using docker compose up -d --force-recreate backend worker trainer beat.

## Automated checks

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose exec frontend node --test tests/sse.test.js
docker compose exec frontend npm run build
docker compose exec trainer python -c "from sentinel_ml.development import run_development; print('Training pipeline available')"
```

Expected: 52 backend tests, four frontend tests, clean migration check, successful
frontend build, imported training pipeline. Tests mock fitting and do not
train on or write to the real dataset.

## Manual test 1 — Registry and monitoring

Open http://localhost:5173, hard refresh, sign in as anas (ADMIN). Open Model
operations. You should see the frozen Random Forest run 20261227T162732Z-492a053a,
its grouped and independent metrics, comparison between Random Forest and
XGBoost, and any retained recent batch statistics. Click JSON to export the
verified evaluation report. This must not change the configured inference
candidate.

## Manual test 2 — Actual training

Select 100,000 rows per day for a reproducibility experiment using the same
seed 42 and trusted four previously inspected development files. Confirm Start
experiment. Alternatively select 30,000 rows per file for a smaller sampled
experiment (not directly comparable to the baseline). Status moves from QUEUED
to RUNNING to COMPLETED or FAILED. All four raw CSVs are scanned, even with a
smaller sampling budget. Training can take several minutes.

In a second terminal:

```powershell
docker compose logs -f --tail 30 trainer
```

Ctrl+C stops log viewing only. Do not restart the trainer while training.
If COMPLETED, the candidate should appear under Model registry with
Development only / Not approved. The old frozen model must remain configured
for batch inference. Click JSON on the new version to see its report.
The new artifact lives under artifacts/retraining/development/<run-id>/.
No independent holdout is generated for a retraining candidate.

## Endpoints (ADMIN only)

- GET /api/ml/models/ — report-verified development catalog, newest 25 plus configured version.
- GET /api/ml/models/{run_id}/report/ — JSON report, verify model and report hashes.
- GET /api/ml/monitoring/ — prediction counts and processing metrics, past seven days.
- GET /api/ml/train/ — latest 25 jobs, active job and schedule state.
- POST /api/ml/train/ — queue a fixed-size CPU experiment (30000 or 100000).

ADMIN MLOps live updates use a dedicated admin Redis channel. Existing
alert and batch subscriptions remain unchanged for analysts.

## Acceptance checklist

- [ ] All new and old tests pass; frontend builds.
- [ ] Model operations is available to ADMIN, denied for ANALYST.
- [ ] Original frozen run and all evaluation metrics are visible.
- [ ] Verified JSON report downloads successfully.
- [ ] Monitoring matches retained batch job counts.
- [ ] Training queue accepts one experiment, rejects a concurrent request.
- [ ] Actual trainer finishes or safely records a failure; new successful candidate appears.
- [ ] Frozen model run stays unchanged; no auto-promotion.
- [ ] No scheduled training unless explicitly enabled.

## Limitations / recovery

Training jobs have soft/hard limits of 14/15 minutes. OOM or abrupt termination
can leave RUNNING jobs; there is no automatic unsafe lease release. In case
of a confirmed stuck job, first stop the trainer, then copy the exact job UUID
from the MLOps screen, and only then recover:

```powershell
docker compose stop trainer
docker compose exec backend python manage.py recover_training YOUR_JOB_UUID --confirm-trainer-stopped
docker compose up -d trainer
```

The recovery command changes only the stuck job status. A late queued message
is ignored because it cannot claim a failed job. Partial staged files can
remain and require local cleanup after the trainer stops. No artifact deletion
or promotion is exposed. Artifact/job retention and external serving-grade
quality gates are future operational work. Weekly retraining is opt-in and
requires adequate disk space; review candidate quality before any new
independent evaluation on genuinely unseen capture data.

Rollback before committing Phase 4: preserve the changes in a stash and
remove only the added trainer container, not storage:

```powershell
docker compose stop trainer
docker compose rm -f trainer
git stash push -u -m "phase-4 rollback"
docker compose up --build -d
```

The new table and candidate artifacts can remain. Do not use
docker compose down -v; this would destroy named volumes.
