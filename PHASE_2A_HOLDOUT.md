# Phase 2A — Frozen independent capture-day diagnostic

## Record of the development result

Frozen development run: 20261227T162732Z-492a053a. The four-day grouped
development experiment selected Random Forest using validation attack F1.
Frozen threshold: 0.5792504542424332.

| Metric | Random Forest validation | XGBoost validation |
|---|---:|---:|
| Accuracy | 0.995591 | 0.995396 |
| Attack F1 | 0.994515 | 0.994275 |
| Attack recall | 0.999372 | 0.999512 |
| FPR | 0.006930 | 0.007348 |
| ROC-AUC | 0.995412 | 0.999034 |

Selected Random Forest development evaluation: 67,825 rows, accuracy
0.997420, precision 0.993718, recall 0.992200, F1 0.992959, ROC-AUC
0.999129, average precision 0.992797, FPR 0.001408.
Confusion: TN=55311, FP=78, FN=97, TP=12339.
Known-day results are not independently held-out capture-day generalization;
the split and features were changed relative to the first failed baseline.
Slowloris recall was 0.68 (300 examples); two FTP-brute-force examples are
insufficient evidence. Retain full report under artifacts/development.

## Frozen new-day protocol (fixed before seeing the results)

Reserved source: CSE-CIC-IDS2018 March 2 2018, Bot and benign traffic.
https://registry.opendata.aws/cse-cic-ids2018/
https://www.unb.ca/cic/datasets/ids-2018.html

Filename: Friday-02-03-2018_TrafficForML_CICFlowMeter.csv. The model has not
been trained on this file. This evaluates an unseen attack family on a new
capture day within the same lab dataset. Cannot claim general production
network performance even if the candidate does well.

- No fitting or tuning. Load the locally produced, trusted model only after
  checking run metadata and SHA-256 against the stored manifest and comparing
  ML package versions.
- Reconstruct the original retained development splits from their recorded
  data fingerprints, source membership, seed, feature schema and counts. This
  takes time but avoids rerunning fitting or pretending fingerprint overlap
  is known without checking. Abort on inconsistent sources or reconstruction.
- Read the reserved day in chunks, use the frozen schema and fixed 100,000-row
  sample cap; use seed 24680. Do not randomly resplit this day.
- Evaluate the full eligible sample plus a distinct subset that removes label
  conflicts, exact overlap with retained development feature vectors, and
  within-holdout duplicates. Report both since the latter changes frequencies.
- Report the frozen threshold, confusion matrix, precision, recall, F1,
  ROC-AUC, average precision, FPR, and per-label prediction rates.
- Predeclared diagnostic targets: recall >= 90%, F1 >= 85%, FPR <= 5%,
  ROC-AUC >= 0.90. Both views must meet the targets to pass. If evaluation has
  only one class, record counts and label rates, fail the target gate.
  Passing research targets is not approval for production or automatic blocking.
- Preserve the first completed report in artifacts/holdout/<run-id>/metrics.json.
  The command refuses to overwrite one. Do not tune against the report and
  reuse this day as a new test.

## Apply upgrade (Windows PowerShell)

Optionally checkpoint the development changes after verifying ignored files:

```powershell
git check-ignore .env data/raw artifacts
git add .
git status --short
git commit -m "feat: add grouped ML development and threshold validation"
```

Download the overlay and extract at the existing project root.

```powershell
Expand-Archive -Path "$HOME\Downloads\Sentinel_AI_Phase_2A_Holdout.zip" -DestinationPath . -Force
docker compose -f compose.ml.yaml run --rm --build ml test
```

Expect 18 tests in Docker. The included synthetic fixture tests verify the
holdout gate, exact-feature deduplication, run ID validation, immutable model
and pointer, one-report rule, and rejection of tampered artifacts.

## Download the held-out CSV (Windows host, not Docker DNS)

```powershell
$file = "Friday-02-03-2018_TrafficForML_CICFlowMeter.csv"
$baseUrl = "https://cse-cic-ids2018.s3.ca-central-1.amazonaws.com/Processed%20Traffic%20Data%20for%20ML%20Algorithms"
curl.exe --fail --location --retry 3 --connect-timeout 30 --output ".\data\raw\$file.part" "$baseUrl/$file"
if ($LASTEXITCODE -ne 0) { throw "Holdout download failed." }
Move-Item ".\data\raw\$file.part" ".\data\raw\$file" -Force
```

## Evaluate once

```powershell
docker compose -f compose.ml.yaml run --rm ml holdout --run-id 20261227T162732Z-492a053a
Get-Content .\artifacts\holdout\20261227T162732Z-492a053a\metrics.json
```

No training occurs. The deterministic resampling and overlap reconstruction
will still consume CPU and can take a similar amount of preprocessing time
to the development run. A FAIL_RESEARCH_TARGETS result is a scientifically
useful negative result, not a broken script. Proceed later with documented
experimental inference only, rather than claiming production readiness.

## Acceptance and rollback

- The run uses exactly the frozen candidate, verified hashes, and its original threshold.
- The new capture day is not in the development source set.
- Previous development partitions reproduce, including counts and schema.
- Full and overlap-filtered evaluation both reported; one-class results explicitly handled.
- Existing model, development pointer, baseline pointer, .env, and dashboard unchanged.
- The candidate remains NOT_APPROVED regardless of diagnostic result.

No new .env variables. No need to rerun the develop command. On issues,
stop the ML process only; keep the held-out source data, original artifacts
and reports. Revert the optional source patch via Git if required.
