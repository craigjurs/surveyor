# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Spec changes are in
`specs/CHANGELOG.md`.

## [Unreleased]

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
