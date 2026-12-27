# Phase 1 — Authentication and synthetic alert operations

This update overlays the Phase 0 source files. It does not contain or replace .env or .git, and preserves the Docker MySQL volume. No actual network attack or ML prediction is performed yet.

## Upgrade
From the existing project folder on Windows PowerShell, confirm Git status is clean and create a phase-1 branch. Download the Phase 1 ZIP to Downloads.

```powershell
git status --short
git switch -c phase-1
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_1.zip" -DestinationPath . -Force
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

The backend automatically runs migrations. Your existing .env is untouched. The synthetic feed is enabled by default when DJANGO_DEBUG=1, or explicitly set SENTINEL_SYNTHETIC_FEED=1 in .env. Set it to 0 and rebuild/recreate containers to stop the periodic demo feed.

## Create an operator
Choose passwords privately when prompted; use unique passwords of at least 12 characters. Do not share them in screenshots.

```powershell
docker compose exec backend python manage.py create_operator anas --role ADMIN
docker compose exec backend python manage.py create_operator analyst --role ANALYST
```

Visit http://localhost:5173 and sign in. ADMIN can queue a demo alert, and both roles can view/filter/acknowledge/resolve alerts. Celery beat creates one sample alert every 30 seconds. The dashboard polls every 10 seconds (true SSE is a later phase).

The JWT access and refresh tokens are kept in browser memory only; reload requires logging in again. Sign out clears the browser session; refresh-token revocation is not implemented yet. This is a local development app and must not be deployed to the Internet without HTTPS, production security configuration, and additional token/session hardening.

## API
- POST /api/auth/login/ (username, password)
- POST /api/auth/refresh/ (refresh)
- GET /api/auth/me/ (Bearer token)
- GET /api/alerts/?severity=HIGH&status=NEW&search=192.0.2&page=1&page_size=15
- GET /api/alerts/summary/
- GET /api/alerts/<id>/
- PATCH /api/alerts/<id>/ (status)
- POST /api/alerts/generate/ (ADMIN only, synthetic event queued)
- GET /api/health/

## Acceptance commands

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose exec worker celery -A config inspect ping
docker compose exec frontend npm run build
```

Tests use independent in-memory SQLite, not the MySQL development volume. Manual acceptance: sign in with both users, verify ADMIN-only generation, wait for a synthetic event, filter it and acknowledge/resolve it, and verify status persists when signing out and back in. The actual Docker/MySQL integration has to be verified locally.

## Commit (only after acceptance)
```powershell
git check-ignore .env
git add .
git status --short
git commit -m "feat: add JWT operators and synthetic alert operations"
git tag v0.2.0
```

## Rollback
Before a commit, preserve work by running git stash push --include-untracked -m "Phase 1 WIP", then git switch master (or the original branch). Rebuild with docker compose up --build -d. The new alerts table can remain unused by the original version. Do not delete volumes. You can restore the stashed work on branch phase-1 later with git stash apply.
