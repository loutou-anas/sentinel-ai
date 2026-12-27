# Phase 2A — Development experiment after the rejected baseline

## Baseline record (2026-12-27)

Run: 20261227T160143Z-37a73386. Source data: four selected CSE-CIC-IDS2018
capture days, https://registry.opendata.aws/cse-cic-ids2018/.
Completed training and artifact creation. Model **rejected for deployment**.

| Split | Final rows | Benign | Malicious |
|---|---:|---:|---:|
| Train | 140339 | 126345 | 13994 |
| Validation | 69583 | 42144 | 27439 |
| Test | 59214 | 34474 | 24740 |

| Validation metric | Random Forest | XGBoost |
|---|---:|---:|
| Attack F1 | 0.0050167 | 0.0024024 |
| Attack recall | 0.0025147 | 0.0012027 |
| ROC-AUC | 0.0923649 | 0.2010370 |

Selected baseline test: accuracy 0.5818894, attack precision 0, recall 0,
F1 0, ROC-AUC 0.6393894, average precision 0.7840391.
Confusion counts: TN=34456, FP=18, FN=24740, TP=0.
Preserve this result as the failed strict cross-day baseline. The output
shows serious generalization failure at the fixed threshold. The data
selection and feature set are not sufficient to justify deployment.
Do not advertise this result as a successful IDS, and do not tune against
the exposed cross-day test and then call it an independent test.

## Why another experiment?

Use the same four already-inspected days for a diagnostic known-scenario
development experiment. This separates insufficient within-scenario learning
from the harder problem of performance on a genuinely new capture day.

- Add statistical flow attributes from an allowlist when present in every CSV.
  No ports, IPs, timestamps, identifiers, source days or target labels enter X.
- Keep label/subtype and day counts for inspection. Use the parsed flow timestamp
  only to group related rows into day + 15-minute capture blocks.
- Assign complete groups to training, validation and development evaluation.
  Seeded StratifiedGroupKFold gives five folds; take the first two folds containing
  both classes as validation and development evaluation, train on the other three.
  Actual proportions and subtype support can differ; group stratification is not
  a guarantee of uniform representation. Adjacent blocks may remain correlated.
- Continue removing within-split label conflicts and exact feature duplicates,
  and remove overlap with prior splits. Record removal and label counts.
- Fit preprocessing and class weighting on train only.
- Compare the same two model families. Select each threshold on validation
  by highest attack-class F1 subject to validation false positive rate <= 5%.
  No such threshold with true positives means a no-op candidate (threshold 2);
  the threshold is never tuned on the development evaluation portion.
- Select by validation F1 (then validation AP and name); evaluate selected
  candidate separately on remaining development blocks.
- Show per-subtype predicted attack rates for the grouped development evaluation.
  This is binary scoring, not prediction of attack subtype.
- Report honest limitations. FPR measured on validation is not a guaranteed
  FPR on a different day. The 5% cap is a provisional diagnostic constraint,
  not a production SLA.

The changed features and split confound a direct comparison with the initial
baseline: these are different protocols, not proof of improved cross-day
generalization. The prior four days are no longer an untouched test set.
After the development experiment, choose a new capture day for a frozen
independent evaluation before making deployment claims.

## Apply

The Phase 2A development overlay changes only the ML CLI, metrics helper, new
development module, tests, and this document. It does not alter the dashboard,
.env, databases, raw CSVs or existing artifacts.

From E:\sentinel-ai, first preserve the original code (do not stage .env,
datasets or model files):

```powershell
git check-ignore .env data/raw artifacts
git add .
git status --short
git commit -m "feat: preserve offline ML pipeline and cross-day baseline"
```

Then extract the downloaded ZIP at the project root:

```powershell
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_2A_Development.zip" -DestinationPath . -Force
docker compose -f compose.ml.yaml run --rm --build ml test
```

The image should run 14 tests, including both ML model families in the original
fixture test, and five new development tests. Synthetic fixture metrics are
not claimed as actual detector performance.

## Run

No more CSV files are required for this diagnostic. Run:

```powershell
docker compose -f compose.ml.yaml run --rm ml develop --rows-per-file 100000
Get-Content .\artifacts\development\latest.json
```

Preserve the original artifacts/latest.json. This experiment writes its own
artifacts/development/latest.json and versioned directory. The new run and
model are marked NOT_APPROVED. No model is deployed, nor will any develop command
change the serving model. The result is not an independent unknown-day test.

To inspect all validation metrics and detailed split/label counts:

```powershell
$dev = Get-Content .\artifacts\development\latest.json -Raw | ConvertFrom-Json
Get-Content (Join-Path .\artifacts\development $dev.report)
```

## Acceptance and rollback

- All 14 tests pass on Docker; original training command remains available.
- Four known capture days are processed; timestamp grouping excludes invalid rows.
- No group overlap or exact selected-feature overlap between final splits.
- Both models fit and thresholds chosen on validation only.
- Report describes performance on the development evaluation and each label.
- Candidate status remains NOT_APPROVED; original baseline pointer remains unchanged.

If development recall/F1 is poor or FPR unacceptable, inspect per-label counts,
features and dataset quality rather than selecting against the new evaluation.
A useful development result motivates a separate once-only test on a new day,
not automatic deployment. On a failure, stop the ML run and keep datasets and
artifacts. Roll back source changes with Git after preserving any work. No
.env changes required; do not delete Docker volumes.
