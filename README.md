# Sentinel AI
[![Sentinel AI CI](https://github.com/loutou-anas/sentinel-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/loutou-anas/sentinel-ai/actions/workflows/ci.yml)

**Experimental network-flow classification, streaming inference and MLOps dashboard**

Sentinel AI is an end-to-end AI engineering portfolio project for network
security analytics. It turns recorded CICFlowMeter CSVs into **experimental**
binary predictions, registers model versions, exposes an authenticated API,
and streams processing progress to a React dashboard.

> Research prototype, not an operational intrusion detector. The frozen
> model failed its unseen-traffic performance targets. All predictions are
> candidates, not verified incidents. The security alert queue is synthetic;
> traffic replay does not capture, generate or block real packets.

## Application preview

### Security operations

Real-time synthetic alert monitoring with role-based access,
severity filtering and incident acknowledgement.

![Security dashboard](docs/screenshots/dashboard.png)

### Machine learning analysis

Experimental Random Forest inference with model evaluation,
CSV processing and transparent deployment limitations.

![Machine learning analysis](docs/screenshots/ml-analysis.png)

### Model operations

Model versioning, inference monitoring and controlled retraining.

![Model operations](docs/screenshots/mlops.png)

### Streaming traffic replay

Recorded network-flow inference in micro-batches, with
1,000 processed flows and matching aggregate batch results.

![Traffic replay](docs/screenshots/traffic-replay.png)

## What it demonstrates

| Capability | Implementation |
|---|---|
| Data science | CSE-CIC-IDS2018, bounded CSV ingestion, grouped splits, duplicate and overlap checks |
| ML engineering | Random Forest and XGBoost, validation-based threshold selection, frozen unseen-day evaluation |
| Serving | Django REST Framework, validated CSV uploads, Redis/Celery inference, bounded replay |
| MLOps | Versioned artifacts, SHA-256 verification, candidate reports and controlled retraining |
| Application | React, Vite, Tailwind, JWT, ADMIN/ANALYST roles and SSE |
| Engineering | MySQL persistence, Docker Compose, automated tests, CI workflow and static frontend preview |

## Architecture

```mermaid
flowchart LR
    User[Operator] --> UI[React dashboard]
    UI -->|JWT REST and SSE| API[Django ASGI / DRF]
    API --> DB[(MySQL)]
    API --> Broker[(Redis)]
    API --> Uploads[(CSV storage)]
    Broker --> Worker[Celery inference worker]
    Worker --> Uploads
    Worker --> DB
    Worker --> Models[(Frozen model artifacts)]
    Worker -->|Invalidation events| Broker
    Beat[Celery Beat] --> Broker
    Broker --> Trainer[Dedicated CPU trainer]
    Trainer --> Data[(Local trusted datasets)]
    Trainer --> Candidates[(Separate candidate artifacts)]
```

Full details: [Architecture and API](docs/ARCHITECTURE.md).

## Observed model results

Frozen Random Forest; 52 features; classification threshold 0.5792504542.
The model was selected on validation metrics, not on the reserved evaluation.

| Evaluation | Accuracy | Attack precision | Attack recall | Attack F1 | FPR |
|---|---:|---:|---:|---:|---:|
| Grouped development, known capture days | 99.74% | 99.37% | 99.22% | 99.30% | 0.14% |
| Reserved unseen capture day | 85.59% | 95.58% | 49.60% | 65.31% | 0.86% |
| Novel unique flows from that day | 80.67% | 34.23% | 0.27% | 0.55% | 0.13% |

**Deployment status: NOT_APPROVED.** The novel-unique subset exposes severe
generalization failure. The grouped development result must not be described as
unseen-traffic accuracy. See [Model card](docs/MODEL_CARD.md) for the evaluation
protocol, baseline failure and limitations.

An actual local 1,000-flow batch produced 985 benign candidates, 15 attack
candidates and zero abstentions. Replaying it in 100-flow chunks completed in
about 51 seconds on the author's machine and matched those aggregate counts.
This is a reproducibility check, not ground-truth accuracy or a throughput SLA.

## Quick start — local demo (Windows / Docker Desktop)

Requires Git and Docker Compose in Linux-container mode. No GPU, paid cloud
subscription, or dataset download is required to run the synthetic dashboard.

Clone this repository, open a PowerShell terminal in its root, then:

```powershell
.\scripts\setup_local.ps1
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose exec backend python manage.py create_operator admin --role ADMIN
```

The script creates local directories and a new .env only when absent, with
random secrets. It never overwrites an existing environment. If PowerShell
blocks scripts, create .env manually from .env.example and replace all three
example secrets with unique random values before running Compose.

For a Linux/macOS developer, create `data/raw` and `artifacts/retraining`,
copy `.env.example` to `.env` only if absent, and set random credentials
before running the same Compose commands.

Open **http://localhost:5173** and sign in with the operator you created.
For an analyst account:

```powershell
docker compose exec backend python manage.py create_operator analyst --role ANALYST
```

Fresh clones do **not** include raw datasets, stored predictions or serialized
models. Consequently the synthetic dashboard works, while real-model batch
scoring and registry metrics remain unavailable until local offline artifacts
are generated. Do not download untrusted joblib files.

## Reproduce the ML experiments

1. Obtain the selected official CSE-CIC-IDS2018 CSVs using the instructions in
   [Phase 2A](PHASE_2A.md) and [reserved-day protocol](PHASE_2A_HOLDOUT.md).
2. Run the original baseline or the grouped development experiment:
   `docker compose -f compose.ml.yaml run --rm --build ml develop --rows-per-file 100000 --seed 42`.
3. Read the newly generated run ID from `artifacts/development/latest.json`.
4. Evaluate that exact run with
   `docker compose -f compose.ml.yaml run --rm ml holdout --run-id YOUR_RUN_ID`.
   Store the first evaluation; do not use this exposed day to tune or select.
5. To enable local experimental inference, set
   `SENTINEL_MODEL_RUN_ID` in your private .env to your generated run ID
   and recreate backend/worker with `docker compose up -d --force-recreate backend worker`. For manual training, enable
   `SENTINEL_TRAINING_ENABLED=1` only after the source CSVs are available;
   recreate the trainer and beat as well.

The checked-in historical model card reports one observed run, not a guarantee
that every future training run reproduces the same bitwise artifact. Dataset
files and model binaries must remain local. See the historical phase documents
for data download, split, preprocessing and evaluation details.

## Tests and CI

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose exec frontend node --test tests/sse.test.js
docker compose exec frontend npm run build
docker compose -f compose.ml.yaml run --rm --build ml test
```

The Phase 5 local run passed 69 backend tests and the frontend production build;
the prior SSE suite had four passing JavaScript tests. The offline ML suite has
18 tests by design. Real CSVs are not required for the test suites.

GitHub Actions runs the source audit, actual Docker services, Django tests,
worker smoke test, frontend tests/build, ML fixture tests and local static
frontend smoke test on pushes and pull requests. Workflow success must be
observed after pushing; the workflow is not claimed as already passed.

## Production-built local preview

```powershell
docker compose -f compose.yaml -f compose.demo.yaml up --build -d frontend
docker compose -f compose.yaml -f compose.demo.yaml ps
python scripts/smoke_demo.py
```

This swaps the Vite development server for static React assets behind Nginx
and proxies REST/SSE to the existing backend. Ports remain on loopback.
No changes to database volumes or model artifacts are required.

To return to the development frontend:

```powershell
docker compose up --build -d --no-deps frontend
```

See [Deployment preparation](docs/DEPLOYMENT.md). This is a local preview, not
a hardened public cloud deployment.

## Repository hygiene

Never commit .env, raw CSV/PCAP files, private uploads, serialized model
artifacts, credentials or archive backups. Before pushing staged changes:

```powershell
git check-ignore .env data/raw/ artifacts/
git status --short
python scripts/check_repository.py --history
```

The guard detects risky paths and oversized blobs, not all possible secrets.
Review the staged diff and reachable history for sensitive content.

## Documentation

- [Architecture and API](docs/ARCHITECTURE.md)
- [Model card](docs/MODEL_CARD.md)
- [Deployment preparation](docs/DEPLOYMENT.md)
- [Portfolio and interview guide](docs/PORTFOLIO.md)
- [Phase 5](PHASE_5.md) and [Phase 6](PHASE_6.md)
- Historical milestones: [Phase 1](PHASE_1.md), [Phase 2A](PHASE_2A.md),
  [development protocol](PHASE_2A_DEVELOPMENT.md), [held-out evaluation](PHASE_2A_HOLDOUT.md),
  [batch inference](PHASE_2B.md), [SSE](PHASE_3.md), [MLOps](PHASE_4.md).

## Data attribution

CSE-CIC-IDS2018, Canadian Institute for Cybersecurity and Communications Security
Establishment: [AWS Open Data Registry](https://registry.opendata.aws/cse-cic-ids2018/)
and [UNB dataset page](https://www.unb.ca/cic/datasets/ids-2018.html).
Obtain original data from the publisher and comply with its terms; raw data
and model binaries are intentionally excluded.
