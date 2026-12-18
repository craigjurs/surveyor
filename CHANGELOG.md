# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Spec changes are in
`specs/CHANGELOG.md`.

## [Unreleased]

## [0.1.0] - 2026-12-17

Phase 2, tasks and scoring. Not published to PyPI yet.

### Added

- Tasks: `classification` and `regression`, with `target`, `time`, `groups` and more, from Python
  (`survey(..., task=..., target=...)`) and the command line (`--task`, `--target`).
- Eight checks on the target: `target.validity`, `balance`, `distribution`, `leakage`,
  `label_consistency`, `signal`, `learning_curve` and `sample_sufficiency`.
- Weights for each task in `scoring/rubrics.toml`, and your own with `rubric=` or `--rubric`.
- `surveyor.testing`: `with_leakage`, `with_imbalance`, `with_label_noise` and `with_random_labels`.
- Report schema 1.2: the full task, and `overall.held_back_by`. Older reports still load.
- A release workflow. It has not been used.
- `checked_columns`, in Python, in the configuration and as `--checked-columns`: strong features that
  you checked for leakage stop counting as suspects.
- `target.leakage` also compares ranks for numbers, so it finds a copy of a target with a long tail,
  and copies in small datasets.

### Changed

- One check below 0.30 turns a GO into CAUTION, and the report names it.
- `quality.outliers` 3.0.0 judges columns with a long tail, such as prices, on a log scale. Their
  large values no longer count as outliers.
- Targets with more than 5 classes get a quick model with fewer rounds, which is up to 3 times faster.
- Rubric 1.0.0: weights differ by task.
- More text counts as missing, such as `?` and `#N/A`, also with spaces around it. A custom
  `io.na_values` still replaces the list.
- Columns named `Unnamed: 0` that count the rows are identifiers.
- The command line no longer lists checks that are for another task. The report still does.

### Fixed

- `quality.outliers` failed on a numeric column with nothing but infinity.

## [0.0.2] - 2026-12-17

Phase 1, profile and quality. Not published to PyPI.

### Added

- Seven quality checks: `quality.missing`, `duplicates`, `outliers`, `constant`, `cardinality`, `types`
  and `size`.
- Column types, with overrides through `schema=`, `[schema]` and `--schema-override`.
- `surveyor profile` and `surveyor.profile_data()`: column types, likely target, time, group and text
  columns. No check runs.
- Loading TSV, text, Parquet, Excel, JSON and JSON Lines files, files that aren't UTF-8, and files
  with repeated column names.
- Report schema 1.1: column types, loading warnings and schema overrides. 1.0 reports still load.
- A reference page for each check in `docs/checks/`.
- Reference datasets with known errors in `data/reference/`, and `python -m benchmarks.reference` to
  compare Surveyor's findings with the answer keys.
- `surveyor.testing`: `with_outliers`, `with_constant` and `with_mixed_types`.

### Changed

- Rubric 0.2.0: the `other` category has no weight, so confidence is out of six categories.
- `--fail-under` also exits with 1 when the verdict is INCOMPLETE.
- `typer` 0.20 or later is required.

### Removed

- The placeholder check `meta.row_count`.

## [0.0.1] - 2026-12-17

Phase 0, the foundation. Not published to PyPI.

### Added

- The check contract, registry and plugin entry point `surveyor.checks`.
- A runner that isolates failures, with a separate random stream for each check.
- Score helpers, aggregation, grades and verdicts.
- JSON and HTML reports, with JSON Schema 1.0.
- The `surveyor` command: `scan`, `checks list`, `explain`, `tasks`, `schema` and `version`, all with
  `--json`.
- Configuration from `pyproject.toml`, `surveyor.toml`, a file or keyword arguments.
- `surveyor.testing`: synthetic data, planted missing values and duplicates, and check assertions.
- The calibration harness, with iris as its first dataset.
- The placeholder check `meta.row_count`. Phase 1 removes it.
