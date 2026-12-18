# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Spec changes are in
`specs/CHANGELOG.md`.

## [Unreleased]

### Changed

- `surveyor-interpret` explains each technical term in a few words the first time it uses one.
- `surveyor-survey` stops after one scan. It offers to scan a changed copy and does not do it unasked.

## [0.1.1] - 2026-12-17

Skill milestone S1. Not published to PyPI yet.

### Added

- Three agent skills in `skills/`: `surveyor-survey`, `surveyor-interpret` and
  `surveyor-investigate`, with ten playbooks for the checks of Phases 1 and 2. They name no agent
  product, and every step has a shell form and a Python form.
- `surveyor skills list`, `path`, `install` and `instructions`. `install` knows Claude Code, Codex
  and Genie Code, and takes any folder with `--dest`. The skills ship inside the wheel.
- `surveyor digest`: a summary of a report with the findings in order of importance.
- `surveyor diff`: what changed between two reports.
- The report records the weights that applied to the run (`rubric`). Report schema 1.3.
- Each check names its playbooks (`investigate`).
- A Python function for every command: `surveyor.profile_data()`, `list_checks()`, `explain()`,
  `tasks()`, `report_schema()`, `version_info()`, `digest()`, `diff()`.
- `scripts/sync_skills.py` keeps the copies inside the skills equal to their sources.
- A skill evaluation in `evals/skills/`: 15 scenarios, generated datasets and automatic graders.

### Changed

- The module `surveyor.tasks` is now `surveyor.task_setup`, so that `surveyor.tasks()` can be a
  function. The module was not part of the public interface.
- Writing a report creates the folder if it is missing.
- Every check has a new PATCH version because of the `investigate` field. No score changed.

### Fixed

- Surveys that started at the same moment in one program could run without some of the checks.
  The list of checks is now loaded under a lock.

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
