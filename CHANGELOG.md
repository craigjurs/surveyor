# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Spec changes are in
`specs/CHANGELOG.md`.

## [Unreleased]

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
