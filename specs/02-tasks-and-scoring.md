---
spec_id: SPEC-02
title: Task declaration, scoring rubric and supervised checks
version: 2.4.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4]
last_updated: 2026-12-26
---

# SPEC-02 Tasks and scoring (first release, v0.1.0)

## 1. Purpose

Let the user say what they plan to build, weight the checks for that task, and add the checks
that judge a dataset for supervised learning: target validity, class balance, target
distribution, leakage, label consistency, learnable signal, learning curve and sample
sufficiency. At the end Surveyor gives one score with reasons for a classification or regression
dataset. This phase ends with the first PyPI release, `0.1.0`.

## 2. Scope

**In scope:** `TaskSpec`, rubric file and loader, eight supervised checks, CLI task flags,
release process.

**Out of scope:** coverage (Phase 3), information measures (Phase 4), unsupervised and time
series checks (Phase 5), text (Phase 6). Their categories appear in rubrics now and are
renormalised away until those phases land (SPEC-00 4.7).

## 3. Requirements

- **R-02.1** `TaskSpec` has the fields in 4.1 and validates them (target exists, time column
  parses, horizon positive, and so on). Errors are `InputError` with a clear message.
- **R-02.2** `survey(task=...)` accepts a `TaskSpec`, a dict, or a task name string plus keyword
  shortcuts (`target=`, `time=`, `groups=`, `horizon=`, `text=`).
- **R-02.3** Classification subtype (`binary` or `multiclass`) is detected from the target and
  stored in `TaskSpec.subtype`.
- **R-02.4** The rubric is loaded from `surveyor/scoring/rubrics.toml` (section 4.3). Its
  `rubric_version` is recorded in every report. Users may supply their own rubric file with
  `rubric=` or `--rubric`.
- **R-02.5** The eight checks in section 4.4 are implemented as specified.
- **R-02.6** Checks that fit models use cross-validation that respects the task: stratified
  K-fold for classification, K-fold for regression, group K-fold when `groups` is set. Time-aware
  splitting is added in SPEC-05 (R-05.20).
- **R-02.7** Model-based checks finish in under 60 seconds on 50,000 rows × 50 features on a
  2020-era laptop with default settings and up to 10 classes (benchmark test, `slow`).
- **R-02.8** CLI: `surveyor scan PATH --task classification --target y`. Without `--task`, the
  task is `any` and only task-independent checks run.
- **R-02.9** Release `0.1.0` to PyPI as `data-surveyor` via a GitHub Actions workflow triggered
  by a `v*` tag, using PyPI trusted publishing. TestPyPI first.

## 4. Design and algorithms

### 4.1 TaskSpec

```python
class TaskSpec(BaseModel):
    type: TaskType                     # any, classification, regression, clustering,
                                       # representation, forecasting, finetune, rag
    subtype: str | None = None         # binary | multiclass (set by validation)
    target: str | None = None          # required for classification, regression, forecasting
    time: str | None = None            # time column; required for forecasting
    groups: list[str] = []             # entity / series ID columns (group K-fold, panels)
    horizon: int | None = None         # forecasting steps ahead; required for forecasting
    frequency: str | None = None       # pandas offset alias; inferred if None (SPEC-05)
    text: str | list[str] | None = None   # text field(s) for finetune / rag (SPEC-06)
    positive_label: str | None = None  # optional for binary classification
    notes: str | None = None           # free text from the user, echoed in report
```

Validation rules:
- `classification`, `regression`, `forecasting` need `target` present in the data.
- `classification`: target must have 2 to 1,000 distinct non-missing values; else `InputError`
  suggesting regression when > 1,000 or numeric.
- `regression`: target must be numeric (or numbers stored as text, converted with a warning).
- The target, time and group columns are removed from `ctx.feature_columns()`.

### 4.2 Categories

`quality`, `target`, `coverage`, `information`, `temporal`, `text`. All supervised checks in this
phase use category `target`.

### 4.3 Rubric file

`src/surveyor/scoring/rubrics.toml`:

```toml
rubric_version.
rubric_version = "1.4.0"

[tasks.any.categories]
quality = 0.50
coverage = 0.25
information = 0.25

[tasks.classification.categories]
quality = 0.25
target = 0.35
coverage = 0.20
information = 0.20

[tasks.regression.categories]
quality = 0.25
target = 0.35
coverage = 0.20
information = 0.20

[tasks.clustering.categories]       # used from SPEC-05
quality = 0.25
coverage = 0.25
information = 0.50

[tasks.representation.categories]   # used from SPEC-05
quality = 0.30
coverage = 0.20
information = 0.50

[tasks.forecasting.categories]      # used from SPEC-05
quality = 0.20
temporal = 0.80

[tasks.finetune.categories]         # used from SPEC-06
quality = 0.10
text = 0.70
coverage = 0.20

[tasks.rag.categories]              # used from SPEC-06
quality = 0.10
text = 0.60
coverage = 0.30

# Check weights default to 1.0. Override per task:
[tasks.classification.checks]
"quality.balance" = 0.0
"target.leakage" = 2.0
"target.signal" = 2.0
"target.balance" = 1.5
"coverage.discrepancy" = 0.0
"info.conditioning" = 0.5
"info.spectrum" = 0.5
"info.redundancy" = 0.5

[tasks.regression.checks]
"quality.balance" = 0.0
"target.leakage" = 2.0
"target.signal" = 2.0
"coverage.discrepancy" = 0.0
"info.conditioning" = 1.0
"info.spectrum" = 0.5
"info.redundancy" = 0.5

# coverage.discrepancy is shown and not scored: observed data is never as even as a designed
# set of points (proposal 0022).
[tasks.any.checks]
"quality.balance" = 0.0
"coverage.discrepancy" = 0.0

# SPEC-04 gives info.spectrum a low weight in the supervised tasks and info.redundancy a low
# weight everywhere, without a number: 0.5 here (proposal 0032).

# Groups leave empty space between them, so for clustering the checks that measure empty
# space inform and don't judge (proposal 0038).
[tasks.clustering.checks]
"quality.balance" = 0.0
"coverage.discrepancy" = 0.0
"coverage.holes" = 0.0
"coverage.density" = 0.0
"coverage.pairwise" = 0.0
"info.redundancy" = 0.5

[tasks.representation.checks]
"quality.balance" = 0.0
"coverage.discrepancy" = 0.0
"info.redundancy" = 0.5

# quality.balance informs and doesn't judge (proposal 0028). The tasks below have no other
# check weight yet.
[tasks.forecasting.checks]
"quality.balance" = 0.0

[tasks.finetune.checks]
"quality.balance" = 0.0

[tasks.rag.checks]
"quality.balance" = 0.0
```

Changing any number in this file bumps `rubric_version` (MAJOR if a default weight changes).

### 4.4 Supervised checks

All: category `target`, `applies_to = {classification, regression}` unless stated,
`requires = {"target"}`. Model-based checks use `ctx.sample(config.target.max_model_rows=50_000,
"model")`, stratified by target for classification (implement stratified sampling in
`ctx.sample(..., stratify=col)`; a MINOR addition to SPEC-00's context API).

Shared preprocessing for model-based checks (`surveyor.models.prep`): numeric features as is
(NaN allowed); categorical and boolean features ordinal-encoded with unknown/missing as NaN and
passed to `HistGradientBoosting*` through `categorical_features`; categorical columns with more
than 255 levels keep the 254 most frequent and map the rest to one "other" code; `text`,
`identifier`, `datetime` columns are excluded. Cache the prepared matrix under
`cache_keys.MODEL_MATRIX`.

#### target.validity (v1.0.0) — blocking

Metrics: `target_missing_rate`; for classification `n_classes`, `min_class_count`; for regression
`n_unique`, `std`.

FAIL (blocking) when any of: target missing rate > 0.50; classification with fewer than 2
classes after dropping missing; regression with `std == 0`; fewer than 30 rows with a target.

Otherwise score = `ramp(target_missing_rate, 0.0, 0.30)`. WARN note if regression target has
≤ 10 distinct values ("may be better treated as classification or ordinal").

#### target.balance (v1.0.0) — classification only

Metrics: class counts and shares; `imbalance_ratio = max_count / min_count`;
`norm_entropy = H(p) / log(K)` where `H(p) = −Σ p_k log p_k`; `min_class_count`.

Score: `blend([(ramp(min_class_count, good=200, bad=20), 0.5), (ramp(norm_entropy, good=0.90,
bad=0.40), 0.5)])`. If `min_class_count < 10`, severity FAIL (not blocking).

Recommendations: when `norm_entropy < 0.7`, suggest stratified splits, class weights and
reporting per-class metrics; when `min_class_count < 50`, suggest collecting more minority data.

Evidence: class table (labels masked if rare per R-00.23 — but class labels are always shown
when the target has ≤ 20 classes, because they are needed to read the report), the metrics.

#### target.distribution (v1.0.0) — regression only

Metrics on non-missing target: skewness (Fisher, bias-corrected), excess kurtosis, `mode_share`
(share of the single most common value; detects zero inflation), `n_unique`, quantiles
(1, 5, 25, 50, 75, 95, 99).

Score: `blend([(ramp(abs(skew), 1.0, 5.0), 0.4), (ramp(kurtosis, 3.0, 30.0), 0.3),
(ramp(mode_share, 0.10, 0.60), 0.3)])`.

Recommendations: skew > 1 and all values > 0 → log transform; mode share > 0.3 → zero-inflated
or two-part model.

#### target.leakage (v2.1.0) — blocking

Idea: a single feature that predicts the target almost perfectly is usually leakage (a copy of
the target, a value recorded after the outcome, or an ID that encodes it).

For each feature column `f` (cap at 200 features; if more, take the 200 with highest mutual
information computed by `mutual_info_classif`/`mutual_info_regression` on a 10,000-row sample):
- fit `HistGradientBoosting{Classifier,Regressor}(max_depth=3, max_iter=50,
  random_state=...)` on `f` alone with 3-fold CV (task-aware splitter, R-02.6)
- classification metric: macro one-vs-rest ROC AUC from `cross_val_predict(...,
  method="predict_proba")`; regression metric: out-of-fold R².

For a numeric feature in a regression task, the metric is the larger of the out-of-fold R² and the
squared Spearman rank correlation with the target, computed on the rows where both are present (at
least 30). A small model can't reproduce extreme values, so R² alone misses a copy of a target with
a long tail.

Flags:
- `leak`: AUC ≥ 0.99 or R² ≥ 0.98
- `suspect`: AUC ≥ 0.95 or R² ≥ 0.90
- `id_signal`: an `identifier`-typed column (checked separately, encoded as its rank) reaching
  `suspect` level

- `checked`: a column named in `config.target.checked_columns` that would be `suspect` or
  `id_signal`. The user has confirmed that it is recorded before the outcome. It doesn't count in the
  score, gets no recommendation, and is listed in the summary and the evidence. A `leak` stays a
  `leak`, also for a checked column. A name that is not a column is an `InputError` with code
  `COLUMN_NOT_FOUND`.

Score: 0.0 if any `leak`; else `ramp(n_suspect + n_id_signal, good=0, bad=3)`. When there is a
suspect, a recommendation says how to mark a column as checked.
Severity: FAIL and blocking when any `leak`. Suspects alone give at most WARN.

Evidence: top 10 features by single-feature metric with their values and flags.
Recommendations: "Check when `<feature>` is recorded relative to the outcome."

Config: `leak_auc=0.99`, `leak_r2=0.98`, `suspect_auc=0.95`, `suspect_r2=0.90`,
`max_features=200`.

#### target.label_consistency (v1.0.0)

Rows whose feature values are identical (after excluding identifier columns) but whose targets
differ. Group by all feature columns (missing treated as a value).
- classification: `conflict_rate` = rows in groups with more than one distinct label / rows in
  groups of size ≥ 2. Also `affected_share` = those rows / all rows.
- regression: within duplicate groups, `cv_within` = mean of (std / (|mean| + 1e-12)) of the
  target; conflict if `cv_within > 0.1`.

Score: `ramp(affected_share, good=0.005, bad=0.05)`. If there are no duplicate feature groups,
score 1.0 with confidence 0.5 and summary "No repeated feature rows; consistency not testable."

#### target.signal (v2.0.0)

Does the data contain learnable signal for the target at all?

Model: `HistGradientBoosting{Classifier,Regressor}(max_iter=200, learning_rate=0.1,
early_stopping=False, random_state=...)`; 5-fold task-aware CV on the model sample.
With K > 5 classes, `max_iter = max(10, 1000 // K)`, so that a model has about 1,000 trees at most.
Baseline: `DummyClassifier(strategy="prior")` / `DummyRegressor(strategy="median")`.

Metrics:
- classification: out-of-fold macro OVR ROC AUC, balanced accuracy, log loss (model and
  baseline), per-fold AUC std.
- regression: out-of-fold R², MAE (model and baseline), relative MAE = MAE_model / MAE_baseline,
  per-fold R² std.

Store out-of-fold predictions (probabilities or values) and fold assignments in
`cache_keys.CV_PREDICTIONS` for reuse by SPEC-04.

Score: classification `ramp(auc, good=0.85, bad=0.55)`; regression `ramp(r2, good=0.60,
bad=0.0)`. Confidence: `1 − min(1, fold_std / 0.1)` blended 50/50 with
`ramp(n_model_rows, 5000, 200)`.

If the model does worse than the baseline (classification log loss above baseline, or
regression relative MAE > 1), summary says so and severity FAIL (not blocking: the data may
still be fine for a different target definition).

Note in explanation: this measures whether signal exists, not how good a tuned model would be.

#### target.learning_curve (v2.0.0)

Would more data help? Using the same model and splitter as `target.signal`, train on fractions
`[0.1, 0.25, 0.5, 0.75, 1.0]` of each training fold (seeded subsampling) and score on the
validation fold. Metric: AUC or R² as in `target.signal`.

Metrics: curve points (mean and std per fraction); `tail_slope` = (score at 1.0 − score at 0.5)
divided by log2(1.0/0.5) = 1, i.e. gain per doubling of data at the end of the curve.

This check is informational about sufficiency, scored as:
`score = ramp(tail_slope, good=0.005, bad=0.05)`. A steep tail means the model is still
data-hungry. Summary examples: "Score still rising 0.04 per doubling: more data likely helps."

Skipped when the model sample has fewer than 200 rows. Adds a line figure spec
(`evidence["_figures"]`).

#### target.sample_sufficiency (v1.0.0)

Rules of thumb for rows relative to features:
- classification: events per variable `epv = min_class_count / n_encoded_features`, where
  `n_encoded_features` counts each categorical column as (levels − 1), capped at 20 per column.
- regression: `rpv = n_rows_with_target / n_encoded_features`.

Score: classification `log_ramp(epv, good=20, bad=2)`; regression `log_ramp(rpv, good=50,
bad=5)`. Explanation cites the events-per-variable heuristic (Peduzzi et al. 1996; Riley et
al. 2020) and notes that tree models are less sensitive than linear ones.

## 5. Configuration

```toml
rubric = ""                    # path to a custom rubric file; empty = built-in

[target]
max_model_rows = 50_000
cv_folds = 5
checked_columns = []           # strong features that you checked for leakage
```

`survey(checked_columns=...)` and `surveyor scan --checked-columns a,b` set the same list.

Plus per-check keys under `[checks."target.*"]` as listed in 4.4.

## 6. Evidence and output schema

Report schema 1.2 (additive): `report.task` holds the full `TaskSpec`.

## 7. Tests

| Check | Planted flaw | Expected |
|---|---|---|
| target.validity | target 60% missing | blocking FAIL, verdict NO-GO |
| target.balance | `with_imbalance(minority_share=0.01)` on n=2000 | score ≤ 0.5 |
| target.distribution | lognormal(σ=2) target | score ≤ 0.5, log-transform recommendation |
| target.leakage | `with_leakage(kind="copy")` | blocking FAIL |
| target.leakage | `with_leakage(kind="noisy_copy")` (target + N(0, 0.3σ)) | suspect flagged |
| target.leakage | ID column sorted by target | id_signal flagged |
| target.label_consistency | duplicate 10% of rows with flipped labels | score ≤ 0.5 |
| target.signal | `with_random_labels` | score ≤ 0.3, FAIL |
| target.signal | `make_tabular(signal=2.0)` | score ≥ 0.8 |
| target.learning_curve | n=300 strong signal vs n=20,000 same generator | larger n has higher score |
| target.sample_sufficiency | 100 rows, 40 features | score ≤ 0.5 |

Ladders: label noise 0→0.4 on `target.signal` (monotone); minority share 0.5→0.01 on
`target.balance`.

End-to-end: `make_tabular` clean → verdict GO or CAUTION, never NO-GO across 5 seeds; with copy
leakage → NO-GO across 5 seeds.

## 8. Calibration additions

Tasks set on existing manifest entries: `iris` (classification), `wine` (classification),
`breast_cancer` (classification), `diabetes` (regression), `adult` (classification, network).
Add known-bad variants: `breast_cancer+copy_leak`, `wine+random_labels`, `adult+minority_1pct`.
Expectations in SPEC-CAL.

## 9. Concept docs to write

`leakage.md`, `class-imbalance.md`, `cross-validation.md`, `learning-curves.md`,
`events-per-variable.md`, `roc-auc.md`, `r-squared.md`.

## 10. Acceptance criteria

- [ ] All checks implemented; rubric loads; task shortcuts work from API and CLI.
- [ ] Section 7 tests pass; ladders monotone.
- [ ] Calibration: all Phase 2 expectations in SPEC-CAL met.
- [ ] `0.1.0` published on TestPyPI, installed in a fresh environment, `surveyor scan` works;
      then published to PyPI after reviewer approval.
- [ ] README has a quick start that matches the released behaviour.

## 11. Open questions

- Should `target.signal` also try a linear model to show whether structure is linear? Deferred;
  SPEC-04's information measures partly answer it.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-17): report schema number is 1.2 (proposal 0006).
- 2.0.0 (2026-12-17): `target.leakage` also compares ranks for numeric features in regression
  (proposal 0014); `target.signal` and `target.learning_curve` grow fewer trees with more than 5
  classes, and R-02.7 covers up to 10 classes (proposal 0015).
- 2.1.0 (2026-12-17): `target.checked_columns` lets the user confirm strong features, so that they
  stop counting as suspects (proposal 0017).
- 2.2.0 (2026-12-23): `coverage.discrepancy` has weight 0 in the built-in rubric, which is
  version 1.1.0 (proposal 0022).
- 2.3.0 (2026-12-23): `quality.balance` has weight 0 in the built-in rubric, which is version
  1.2.0 (proposal 0028).
- 2.4.0 (2026-12-26): the rubric printed in 4.3 is the built one, version 1.4.0: the weights of
  the information checks (1.3.0, proposal 0032) and weight 0 for `coverage.holes`,
  `coverage.density` and `coverage.pairwise` in the task `clustering` (1.4.0, proposal 0038).
