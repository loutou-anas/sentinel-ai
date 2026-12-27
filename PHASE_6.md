# Phase 6 — CI, local static preview and professional portfolio

Previous checkpoint: v0.6.0, commit 4c636c9, 69 backend tests passed, React
production build succeeded, streaming replay completed with aggregate MATCH.

## Apply

```powershell
cd E:\sentinel-ai
git status --short
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_6.zip" -DestinationPath . -Force
git status --short
docker compose -f compose.yaml -f compose.demo.yaml config --quiet
docker compose -f compose.yaml -f compose.demo.yaml up --build -d frontend
docker compose -f compose.yaml -f compose.demo.yaml ps
python scripts/smoke_demo.py
```

If the python command is unavailable on Windows, try `py -3 scripts/smoke_demo.py`.
Open localhost:5173, sign in as the existing admin, and verify the security
operations, ML analysis, model operations and traffic replay workspaces. Verify live updates, CSV replay, and model registry.
Do not recreate accounts or overwrite .env for this upgrade. The original
Compose file is unchanged; no extra dependencies or cloud account required.

## Verify existing tests

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py test --settings=config.test_settings
docker compose -f compose.ml.yaml run --rm --build ml test
```

The dev frontend Node tests require the original Vite image:
```powershell
docker compose up --build -d --no-deps frontend
docker compose exec frontend node --test tests/sse.test.js
docker compose exec frontend npm run build
```
Expected counts: 69 backend, 18 offline ML fixture, 4 SSE JS tests. The Phase 6
package does not change ML, inference or authentication behavior. CI and Nginx
Docker verification will be performed on the actual machine or GitHub runner.

## Commit and push preparation

```powershell
git check-ignore .env data/raw/ artifacts/
git add .
git status --short
python scripts/check_repository.py --history
git diff --cached --stat
```

Inspect the staged diff and Git history separately for private content. The
path/size guard is not a full secret scanner. If it flags something, stop and
resolve the issue before pushing any branch.

```powershell
git commit -m "docs: prepare Sentinel AI portfolio and add CI and static preview"
git tag v0.7.0
```

Create a new **private** GitHub repository first (no initial README or other
files). Verify `git remote -v` before adding a remote. If local `main` does not
exist, rename the current branch with `git branch -m main`; do not force
overwrite existing branch names. Add the URL from your own GitHub repository,
push the branch and tag, and monitor the Actions tab. Keep the repository
private until you've reviewed its entire history, actual CI run and screenshots.

## Acceptance checklist

- [ ] Compose preview builds, starts and smoke passes.
- [ ] Existing user and data retained; dev frontend can be restored.
- [ ] JWT and SSE still work through the preview proxy.
- [ ] Repository path/size audit passes and no private source is committed.
- [ ] Local ML and application tests pass.
- [ ] GitHub CI passes on actual pushed repository.
- [ ] README, architecture, model card and demo evidence accurately reflect
      the observed results; no claim of real attack detection.
- [ ] No public service is deployed.

## Rollback

```powershell
docker compose up --build -d --no-deps frontend
```

If necessary before commit, stash Phase 6 code changes with
`git stash push -u -m "phase-6 rollback"`. Existing DB, uploads and artifacts
are unchanged. Never use `docker compose down -v` on your local project.
