# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Spec changes are in
`specs/CHANGELOG.md`.

## [Unreleased]

## [0.5.0] - 2026-12-27

### Added

- Tasks `finetune` and `rag` for text that a language model is trained on or searches in
  (SPEC-06). `surveyor scan FOLDER_OR_FILE --task rag`, or `surveyor.survey(data, task="rag")`.
- Loaders for text: a folder of documents, a file with one record on each line (JSON Lines),
  a table with a text column, or a list of strings. A folder may hold text, Markdown, HTML,
  code, configuration, PDF (extra `genai`) and Word, PowerPoint and Excel files (proposal
  0050, read with the standard library, no macro is run). Files that could not be read are
  counted by reason.
- Nine checks. `text.validity`: empty records, the wrong encoding, control codes, leftover
  markup. `text.length`: tokens for each record, too short, too long, cut off, and the number
  of pieces a retrieval system will make. `text.duplicates`: exact and near copies, and
  prompts whose answers disagree. `text.pii`: email, phone, card, national number, bank
  account, IP address, and secrets (keys, passwords in addresses). A secret fails the check,
  and blocks the verdict for fine-tuning. `text.finetune_format`: missing parts, chats with
  roles out of order, unfilled template fields, control tokens, refusals. `text.rag_corpus`:
  title, source and date, age, repeated headers and footers, pages without text, files not
  read. `text.contamination`: test records that are in the training text. In the category
  `coverage`, `coverage.text_diversity`: how many subjects the records spread over, and
  `coverage.text_queries`: which of your expected questions have nothing close in the corpus.
- Options `--text-field`, `--prompt-field`, `--response-field`, `--queries`, `--topics` and
  `--eval`, each with the same argument in `surveyor.survey`. Configuration section `[genai]`.
- `surveyor.text.read_corpus` reads records the way a survey does, for your own analysis.
- A built-in embedder (TF-IDF and SVD, no download) and, when you name it, a neural one from
  `sentence-transformers` that must already be on the machine.
- Report schema 1.6: `dataset.text_stats`, and the task fields `prompt` and `response`.
- Ten concept pages (embeddings, LSA, MinHash, detection of personal data, topic entropy,
  query coverage, chunking, contamination, text encoding, fine-tuning format), 21 glossary
  entries, and nine playbooks for the investigate skill. The survey skill knows the two tasks.
- `surveyor.testing.synth`: `make_corpus`, `with_near_dups`, `with_pii`, `with_boilerplate`,
  `with_copies_and_secrets`.
- Twelve benchmark entries for text, one of them the public set Dolly 15k, and five skill
  evaluation scenarios.

### Changed

- In a survey of text, the checks that read rows of a table are skipped (proposal 0051).
- Proposals 0036 to 0045 and 0047 to 0049 are accepted and written into SPEC-05 1.2.0,
  SPEC-00 3.4.0, SPEC-01 4.2.0 and SPEC-02 2.4.0. No behaviour changes: the specs now say what
  0.4.0 does.

### Known limits

- The detectors find patterns. Names and street addresses in running text are not found
  unless the extra `pii` and a language model for it are installed.
- Query coverage with the built-in embedder matches words. It misses about half of the
  questions on absent subjects in a small corpus, and calls a question uncovered when it uses
  other words than the corpus. The check says so in its result.
- Near copies of records under 50 words are undercounted at the default limit (proposal 0051,
  open).
- Scanned PDFs, images and the old binary Office formats (`.doc`, `.xls`, `.ppt`) are counted
  and not read.

## [0.4.0] - 2026-12-24

### Added

- Tasks `forecasting`, `clustering` and `representation` (SPEC-05).
- Ten time series checks, category `temporal`. `ts.index_integrity`: times that can't be read,
  repeated times, uneven steps. `ts.gaps`: missing periods. `ts.history`: whether the history is
  long enough for the horizon. `ts.forecastability`: how much of the series is pattern and how
  much is noise. `ts.seasonality_trend`: strength of season and trend, and whether the level
  wanders. `ts.baseline_backtest`: what the naive, seasonal naive and drift forecasts achieve.
  `ts.intermittency`: demand with many zero periods. `ts.structural_breaks`: changes of level,
  and how much history there is since the last one. `ts.exogenous_leakage`: columns that hold
  the target of the same moment, or show it ahead of time. `ts.outliers`: values that stand
  apart from their neighbours once season and level are taken out (proposal 0047).
- Charts in the HTML report: a numbered map of the groups (cells of at least five rows, no
  single row), the series with its trend, its seasonal pattern and its remainder, the partial
  autocorrelation, and the series with its unusual values marked. `privacy.show_series_values`
  turns the charts of the values off.
- `[clustering] mixed_distance`: `famd` (default), `kprototypes` or `gower` for tables with
  categories, with `gamma` and `gower_max_rows`. `cluster.structure` says when a rare value
  of a category makes the count of groups less certain (proposal 0048).
- `surveyor.testing.synth.with_spikes` and `make_mixed_frame`.
- `ts.forecastability` tests for a random walk with a variance ratio and then scores the
  changes of the series, so that a walk is rated as what it is (proposal 0045).
- `ts.history` scores at most 0.20 when not one test forecast fits into the series, so that
  such a series can't get GO (proposal 0044).
- Two real hierarchies of series in `data/reference/`, each with what is known about it:
  `walmart` (the M5 data, daily units for 30 series of store and category) and `tourism`
  (quarterly trips in Australia, 304 series). `python -m benchmarks.reference_series` builds
  them again from their sources.
- statsmodels is a requirement, no longer the extra `ts` (proposal 0049). The extra name
  stays and is empty.
- Three clustering checks, category `information`. `cluster.tendency`: whether rows bunch at
  all (Hopkins statistic). `cluster.structure`: the number of groups by the gap statistic,
  silhouette and BIC, and how well they are separated. `cluster.stability`: whether the same
  groups come back from another part of the data.
- Frequency and season length are read from the time column and written to the report
  (`task.frequency`, `task.season_length`, `task.season_length_from`). Many series in one table
  are told apart by `groups`, scored one by one and combined as half the median and half the
  10th percentile.
- With a `time` column, `target.signal`, `target.leakage`, `target.learning_curve` and
  `info.target_information` test each model on rows later than those it learned from, with a
  gap of `horizon` (R-05.20). Without a time column their results are unchanged.
- Settings `[clustering]` (`k_max`, `bootstrap`) and `[timeseries]` (`season_length`,
  `max_series`, `known_future`, `backtest_folds`), and `privacy.show_series_ids`.
- `surveyor.testing.synth`: `make_blobs_frame`, `make_uniform_frame`, `make_series`,
  `with_ts_gaps`, `with_breaks`.
- The advice of the time series checks carries good forecasting practice: test on later
  periods and never on a random split, keep the simple forecasts in every comparison, average
  a few models, give a range. Concept page `forecasting-good-practice`.
- Sixteen concept pages, seven investigation playbooks (`time-index-repair`,
  `forecast-readiness`, `intermittent-demand-options`, `break-review`,
  `time-leakage-forensics`, `cluster-validity`) and two glossary sections.

### Changed

- The report schema is 1.5 and the built-in rubric 1.4.0.
- For a forecasting task, `quality.duplicates` keeps the time and series columns in the
  comparison, and `quality.size` points to `ts.history` instead of judging rows per feature.

## [0.3.1] - 2026-12-24

### Added

- A glossary, `docs/concepts/glossary.md`: the statistical words of a report in one or two plain
  sentences each, with a link to the concept page and to a free outside source. The interpret
  skill carries it and uses it for single terms.

### Changed

- `info.conditioning` warns and never fails. A check that can only warn (`info.conditioning`,
  `info.spectrum`, `info.redundancy`) no longer turns a GO into CAUTION, whatever its score
  (proposal 0035, SPEC-00 3.3.0). Scores and weights are unchanged.
- Proposals 0030 to 0035 are accepted and written into SPEC-04 1.1.0 and SPEC-00 3.3.0.
- The speed test of R-02.7 times the quality and target checks.

## [0.3.0] - 2026-12-23

### Added

- Six information checks (SPEC-04). `info.spectrum`: how many independent directions the
  columns have. `info.noise_floor`: how many of them stand above noise. `info.conditioning`:
  whether numeric features repeat each other so closely that a linear model becomes unstable.
  `info.relevance`: how much each feature says about the target on its own, with a test against
  chance and an interval. `info.redundancy`: which features repeat each other, and a ranking of
  features that are relevant without repeating. `info.target_information`: how much of the
  uncertainty about the target a quick model removes.
- The category "information" counts in the overall score. The built-in rubric is version 1.3.0.
- Settings `[information]`, among them `resample`, `discrete_strength`, `erank_from` and
  `calibrate_predictions`. Each switches one of the proposals 0030, 0031, 0033 and 0034 off.
- Mutual information comes from `surveyor.information.knn_mi`, the estimators of scikit-learn
  written with sorted arrays: two to three times faster, and spread over the processors
  (ADR-0022).
- `surveyor.testing.synth.with_redundant` and `with_noise_features`.
- Nine concept pages and four investigation playbooks: `redundancy-pruning`,
  `relevance-deep-dive`, `collinearity-fixes`, `structure-check`.

## [0.2.1] - 2026-12-23

### Added

- `quality.balance`: every report lists what share of the rows holds each value, for category
  columns, yes/no columns and number columns with few values, and names the most lopsided
  columns. It informs and doesn't count in any score (proposal 0028). The built-in rubric is
  version 1.2.0.
- A survey tests the maths library of the machine in under a millisecond. Where `a @ b` is
  wrong, the report says so in its notes on the data, and the confidence of the checks that fit
  models is at most 0.5 (proposal 0029).
- The digest has a section "Balance of the columns", and the interpret skill gives it in its
  answer.

### Fixed

- Coverage results no longer depend on the processor. With NumPy 1.23.5, on a processor that its
  OpenBLAS takes for Cooper Lake, `a @ b` returns wrong numbers, and the coverage checks then
  skipped or reported other scores. Surveyor's own matrix products now avoid BLAS (ADR-0021).

### Changed

- `verify_numbers.py` of the skills no longer reads "holding it back from GO" as a claim that
  the verdict is GO.
- The summary of `coverage.holes` names the columns that were left out of the gap search, and
  why. No score changes.
- Proposals 0021 to 0026 are accepted and written into SPEC-03 1.1.0 and SPEC-02 2.2.0. The
  package already worked this way.

## [0.2.0] - 2026-12-23

Phase 3: coverage. Not published to PyPI yet.

### Added

- Seven coverage checks (SPEC-03). `coverage.holes` finds empty regions inside the area that the
  data spans. `coverage.pairwise` does the same for each pair of features. `coverage.density`
  finds crowded regions. `coverage.categorical` finds rare categories and missing combinations
  of two categories. `coverage.stratified` compares groups with the whole. `coverage.reference`
  compares with a sample of the data the model will meet. `coverage.discrepancy` measures how
  evenly the rows fill the range.
- `reference=` in `survey()` takes a file path or a Unity Catalog table as well as a DataFrame.
  `surveyor scan` has `--reference`.
- `[coverage]` settings. Six of them are not in SPEC-03 1.0.0: `counted_levels`,
  `max_missing_rate`, `max_mode_share`, `log_long_tails`, `grid_floor` and
  `count_unseen_levels`. The default of `envelope_quantile` is 0.05, not 0.01. Proposals 0021,
  0023 and 0024 give the reasons.
- `coverage.reference` also counts reference rows with a category that no training row has, and
  names the most common one.
- Generators `with_hole` and `with_cluster` in `surveyor.testing.synth`.
- Six concept pages, four investigation playbooks, and four skill-evaluation scenarios for
  coverage.
- The Databricks guide says how to survey a single file in a volume.

### Changed

- Rubric 1.1.0: `coverage.discrepancy` has weight 0. The report shows it and the score doesn't
  use it (proposal 0022).
- Scores change for every dataset, because the coverage category now has a score. Without a
  task it weighs 0.25 of the total, and with a classification or regression task 0.20.
- The calibration answer key reads the columns of quality checks only.

### Known limits

- With 7 or 8 combined dimensions, few test points fall inside the data. `coverage.holes` then
  reports confidence 0.5 and says so, and `coverage.density` is skipped below 20 cells.
- A hole in one pair of features among 10 or more is named in the summary of
  `coverage.pairwise` and does not lower its score, which comes from the 0.9 quantile of the
  pairs.
- Codes stored as numbers, such as postcodes, count as measurements and raise false alarms.
  Give them a type with `schema=`, for example `schema={"zip": "categorical"}`.

## [0.1.2] - 2026-12-18

Connector milestone C1. Not published to PyPI yet. Tested with stand-ins for Databricks and on a
local Spark session, not against a real workspace.

### Added

- The package now allows pandas from 1.5 and NumPy from 1.23, the versions of a Databricks runtime
  with Python 3.11, and CI tests on them (proposal 0020). Installing Surveyor in such a notebook
  no longer replaces pandas and NumPy.
- `check_env.py` names requirements that are missing or too old. `verify_numbers.py` reports a
  line that tells the reader to run a `surveyor` command where that command is not installed.
- `target.learning_curve` 2.1.0: on a sampled table where the check doesn't pass, the summary says
  that it was measured on the sample, and the first advice is to raise `connectors.max_load_rows`
  (proposal 0019). Scores are unchanged.
- `survey()`, `surveyor scan` and `surveyor profile` take a Unity Catalog table,
  `uc://catalog.schema.table`. In Python they also take a Spark DataFrame. The table is read as the
  person who runs it, with `SELECT`, `DESCRIBE` and `SHOW` statements only.
- Two ways to reach a table, chosen automatically: the Spark session of the notebook, or a SQL
  warehouse with the new `databricks` extra.
- A table with more than `connectors.max_load_rows` rows (1,000,000) is sampled by a hash of each
  row. The sample is the same every time, copies of a row stay together, and with `groups` whole
  groups are kept. A forecasting table is never sampled by rows.
- The report records where the data came from: `source_ref`, `table_version`, `total_rows`,
  `loaded_rows`, `sample_fraction` and `sampling_method`, and a `run_id`. Report schema 1.4.
- `--table-version` and `table_version=` read an older version of a Delta table.
- Report tables: `surveyor scan --write-to SINK` and `report.write_to(SINK)` append a run to the
  tables `surveyor_runs` and `surveyor_checks`, in a catalog schema or a local folder.
  `surveyor diff A B --from SINK` and `diff(a, b, sink=)` compare two stored runs.
- A report shows itself in a notebook. `to_json()` and `to_html()` without a path write to
  `./surveyor-work`, or to the folder in `SURVEYOR_WORK_DIR`.
- Other data sources can be added through the entry point group `surveyor.sources`.
- `surveyor.testing.fakes`: stand-ins for a SQL warehouse and a Spark session.
- Docs: `docs/databricks.md`, a checklist for each agent host in `docs/hosts/`, and the concept
  pages "Sampling large tables" and "Using Surveyor with an agent".

### Changed

- `quality.size`, `target.sample_sufficiency` and `target.balance` are at version 1.1.0. When the
  data is a sample they use the size of the whole table and mark scaled counts as estimates.
  Results for data that was not sampled are the same as before.
- The settings have a new `connectors` block, so the `config_digest` of a report differs from the
  one that 0.1.1 wrote for the same settings.
- `surveyor.io.LoadedData` is now the pair of frame and source information that `io.resolve()`
  returns. The result of the file reader is `io.FileData`.
- `surveyor-survey` passes a table as it is and says when it was sampled. `surveyor-interpret`
  calls scaled counts estimates.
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
