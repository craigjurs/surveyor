---
spec_id: SPEC-CAL
title: Calibration benchmark
version: 1.1.0
status: Approved
depends_on: [SPEC-00@^3]
last_updated: 2026-12-17
---

# SPEC-CAL Calibration

## 1. Purpose

A score only means something if it lines up with reality. Calibration checks, after every phase,
that Surveyor ranks datasets sensibly: good data above bad data, and scores that fall steadily as
a known flaw grows. It is also the evidence base for any change to a threshold or score anchor.

## 2. Scope

**In scope:** benchmark manifest, dataset fetchers, degradation ladders, three kinds of tests,
a calibration report, the rules for tuning anchors.

**Out of scope:** tuning by optimisation over many parameters at once (risk of overfitting the
benchmark; see 4.6).

## 3. Requirements

- **R-CAL.1** `benchmarks/manifest.toml` lists datasets, tasks, variants and expectations (4.2).
- **R-CAL.2** `python -m benchmarks.run [--offline] [--only NAME] [--phase N]` runs the benchmark
  and writes `benchmarks/results/<date>-<git-sha>/` containing all reports and a
  `calibration.md` summary. `--offline` skips network datasets.
- **R-CAL.3** Three test kinds are supported: expectation, ordering and monotonicity (4.3).
- **R-CAL.4** The offline subset runs in CI (Ubuntu, Python 3.12) in under 15 minutes and must
  pass for a phase to be complete.
- **R-CAL.5** Network datasets are cached under `~/.cache/surveyor/benchmarks/` with a recorded
  SHA-256; a hash mismatch fails loudly.
- **R-CAL.6** Each phase review packet includes the calibration summary table and the diff
  against the previous phase's summary.

## 4. Design

### 4.1 Dataset sources

- Offline: scikit-learn bundled (`iris`, `wine`, `breast_cancer`, `digits`, `diabetes`),
  statsmodels bundled (`co2`, `sunspots`, `macrodata`; extra `ts`), and synthetic generators
  from `surveyor.testing.synth` with fixed seeds.
- Network (optional): OpenML via `sklearn.datasets.fetch_openml` (`adult` id 1590,
  `credit-g` id 31), `fetch_california_housing`, Hugging Face `databricks/databricks-dolly-15k`
  (if `datasets` is installed).
- Reference datasets in `data/reference/`: `hospital`, `flights`, `beers` and `titanic` in git, and
  `movies`, `tax` and `adult` downloaded by `python -m benchmarks.reference`. `datasets.toml`
  records each address and SHA-256, and `README.md` each licence. In the manifest,
  `source = "reference:hospital/dirty.csv"`.

### 4.2 Manifest format

```toml
[[dataset]]
name = "breast_cancer"
source = "sklearn:load_breast_cancer"
task = "classification"
target = "target"
offline = true
expect.verdict = ["GO", "CAUTION"]          # allowed verdicts
expect.min_overall = 0.70
expect.checks."info.conditioning".max_score = 0.5   # known collinear
phase = 2                                    # first phase where expectations apply

[[variant]]
name = "breast_cancer+copy_leak"
base = "breast_cancer"
transform = "with_leakage"
args = { kind = "copy" }
expect.verdict = ["NO-GO"]
phase = 2

[[ladder]]
name = "wine_missing"
base = "wine"
transform = "with_missing"
param = "rate"
values = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
checks = ["quality.missing"]
also_overall = true
min_spearman = 0.9
phase = 1

[[ordering]]
name = "signal_over_noise"
better = "wine"
worse = "wine+random_labels"
metric = "overall"            # or a check ID or category name
phase = 2
```

### 4.3 Test kinds

1. **Expectation**: verdict in the allowed set; overall and listed check scores within bounds.
2. **Ordering**: `better` scores higher than `worse` on the named metric.
3. **Monotonicity**: score decreases as the flaw grows: Spearman(ladder position, score) ≤
   −`min_spearman` for each listed check (and overall if `also_overall`).

### 4.4 Required entries by phase

| Phase | Entries (minimum) |
|---|---|
| 0 | `iris` (task any): report produced, no ERROR results |
| 1 | `wine`, `breast_cancer`, `diabetes`, `iris` quality ≥ 0.8; ladders: missing, duplicates, outliers on `wine`; the clean file of `hospital`, `flights`, `beers` and `tax` scores above the dirty one on quality, and that of `movies` on `quality.types`; `titanic` and `adult_raw` without errors |
| 2 | Tasks on the above; variants: `breast_cancer+copy_leak` (NO-GO), `wine+random_labels` (NO-GO or CAUTION, and lower than `wine`), `iris+minority_1pct`; ladders: label noise on `wine` (target.signal and overall), minority share on `breast_cancer` (target.balance) |
| 3 | `wine+hole` ordering below `wine` on coverage; hole radius ladder on synthetic 4D Gaussian; network: `california+region_drop` |
| 4 | `breast_cancer` collinearity expectation; `digits` as representation with `info.noise_floor` k_signal ≥ 10; noise-feature ladder (add 0→50 noise columns) on `info.relevance` relevant_share |
| 5 | `co2` forecasting GO/CAUTION; white noise forecasting ≤ CAUTION and `ts.forecastability` FAIL; short series NO-GO or CAUTION; gap ladder; `iris` (no target) clustering k_gap in {2, 3}; uniform clustering structure ≤ 0.4 |
| 6 | synthetic corpus clean GO/CAUTION; near-dup ladder; planted secret NO-GO for finetune; query coverage ordering (on-topic queries beat off-topic) |

### 4.5 Calibration report

`calibration.md` contains: run metadata (versions, seed, git sha), a pass/fail table per test, a
table of overall and category scores per dataset, ladder plots as inline tables (values and
scores), and a "changes since last run" section comparing to the most recent committed summary in
`benchmarks/results/latest-summary.json` (which the agent updates at the end of each phase).

### 4.6 Tuning rules

- Anchors (`good`, `bad`) and thresholds change only through a spec amendment with the
  calibration report attached.
- Hold out: synthetic ladders and the network datasets are the tuning set; offline real datasets
  are a check set. A proposed change must not make any check-set test fail.
- Prefer changing one anchor at a time and show before/after numbers.

## 5. Configuration

None beyond the manifest.

## 6. Evidence and output schema

`latest-summary.json`: `{git_sha, surveyor_version, rubric_version, results: {name: {overall,
verdict, categories: {...}, checks: {...}}}, tests: {name: pass|fail}}`.

## 7. Tests

The harness itself has unit tests: manifest parsing, a fake dataset with known scores passing and
failing each test kind, hash verification.

## 8. Calibration additions

This spec is the calibration plan.

## 9. Concept docs to write

`calibration.md` (how to read the benchmark, why ordering and monotonicity matter more than exact
numbers).

## 10. Acceptance criteria

Per phase: the entries in 4.4 exist and pass (offline in CI; network ones run locally and the
results appear in the review packet).

## 11. Open questions

- A labelled benchmark of real "was this project feasible?" outcomes would be the gold standard.
  The owner may be able to contribute anonymised summaries later.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-17): reference datasets with known errors (proposal 0011).
