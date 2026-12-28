---
spec_id: SPEC-01
title: Loading, schema inference and basic quality checks
version: 4.4.0
status: Approved
depends_on: [SPEC-00@^3]
last_updated: 2026-12-28
---

# SPEC-01 Profile and basic quality (tabular)

## 1. Purpose

Teach Surveyor to load tabular data, work out what kind of thing each column is, and run the
task-independent quality checks every dataset needs. At the end, `surveyor scan data.csv` gives a
readable report about missing values, duplicates, outliers, constant columns, cardinality, type
problems and size.

## 2. Scope

**In scope:** file loaders, schema inference with user overrides, seven quality checks, removal
of the Phase 0 placeholder check.

**Out of scope:** anything that needs a target or task (Phase 2), text corpora (Phase 6).

## 3. Requirements

- **R-01.1** `surveyor.io.load(path, **opts)` reads `.csv`, `.tsv`, `.txt` (delimiter sniffed
  with `csv.Sniffer` on the first 64 KiB), `.parquet` (extra `io`), `.xlsx` (extra `io`, first
  sheet unless `sheet=` given), `.json` (records orient) and `.jsonl`. A DataFrame passes
  through unchanged.
- **R-01.2** Unsupported extensions raise `InputError` listing supported ones. A missing extra
  raises `InputError` naming the extra to install.
- **R-01.3** Loading never changes values except: column names are converted to `str`;
  duplicate column names get suffixes `__2`, `__3` and a warning is recorded in
  `report.dataset.warnings`.
- **R-01.4** The profiler assigns every column exactly one inferred type from section 4.2.
- **R-01.5** Users can override inferred types with `schema={"col": "categorical", ...}` in
  `survey()` or `[schema]` in config. Overrides are recorded in the report.
- **R-01.6** The profiler result is stored in `ctx.schema` and in `report.dataset.columns`.
- **R-01.7** The seven checks in section 4.3 are implemented with the exact metrics, score
  mappings and defaults given.
- **R-01.8** The placeholder check `meta.row_count` is removed.
- **R-01.9** Profiling a 1,000,000 × 50 numeric frame takes under 30 seconds on a 2020-era
  laptop (benchmark test marked `slow`).
- **R-01.10** Every check in this phase has a planted-flaw detection test and a no-false-alarm
  test, using `surveyor.testing`.
- **R-01.11** (added in 1.1.0) `surveyor profile PATH [--json] [--schema-override col=type ...]`
  loads the data and runs schema inference only, with no checks. Output: `n_rows`, `n_columns`,
  encoding and loader used, the `ColumnSchema` for every column, `warnings`, and
  `candidates`: lists of likely `target` columns (non-identifier columns named like
  `(?i)target|label|class|outcome|y|churn|default|price|sales|amount`, or the last column),
  likely `time` columns (inferred `datetime`), likely `groups` columns (identifiers or
  categoricals whose values repeat across many timestamps), and likely `text` columns. Each
  candidate carries a one-line reason. Candidates are hints for the skill suite, never
  decisions.
- **R-01.12** (added in 1.1.0) `surveyor profile` finishes in under 10 seconds for 1,000,000 rows
  × 50 columns (it samples for string tests as in 4.2) and never prints cell values except
  category labels with at least `privacy.min_label_count` rows (top 5 per column).
- **R-01.13** (added in 4.1.0) `quality.balance` lists the share of every value of each column
  with few values, as section 4.3 says. It has weight 0 in the built-in rubric and never fails
  (proposal 0028).

## 4. Design and algorithms

### 4.1 Loading defaults

- CSV: `pandas.read_csv(..., low_memory=False)`, encoding tried in order `utf-8`, `utf-8-sig`,
  `latin-1`; the encoding used is recorded. Strings `"", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN",
  "-NaN", "-nan", "1.#IND", "1.#QNAN", "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan",
  "null", "-", "?"` are read as missing (pandas defaults plus `"-"` and `"?"`), also with
  spaces around them. The list is configurable as `io.na_values`.
- No automatic date parsing at load time. Date detection happens in the profiler.

### 4.2 Schema inference

Inferred types (`ColumnType` enum): `numeric_continuous`, `numeric_discrete`, `boolean`,
`categorical`, `datetime`, `text`, `identifier`, `constant`, `empty`.

`ColumnSchema` fields: `name`, `dtype` (pandas dtype string), `inferred` (`ColumnType`),
`n_missing`, `missing_rate`, `n_unique` (excluding missing), `unique_ratio` (n_unique /
non-missing count), `overridden: bool`, `notes: list[str]`.

Rules, applied in order to the non-missing values `v` of each column (on a sample of at most
`profile.max_rows` = 100,000 rows for the string tests; counts use the full column):

1. `len(v) == 0` → `empty`.
2. `n_unique <= 1` → `constant`.
3. pandas bool dtype, or the set of lower-cased stripped string values is a subset of one of
   `{0,1}`, `{"true","false"}`, `{"t","f"}`, `{"yes","no"}`, `{"y","n"}` and `n_unique == 2` →
   `boolean`.
4. datetime64 dtype → `datetime`. For object/string columns: try
   `pd.to_datetime(sample, errors="coerce", format="mixed")` on up to 1,000 values; if at least
   95% parse and fewer than 50% of the values are purely numeric strings → `datetime`.
5. Numeric dtype (int or float, excluding bool):
   - integer-valued (all values equal their rounding), `n_unique > 20`, and the column name
     matches the **key pattern** `(?i)(^id$|_id$|^id_|uuid|^key$|_key$)` → `identifier`. If
     `unique_ratio < 0.99`, add note `"key column: values repeat"`. A key names a thing; its
     size means nothing, so neither uniqueness nor row order is asked of it.
   - integer-valued and `n_unique <= max(20, 0.05 ×
     len(v))` → `numeric_discrete`, add note `"low-cardinality integer: may be categorical"` if
     `n_unique <= 20`.
   - integer-valued, `unique_ratio >= 0.99`, monotonic increasing or decreasing after sorting
     by row order, and column name matches `(?i)(index|^unnamed: \d+$)` → `identifier`.
   - otherwise → `numeric_continuous`.
6. Object/string columns: if at least 90% of values parse with `pd.to_numeric` → treat as
   numeric with rule 5 and add note `"numbers stored as text"` (the `quality.types` check
   reports it). Exception: if more than 10% of the numeric-looking strings have length > 1 and
   a leading zero (zip codes, account codes), skip this rule and continue with rule 7, adding
   note `"leading zeros: kept as text"`. Strings with thousands separators (`"1,234"`) do not
   parse unless `io.thousands` is set; they fall through and `quality.types` reports them.
7. Remaining string columns: compute mean number of whitespace-separated tokens `t̄` and mean
   character length `l̄`. If `t̄ >= 5` or `l̄ >= 50` → `text`.
8. If `unique_ratio >= 0.95` and `len(v) >= 50` → `identifier`.
9. Otherwise → `categorical`.

Profiler API: `surveyor.profile.infer_schema(df, overrides=None, config=None) ->
dict[str, ColumnSchema]`. The runner calls it before any check and stores it in `ctx.schema`.

Helper views on the context (used by all later phases):
`ctx.columns_of(*types, exclude=())`, `ctx.numeric_columns()` (continuous + discrete),
`ctx.categorical_columns(max_levels=None)` (categorical + boolean), `ctx.feature_columns()` (all
columns except target, time, group/id columns declared in the task, `identifier`, `constant`,
`empty`).

### 4.3 Quality checks

All checks below: category `quality`, `applies_to = {ANY}`, not blocking unless stated.
"Feature columns" means `ctx.feature_columns()`; in Phase 1 there is no target yet, so it is all
columns except identifier, constant and empty.

#### quality.missing (v1.0.0)

Raw metrics:
- `cell_rate` = missing cells / (rows × feature columns)
- `row_rate` = rows with any missing feature / rows
- per-column `missing_rate`
- `frac_cols_over_50` = share of feature columns with missing_rate > 0.50
- informative missingness: for each column `c` with 1% ≤ missing_rate ≤ 99%, build the
  indicator `m_c`. For every other numeric column `x`, compute |point-biserial correlation(m_c,
  x)| on rows where `x` is present; for every categorical column `z` (≤ 50 levels), compute
  Cramér's V (bias-corrected, Bergsma 2013) between `m_c` and `z`. Report pairs with value ≥ 0.30
  (top 20 by value). Use at most 50 columns with missing values (highest rates first) and the
  `ctx.sample(max_rows, "missing")` rows.

Score:
```
score = blend([(ramp(cell_rate, good=0.02, bad=0.30), 0.6),
               (ramp(frac_cols_over_50, good=0.0, bad=0.50), 0.4)])
```
Recommendations: list columns over 50% missing ("consider dropping or collecting more");
mention informative missingness pairs ("missingness depends on X: imputation with a missing
indicator is safer than dropping rows").

Evidence: `cell_rate, row_rate, frac_cols_over_50, columns: [{name, missing_rate}]` (sorted
descending, all columns with any missing), `informative_pairs: [{column, related_to, measure,
value}]`.

Config keys: `good_cell_rate=0.02`, `bad_cell_rate=0.30`, `col_drop_threshold=0.50`,
`informative_threshold=0.30`.

#### quality.duplicates (v1.2.0)

Raw metrics:
- `exact_rate` = share of rows that duplicate an earlier row (`df.duplicated(keep="first")`),
  using all columns.
- `hidden_rate` = same, after dropping the **row keys** and the time column (if declared
  later); catches rows that differ only by an ID. A row key is an `identifier` column that
  does not carry the note `"key column: values repeat"` and for which one of these holds: the
  column name matches the key pattern of section 4.1 rule 5; or it matches the row number
  pattern `(?i)(index|^unnamed: \d+$)`; or the user set the type with a schema override. Any
  other `identifier` stays in the comparison: a key that repeats says what a row belongs to,
  and a unique name says what the row is.

Score: `ramp(max(exact_rate, hidden_rate), good=0.01, bad=0.20)`.

Task `forecasting`: the time column and the group columns stay in the comparison for hidden
duplicates. Two rows are duplicates only if they are the same series at the same time with the
same values. (Rows that share a time and differ are counted by `ts.index_integrity`.)

Evidence: both rates, counts, `n_duplicate_groups`, size of the largest duplicate group.
Config: `good_rate=0.01`, `bad_rate=0.20`.

#### quality.outliers (v3.0.0)

Applies to `numeric_continuous` columns only. Requires `numeric>=1`.

Long tails: quartile skewness is `(Q1 + Q3 - 2 * median) / (Q3 - Q1)`. If a column has no negative
value, its quartile skewness is above 0.2, and the logarithms of its positive values have more even
tails, the rules below run on those logarithms. Tail ratio is the larger of `up / down` and
`down / up`, where `up = P95 - median` and `down = median - P5`. The logarithms need a smaller tail
ratio than the values. Zeros then count as normal
values. The method name gets the suffix `_log`, and the fences are converted back.

Per column, on non-missing values:
- modified z-score (Iglewicz and Hoaglin 1993): `z = 0.6745 × (x − median) / MAD`; outlier if
  `|z| > 3.5`.
- if `MAD == 0`, use the IQR rule with factor 3: outlier if `x < Q1 − 3·IQR` or
  `x > Q3 + 3·IQR`; if `IQR == 0` too, outlier if `x != median` and the column's non-median share
  is below 1% (otherwise no outliers).
- `rate_c` = outliers / non-missing.

Multivariate (evidence only, no score effect): `IsolationForest(n_estimators=200,
contamination="auto", random_state=<from ctx rng>)` on median-imputed, robust-scaled numeric
columns (`RobustScaler`), sample `ctx.sample(50_000, "outliers")`; report
`iforest_flag_rate = mean(predict == -1)` on that sample.

Score: `ramp(mean(rate_c over columns), good=0.01, bad=0.10)`.

Evidence: per column `{name, rate, method, lower_fence, upper_fence}` (fences are quantile-level
numbers, allowed under R-00.23), `iforest_flag_rate`.

#### quality.constant (v1.0.0)

Flags `constant` columns and quasi-constant columns: the most common value (including missing as
a value) covers ≥ 99% of rows. Share `frac_flagged` = flagged / all columns.

Score: `ramp(frac_flagged, good=0.0, bad=0.30)`. Evidence: list of flagged columns with
`top_share`. Config: `quasi_threshold=0.99`.

#### quality.cardinality (v1.0.0)

For `categorical` columns:
- high cardinality: `n_unique > 50` and `unique_ratio > 0.05`
- rare levels: levels with count < `max(5, 0.01 × n_rows)`; `rare_share_c` = rows in rare levels
  / non-missing rows.

`frac_high` = share of categorical columns with high cardinality; `mean_rare` = mean of
`rare_share_c`.

Score: `blend([(ramp(frac_high, 0.0, 0.5), 0.5), (ramp(mean_rare, 0.02, 0.30), 0.5)])`.
Skipped if there are no categorical columns. Evidence: per column `n_unique`, `n_rare_levels`,
`rare_share`, top 10 levels with counts (rare labels masked per R-00.23).

#### quality.types (v1.0.0)

Flags, per column:
- numbers stored as text (profiler note from rule 6)
- mixed types in an object column: between 5% and 90% of non-missing values parse as numbers
- inconsistent spelling: in categorical columns, groups of distinct raw values that collide after
  `str.strip().casefold()` with internal whitespace collapsed (for example `"Yes"`, `"yes "`)
- low-cardinality integer that may be categorical (profiler note): reported but not scored

`frac_flagged` = columns with any of the first three flags / all columns.
Score: `ramp(frac_flagged, 0.0, 0.30)`. Evidence: per flagged column, flag names and example
collision groups (labels, counts; masked if rare).

#### quality.size (v1.2.0)

Raw metrics: `n_rows`, `n_features` (feature columns), `rows_per_feature = n_rows /
max(n_features, 1)`.

Score: `blend([(ramp(n_rows, good=1000, bad=50), 0.5), (log_ramp(rows_per_feature, good=50,
bad=5), 0.5)])`.

Blocking: `blocking = True`, but the check only returns FAIL from the blocking condition when
`n_rows < 30`; for any other low score it caps severity at WARN. (Implement: if
`n_rows < 30`, severity FAIL; else severity is `PASS` or `WARN` by score.)

Task `forecasting`: the hard limit on rows stays. Above it the check returns INFO with the row
count and points to `ts.history`, which judges the length of a series against its horizon.

Task-specific sample size rules arrive in Phase 2 (`sample.sufficiency`).

#### quality.balance (v1.0.0)

Added in 4.1.0 (proposal 0028). Reports how the rows are spread over the values of each column
that has few values. It never fails, and it has weight 0 in the built-in rubric: it informs and
doesn't judge. Whether 80/20 is a problem depends on the use, which the reader knows and the
check doesn't.

Columns: feature columns and the target, of type `categorical` or `boolean`, and numeric columns
with at most `counted_levels` (20) distinct values. For each, `levels`: every value with its
row count and its share of the non-missing rows, largest first. At most `listed_levels` (10)
values are listed, and the rest are summed as `<other>` with the number of values in it. A
value with fewer than `privacy.min_label_count` rows goes into `<rare>` (R-00.23). `top_share`
is the share of the most common value, `missing_rate` is given beside it, and `balance` is the
same list as one line of text.

Other numeric columns: listed under `dominant_values` only when one value fills at least
`dominant_share` (0.5) of the non-missing rows, with that value and its share. A single number
that half the rows share is a default, a floor or a "none" code, and the reader should know.

Columns of type `identifier`, `text`, `datetime`, `constant` and `empty` are not listed.
Category columns with more than `many_levels` (50) values get one line under `many_levels` with
`n_unique` and `top_share`.

Score: always 1.0. Severity: PASS. Confidence 1.0. SKIPPED when no column qualifies.
Summary: names up to three columns whose `top_share` is 0.5 or more, highest first, for example
"The most lopsided columns: capital-loss (95.3% are 0), capital-gain (91.7% are 0),
native-country (91.2% United-States). Balance is listed for 12 columns." If there is none: "No
column has a value that fills half the rows. Balance is listed for 9 columns." The HTML report
shows the levels of each column as a table of shares.

## 5. Configuration

New keys:

```toml
[io]
na_values = [...]   # default: the list in 4.1

[profile]
max_rows = 100_000

[schema]          # user overrides, column = type
# customer_id = "identifier"
```

Plus the per-check keys listed in 4.3 under `[checks."<id>"]`.

## 6. Evidence and output schema

`report.dataset.columns` gains the `ColumnSchema` fields, and `report.dataset` gains
`warnings: list[str]` and `schema_overrides: dict[str, str]`. These are additive, so the report
schema moves to `1.1` (MINOR); readers of `1.0` reports keep working. Update the JSON Schema file
name to `report-1.1.json` and keep `report-1.0.json` for validation of old reports.

## 7. Tests

For each check: `assert_no_false_alarm` on `make_tabular(seed=s)` for 5 seeds, and
`assert_detects` with the planted flaw:

| Check | Planted flaw | Expected |
|---|---|---|
| quality.missing | `with_missing(rate=0.4)` | score ≤ 0.5 |
| quality.missing | `with_missing(rate=0.2, pattern="mar", driver="x0")` | informative pair includes driver |
| quality.duplicates | `with_duplicates(rate=0.25)` | score ≤ 0.5 |
| quality.duplicates | duplicates that differ only in an added `id` column | hidden_rate ≈ planted rate |
| quality.outliers | `with_outliers(rate=0.12)` | score ≤ 0.5 |
| quality.constant | `with_constant(n_cols=3)` on 7 columns | score ≤ 0.5 |
| quality.cardinality | add a 500-level categorical with Zipf(1.5) counts | flagged high and rare |
| quality.types | `with_mixed_types(col, rate=0.3)` and case variants | flagged |
| quality.size | 20 rows | FAIL and NO-GO verdict |

Ladders (`assert_monotone`, min Spearman 0.9): missing rate 0→0.5 in 6 steps; duplicate rate
0→0.3; outlier rate 0→0.15.

Profiler tests: a hand-built frame with one column of each type, including tricky cases:
zip-code-like strings (`"02134"`) stay categorical, dates in mixed formats, `"Y"/"N"` booleans,
and thousands separators (`"1,234"`) reported by `quality.types` but not converted.

## 8. Calibration additions

Add to `benchmarks/manifest.toml` (task `any`): `iris`, `wine`, `breast_cancer`, `diabetes`
(sklearn bundled), and the OpenML `adult` dataset (network, optional). Add degradation ladders
for missing, duplicates and outliers on `wine`. Expectation: clean bundled datasets score
quality ≥ 0.8.

## 9. Concept docs to write

`missing-data.md` (MCAR, MAR, MNAR in plain words), `duplicates.md`, `robust-outliers.md`
(median and MAD), `cardinality.md`, `schema-inference.md`.

## 10. Acceptance criteria

- [ ] All seven checks implemented; placeholder removed.
- [ ] All tests in section 7 pass; ladders monotone.
- [ ] `surveyor scan` on `adult.csv` (downloaded locally) produces a sensible report; the review
      packet includes the category table and the three lowest-scoring checks.
- [ ] `surveyor profile adult.csv --json` lists `class` (or the actual target column) among target candidates.
- [ ] Traceability clean for R-01.*.

## 11. Open questions

- Should `quality.size` move entirely to Phase 2's `sample.sufficiency`? Kept here because a
  tiny dataset is unfit for any task.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-13): `surveyor profile` command, R-01.11 and R-01.12 (proposal 0001).
- 2.0.0 (2026-12-17): more missing-value markers, with spaces ignored (proposal 0007); exported row
  numbers are identifiers (proposal 0010).
- 3.0.0 (2026-12-17): `quality.outliers` 2.0.0 judges columns with a long tail on their logarithms
  (proposal 0013).
- 4.0.0 (2026-12-17): `quality.outliers` 3.0.0 decides on the log scale by the tails of a column
  (proposal 0016).
- 4.1.0 (2026-12-23): `quality.balance` and R-01.13 (proposal 0028).
- 4.2.0 (2026-12-26): for a forecasting task `quality.duplicates` 1.1.0 keeps time and group
  columns in its comparison, and `quality.size` returns INFO above its hard limit (proposal
  0042).
- 4.3.0 (2026-12-28): a whole-number column named like a key is an `identifier` without a test
  of uniqueness or row order; a repeating key carries a note (proposal 0054).
- 4.4.0 (2026-12-28): `quality.duplicates` 1.2.0 sets aside row keys only; a unique name stays
  in the comparison (proposal 0055).
