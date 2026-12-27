# Architecture and API

## Components and data flow

- React/Vite/Tailwind uses same-origin REST and SSE with JWT in memory, not URL
  query parameters or persistent browser storage.
- Django REST Framework authorizes role-scoped requests, validates bounded CSV
  inputs and stores state in MySQL.
- Redis acts as Celery broker/result backend and best-effort Pub/Sub.
- Celery ordinary worker performs synthetic demo feed, CSV scoring and
  recorded-flow replay. Celery Beat schedules work.
- The isolated trainer consumes the training queue, reads trusted dataset
  files, and writes candidates to a separate directory. It cannot promote a
  candidate to the configured inference model.
- The offline ML Compose project compares Random Forest and XGBoost and
  produces integrity-checked versioned reports and model bundles.

```mermaid
sequenceDiagram
    participant UI as React
    participant API as Django
    participant DB as MySQL
    participant R as Redis
    participant W as Celery worker
    UI->>API: Authenticated CSV upload
    API->>DB: Persist job
    API->>R: Queue scoring
    W->>R: Receive task
    W->>W: Verify trusted model and score CSV
    W->>DB: Persist predictions and status
    W->>R: Publish invalidation after commit
    R-->>API: SSE change event
    API-->>UI: Authorized invalidation
    UI->>API: Refetch authoritative job state
```

A single active replay lease and cursor bound repeated inference; real network
packets are not captured or transmitted. Batch monitoring and replay counts are
separate. Synthetic security alerts are never fabricated from model predictions.

## Routes

All routes are prefixed by /api/. Only health and initial authentication are
public; token refresh requires a valid refresh token. Operator roles are checked
server-side.

| Endpoint | Methods | Access |
|---|---|---|
| /health/ | GET | Public, minimal status |
| /auth/login/, /auth/refresh/ | POST | Credentials or refresh token |
| /auth/me/ | GET | Authenticated operator |
| /alerts/, /alerts/summary/ | GET | Operator |
| /alerts/{id}/ | PATCH | Operator, allowed status transitions |
| /alerts/generate/ | POST | ADMIN; synthetic only |
| /data/uploads/ | GET, POST | ADMIN all / ANALYST own jobs |
| /data/uploads/{id}/ | GET, DELETE | Authorized owner or ADMIN |
| /data/uploads/{id}/result/ | GET | Authorized owner or ADMIN |
| /ml/models/current/ | GET | Operator |
| /ml/models/ and /ml/models/{run_id}/report/ | GET | ADMIN |
| /ml/monitoring/ | GET | ADMIN |
| /ml/train/ | GET, POST | ADMIN |
| /data/replays/ | GET, POST | ADMIN |
| /data/replays/{id}/stop/ | POST | ADMIN |
| /data/replays/{id}/ | DELETE | ADMIN |
| /events/ | GET | Authorized SSE topics only |

## Trust and failure boundaries

MySQL is authoritative. SSE sends invalidation, not private row payloads, and
clients fall back to polling on disconnect. Model artifacts are local trusted
files; checksums detect mutation but are not authenticity signatures. Job
state and candidate reports are bounded. No automatically promoted model.

Existing local ports are bound to 127.0.0.1 and database/Redis are not exposed.
These protections do not constitute an internet-facing security audit.
