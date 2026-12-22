---
proposal: 0020
title: Allow the pandas and NumPy of a Databricks runtime
affects: [SPEC-00@3.0.0 (now 3.1.0), R-00.4]
status: Accepted
date: 2026-12-22
---
## Problem

R-00.4 asks for `numpy>=1.24` and `pandas>=2.0`. The owner's Databricks runtime (Python 3.11)
ships pandas 1.5.3 and NumPy 1.23.5, and Genie Code in such a notebook is the main place where
Surveyor will be used.

In the first run in a real workspace, on 2026-12-18, `%pip install` therefore replaced pandas,
and the newest pandas brought NumPy 2. The runtime's own PyArrow is built for NumPy 1 and could
not load. The notebook's Python stopped starting. A second install, made without requirements,
imported fine and surveyed on pandas 1.5.3 without a word.

## Proposed change (exact new text or formula)

R-00.4: replace `numpy>=1.24`, `pandas>=2.0` with `numpy>=1.23`, `pandas>=1.5`.

SPEC-00 4.12, add: CI has a job on Python 3.11 with `pandas==1.5.3`, `numpy==1.23.5`,
`scipy==1.11.1`, `scikit-learn==1.3.0` and `pyarrow==14.0.1`, which runs the tests that are
neither slow nor need the network.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-00: more versions are allowed, and nothing that worked stops working.

## Evidence (test output, calibration numbers, references)

- On those versions 689 of 699 fast tests passed before any change. The real failures were six
  tests about date columns: `pd.to_datetime(..., format="mixed")` exists from pandas 2.0 on.
  pandas 1.5 reads mixed formats without the option. One helper now picks the right call.
- After the fix, the offline calibration run passes on those versions (46 tests, the datasets that
  need the network skipped). Of 15 datasets, 13 have the same overall score as on the newest
  versions to six decimals. Diabetes differs by 0.0010 and Titanic by 0.0008. Every verdict is the
  same.
- In the workspace, the survey of `samples.nyctaxi.trips` gave the same verdict, grade and scores
  on pandas 1.5.3 (2026-12-22) as on pandas 2.2.3 (2026-12-18).
- The owner approved the change in the project thread on 2026-12-22.
