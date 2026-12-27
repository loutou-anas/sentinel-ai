# Phase 2B — Experimental batch scoring

This upgrade integrates the frozen Random Forest candidate with the existing
authenticated dashboard. It does not promote the model; the independent
evaluation failed its research targets. The alert queue remains synthetic.

## Frozen evidence

Run: `20261227T162732Z-492a053a`
Threshold: 0.5792504542424332 (unchanged), 52 features.

| Evaluation | Rows | Accuracy | Attack recall | Attack F1 | False positive rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unseen day, full sample | 100000 | 85.587% | 49.596% | 65.306% | 0.863% |
| Unseen day, novel unique | 71715 | 80.675% | 0.275% | 0.545% | 0.126% |

Novel-unique filtering removes exact feature vectors overlapping retained
sampled development vectors and within-holdout duplicates. This is not a
production acceptance test. The threshold was not tuned on this holdout.
A model score is not a calibrated probability of compromise. The predictions
are binary candidates, not attack-family labels.

## Install

From PowerShell in E:\sentinel-ai, checkpoint the current Phase 2A branch.
Never commit environment secrets, datasets or trained model artifacts.

```powershell
git status --short
git check-ignore .env data/raw/ artifacts/
git add .
git status --short
git commit -m "feat: preserve independent ML evaluation"
```

If the existing tree was already committed, skip the redundant commit.
Extract the Phase 2B overlay (adjust the Downloads path if necessary).

```powershell
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_2B.zip" -DestinationPath . -Force
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

The existing .env remains unchanged. Optional configuration uses:
```dotenv
SENTINEL_MODEL_RUN_ID=20261227T162732Z-492a053a
```

The default matches your existing model. Do not copy .env.example over .env.
The current model's development model.joblib, metrics.json and manifest.json,
plus its holdout metrics.json, must remain under artifacts/.
Docker mounts these files read-only. Only locally generated trusted joblib
files are supported; SHA256 checks are integrity checks, not signatures.

## Verify

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose exec frontend npm run build
docker compose exec backend python manage.py shell -c "from flowbatch.artifacts import resolve_artifact; print(resolve_artifact()['model'])"
```

Use a small existing CSV sample rather than uploading a whole 300 MB capture:

```powershell
Get-Content -LiteralPath ".\data\raw\Friday-02-03-2018_TrafficForML_CICFlowMeter.csv" -TotalCount 1001 | Set-Content -Encoding utf8 ".\data\sample_flows.csv"
```

This is an inference demonstration, not a new independent evaluation. Sign in
at http://localhost:5173, open ML analysis, review all three metric rows,
select sample_flows.csv, click Run batch analysis, and wait for COMPLETED.
Download the prediction CSV and inspect it. No model-generated alarms should
appear in the synthetic security queue. Use the analyst account to verify
ownership filtering. Check worker logs if needed:

```powershell
docker compose logs --tail 80 worker
```

## Endpoints (authenticated operators)

- GET /api/ml/models/current/ — frozen model and evaluation results.
- GET/POST /api/data/uploads/ — paginated jobs or one multipart CSV (file).
- GET/DELETE /api/data/uploads/{uuid}/ — detail or delete a finished job.
- GET /api/data/uploads/{uuid}/result/ — authenticated prediction CSV.

An analyst sees only their own uploads. An admin can inspect all uploads.
Input CSVs and prediction CSVs are held in the local named ml_uploads volume.
No raw files are exposed as static URLs. No arbitrary model uploads, packet
capture or automated remediation. Required feature names are displayed in the
UI. Labels and identifiers are not input features.

Limits: one CSV file per request; 10 MiB file size (checked after multipart
parsing), 10,000 rows, 250 columns, 25 retained batches per uploader. Invalid
CSV jobs fail with an actionable message. Scores abstain when fewer than 15 of
the 20 base features contain finite nonnegative values. All 52 feature columns
must be present. A download contains one candidate decision and score per
input data row; it does not contain the original CSV fields.

## Acceptance checklist

- [ ] Existing sign-in, alert operations and service health still work.
- [ ] Django check, migration check, all tests, and Vite build pass.
- [ ] Model metrics show NOT_APPROVED, including the unseen-day and novel metrics.
- [ ] Valid CSV scores asynchronously; counts sum to the total.
- [ ] Result file downloads with the authenticated session.
- [ ] Analyst cannot access another user's batch.
- [ ] Invalid CSV fails safely; finished jobs can be deleted.
- [ ] No automatic incident creation, network traffic capture or blocking.

## Known limitations and rollback

Local development only: the worker does not recover abruptly interrupted jobs
automatically; an interrupted RUNNING job may require manual repair. The file
size and job limits are local safeguards, not a hardened public upload service;
the reverse proxy request limits, quotas and recovery policy are future work.
CSV only. PCAP, admin retraining API, streaming/SSE, model approval workflow
and scheduling are deferred. Real alerts require a separately validated model.

After acceptance, commit the new source and documentation. To revert before
committing, preserve the overlay in a stash and restore your checkpoint:
```powershell
git stash push -u -m "phase-2b rollback"
docker compose up --build -d
```

Migration tables and the named upload volume may remain after rollback; leave
them intact. Never run docker compose down -v unless intentionally destroying
local database and upload data. Do not delete the frozen artifacts.
