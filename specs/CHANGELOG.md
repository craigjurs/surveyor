# Spec changelog

All changes to the Surveyor specifications. Versions follow the rules in `specs/README.md`.

## Unreleased

Proposal 0055 accepted (2026-12-30).

- SPEC-01 5.0.0: `quality.duplicates` 2.0.0 counts only rows that equal an earlier row in every
  column. `hidden_rate` and `n_hidden` are gone (0055).
- SPEC-05 1.2.1: the sentence on `quality.duplicates` for a forecasting task follows (0055).

Proposal 0054 accepted (2026-12-28).

- SPEC-01 4.3.0: a whole-number column whose name marks it as a key is an `identifier`, with
  no test of uniqueness or row order; a repeating key carries a note (0054).

Proposal 0053 accepted (2026-12-28).

- SPEC-07 2.3.0: the suite has three skills; `surveyor-check-author` is not built (0053).

Proposals 0036 to 0045 and 0047 to 0049 accepted (2026-12-26). Proposal 0046 was withdrawn
by the owner before it was built.

- SPEC-05 1.2.0: version steps of the checks that learn time order, and report schema 1.5
  (0036); the flags of `ts.exogenous_leakage` (0037); `coverage.holes`, `coverage.density` and
  `coverage.pairwise` inform and don't count for clustering (0038); `ts.structural_breaks`
  measures noise one season apart, removes a steady slope, and has a classical season removal
  (0039, 0040); season lengths for multiples of a unit, and a stricter test for a detected
  season (0041); where the clustering checks draw their rows, and a cap on stability (0043);
  `ts.history` is at most 0.20 when no test forecast fits (0044); `ts.forecastability` tests
  for a random walk (0045); a tenth check `ts.outliers`, and figures of the groups and of a
  series (0047); `mixed_distance` for tables with categories (0048); R-05.13 without the extra
  (0049).
- SPEC-00 3.4.0: optional keys of a figure, `privacy.show_series_values`, and one exception to
  R-00.23 for the figures of a single series (0047); `statsmodels>=0.14` is a core dependency
  and the extra `ts` an empty name (0049).
- SPEC-01 4.2.0: `quality.duplicates` and `quality.size` for a forecasting task (0042).
- SPEC-02 2.4.0: the rubric printed in 4.3 is the built one, version 1.4.0 (0032, 0038).

Proposals 0030 to 0035 accepted (2026-12-24).

- SPEC-04 1.1.0: intervals of mutual information from half samples (0030); the strength of a
  pair with a category is a share of entropy (0031); the 95th percentile of 20 shuffles is the
  largest of them, the weights and rubric 1.3.0, the features of the matrix, and `digits` moves
  to SPEC-05 (0032); the effective rank comes from the shares of variance (0033);
  `info.target_information` calibrates the predictions first (0034); `info.conditioning` is
  capped at WARN (0035).
- SPEC-00 3.3.0: a check that its spec caps at WARN does not keep a verdict from GO (0035).

Proposals 0028 and 0029 accepted.

- SPEC-00 3.2.0: a survey warns on a machine that multiplies matrices wrongly, and is less
  sure of the checks that fit models there (proposal 0029).
- SPEC-01 4.1.0: `quality.balance` lists the share of every value of each column with few
  values, and never judges (proposal 0028).
- SPEC-02 2.3.0: `quality.balance` has weight 0 in the built-in rubric, which is version 1.2.0.
- SPEC-07 2.2.0: the digest and the answer of the skills name the most lopsided columns.

Proposals 0021 to 0026 accepted.

- SPEC-03 1.1.0: numeric columns with few values, mostly missing or filled by one value stay out
  of the coverage space, and `coverage.reference` counts categories that training lacks
  (proposal 0021). Long-tailed columns go on a log scale, and the ruler is no shorter than a
  whole-number step (0023). The outline is at 5% and 95% (0024). The 5D hole test and the
  expectations for the degraded variants are replaced (0025). The holes figure shows filled
  cells, not rows (0026).
- SPEC-02 2.2.0: `coverage.discrepancy` has weight 0 in the built-in rubric, which is version
  1.1.0 (proposal 0022).

Proposal 0020 accepted.

- SPEC-00 3.1.0: the package allows `numpy>=1.23` and `pandas>=1.5`, and CI tests on those
  versions (proposal 0020).

Proposal 0019 accepted.

- SPEC-09 3.2.0: the learning curve of a sampled table says that it is of the sample, and advises
  a higher row limit before more data (proposal 0019).

Proposals 0016 and 0017 accepted.

- SPEC-01 4.0.0: `quality.outliers` decides on the log scale by the tails of a column (proposal
  0016). Specs that depend on it now say `^4`.
- SPEC-02 2.1.0: `target.checked_columns` (proposal 0017).

Proposals 0011, 0013, 0014 and 0015 accepted.

- SPEC-01 3.0.0: `quality.outliers` judges columns with a long tail on their logarithms (proposal
  0013). Specs that depend on it now say `^3`.
- SPEC-02 2.0.0: `target.leakage` also compares ranks (proposal 0014); fewer trees with many
  classes (proposal 0015). Specs that depend on it now say `^2`.
- SPEC-CAL 1.1.0: reference datasets with known errors (proposal 0011).
- Build instructions: the reference datasets are an exception to rule 10 (proposal 0011).

Proposals 0007, 0008 (part A), 0010 and 0012 accepted.

- SPEC-00 3.0.0: one check below 0.30 keeps the verdict from being GO (proposal 0012). Specs that
  depend on it now say `^3`.
- SPEC-01 2.0.0: more missing-value markers (proposal 0007); exported row numbers are identifiers
  (proposal 0010). Specs that depend on it now say `^2`.
- SPEC-09 3.1.0: install the skills into Databricks from a laptop (proposal 0008, part A).
- SPEC-09 3.1.1: Codex reads skills from `~/.agents/skills` and `.agents/skills` (proposal 0018).

Proposals 0004, 0005 and 0006 accepted.

- SPEC-00 2.0.0: redacted error messages and per-check settings (proposal 0004); scoring edge
  cases (proposal 0005); `typer>=0.20` (proposal 0006). Specs that depend on it now say `^2`.
- SPEC-09 3.0.0: `surveyor.profile_data()` and `surveyor.list_checks()` (proposal 0006).
- SPEC-02, SPEC-05 and SPEC-06 1.1.0: report schema numbers 1.2, 1.3 and 1.4 (proposal 0006).
- SPEC-INDEX 1.3.1: version table and accepted proposals.

## specs-v1.3.0 (2026-12-17)

Proposal 0003 accepted: host-neutral agent architecture. Proposal 0002 superseded.

- SPEC-09 2.0.0: rewritten. The package (CLI and equal Python API) is the only tool surface;
  skills are host-neutral and installed with `surveyor skills install --host ...`; notebook use
  with Genie Code; Unity Catalog loader kept; report tables added (`--write-to`). Databricks App,
  HTTP MCP server and background jobs removed. MCP is an optional stdio adapter (C2).
- SPEC-07 2.1.0: skills follow the portability rules; S1 also delivers Python API parity, the
  installer and the host registry.
- SPEC-00 1.2.1: `mcp` extra moved to C2.
- SPEC-INDEX 1.3.0.

## specs-v1.2.0 (2026-12-17)

Proposal 0002 accepted: MCP server and Unity Catalog data access.

- SPEC-09 1.0.0 (new): data references (`uc://catalog.schema.table`, Spark DataFrames), Unity
  Catalog loader with deterministic hash sampling, MCP server (`surveyor mcp serve`, 12 tools,
  background scans), Databricks Apps deployment kit, generated agent instructions. Built as
  milestone C1 after S1.
- SPEC-00 1.2.0: extras `databricks` and `mcp`; `SurveyContext.total_rows` and
  `sample_fraction`; new error codes.
- SPEC-INDEX 1.2.0: three front doors; SPEC-09 and milestone C1 added.
- Build agent prompt: milestone C1 added.

Nothing in Phase 0 or 1 changes.

## specs-v1.1.0 (2026-12-13)

Proposal 0001 accepted: hybrid architecture (measurement package plus agent skill suite).

- SPEC-INDEX 1.1.0: two layers and the number rule; spec list and build order updated.
- SPEC-00 1.1.0: agent interface (R-00.32 to R-00.38): `--json` on every command, error JSON,
  `tasks`, `schema` and `version` commands, `investigate` attribute on checks. `chat` extra
  removed.
- SPEC-01 1.1.0: `surveyor profile` command with target, time, group and text candidates
  (R-01.11, R-01.12).
- SPEC-07 2.0.0: chat tutor replaced by the agent skill suite (`surveyor-survey`,
  `surveyor-interpret`, `surveyor-investigate`, `surveyor-check-author`), plus `surveyor diff`,
  `surveyor digest` and the report `rubric` field. File renamed `07-tutor.md` → `07-skills.md`.
- SPEC-08 1.1.0: phase optional; tutor panel replaced by a digest panel.
- Build agent prompt: skill milestone S1 after Phase 2; skill content added in Phases 3–6.

If Phase 0 or 1 is already in progress when this lands, the agent adds the new SPEC-00 and
SPEC-01 requirements in the current phase branch (they are additive).

## specs-v1.0.0 (2026-12-12)

Initial seed specifications:

- SPEC-INDEX 1.0.0: index, format, versioning and amendment process
- SPEC-00 1.0.0: foundation
- SPEC-01 1.0.0: profile and basic quality
- SPEC-02 1.0.0: tasks, scoring rubric, supervised checks
- SPEC-03 1.0.0: coverage
- SPEC-04 1.0.0: information
- SPEC-05 1.0.0: unsupervised and time series
- SPEC-06 1.0.0: GenAI datasets
- SPEC-07 1.0.0: tutor
- SPEC-08 1.0.0: app
- SPEC-CAL 1.0.0: calibration

Known planned in-spec evolutions (already described in the specs, not amendments):

- Report schema 1.0 → 1.1 (SPEC-01), 1.2 (SPEC-05), 1.3 (SPEC-06): additive fields.
- Rubric 1.0.0 → 1.1.0 (SPEC-04 conditioning weights).
- `target.leakage`, `target.signal`, `target.learning_curve` 1.0.0 → 1.1.0 (SPEC-05 R-05.20).
- `SurveyContext` gains `ctx.sample(..., stratify=)` (SPEC-02), `text_corpus` (SPEC-06);
  `Check` gains optional `sensitive_evidence_keys` (SPEC-07).
