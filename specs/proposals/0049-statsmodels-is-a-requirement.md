---
proposal: 0049
title: statsmodels is a requirement, not an extra
affects: [SPEC-00@3.3.0, sections 2 (dependencies) and 5.3; SPEC-05@1.1.0, R-05.13 and section 4.3]
status: Accepted
date: 2026-12-26
---
## Problem

SPEC-00 5.3 makes statsmodels the optional extra `ts`. Every time series check therefore has
two ways to work, one with it and one without, and the second is the weaker: no STL, no ADF
and KPSS tests, and `ts.seasonality_trend` is skipped. Proposal 0040 exists only because the
fallback of the spec for `ts.structural_breaks` could not find a break.

The owner said on 2026-12-26, while reviewing proposal 0040: "I don't have any problem
including the stats package in the repo requirements."

## Proposed change (exact new text or formula)

> **SPEC-00 section 2.** Core dependencies add `statsmodels>=0.14`.
>
> **SPEC-00 5.3.** The extra `ts` stays as a name and is empty, so that
> `pip install "data-surveyor[ts]"` in an existing command or notebook still works.
>
> **SPEC-05 R-05.13.** The checks of 4.3 use statsmodels. The fallbacks stay in the code as a
> safety net for an installation where the import fails, and are not a supported way to run.

`import surveyor` still does not import statsmodels: it is loaded when a time series check
runs (R-00.4 holds as before).

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-00 MINOR: one more core dependency. No result changes for anybody who installed the extra.
Somebody who ran forecasting checks without it now gets the STL results.

## Evidence (test output, calibration numbers, references)

- The CI job `oldest` already installs statsmodels with pandas 1.5.3, NumPy 1.23.5 and SciPy
  1.11.1, and passes.
- Databricks Runtime lists statsmodels among its installed libraries, as far as I know. To
  be confirmed on the owner's cluster with `import statsmodels`.
- The package is about 10 MB, with one small dependency of its own (patsy).

## Alternatives considered

- **Keep it optional.** Two code paths to test and explain for every series check, for a saving
  of 10 MB.
- **Remove the fallbacks now.** Cleaner, and it would make a broken statsmodels install fail
  hard in the middle of a survey. They stay until a later clean-up.
