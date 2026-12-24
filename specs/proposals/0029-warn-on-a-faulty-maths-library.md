---
proposal: 0029
title: A survey warns when the machine multiplies matrices wrongly
affects: [SPEC-00@3.1.0 (now 3.2.0), section on dataset warnings, R-00.4]
status: Accepted
date: 2026-12-23
---
## Problem

Surveyor allows NumPy 1.23.5 (proposal 0020, the version of a Databricks runtime). The OpenBLAS
library inside that NumPy wheel returns wrong matrix products on processors that it takes for
Cooper Lake. Measured on 2026-12-23 on GitHub's machines: on an Intel Xeon 6973P, a 3000 by 5
matrix times a 5 by 256 matrix of numbers between -1 and 1 differed from the true product by up
to 1.7, and differently on each run. ADR-0021 has the table.

Surveyor's own products no longer use that library (ADR-0021), and with that the whole test
suite passes on the faulty code path (770 tests, five jobs). But scikit-learn and SciPy call
the library themselves, for a user's own work too. A user on such a machine has a problem that
is larger than Surveyor, and nothing tells them.

## Proposed change (exact new text or formula)

SPEC-00, dataset warnings:

> At the start of a survey, Surveyor multiplies one fixed 3000 by 5 matrix with one fixed 5 by
> 256 matrix twice: with `a @ b` and with a plain sum. If the largest difference is above 1e-9,
> `report.dataset.warnings` gets: "This machine multiplies matrices wrongly (NumPy X with
> OpenBLAS on this processor). Surveyor's own numbers avoid the fault, but checks that fit
> models may be affected, and so may your own work. Use NumPy 1.26 or later, or set
> OPENBLAS_CORETYPE=SKYLAKEX before Python starts." Confidence of the checks that fit models
> (`target.signal`, `target.leakage`, `target.learning_curve`, `coverage.reference`) is capped at
> 0.5 in that survey.

The test costs under a millisecond.

Not proposed: refusing to run, or raising the lowest allowed NumPy. The owner's Databricks
runtime has 1.23.5.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-00 MINOR: a new warning, and a confidence cap only on machines with the fault. Package
PATCH.

## Evidence (test output, calibration numbers, references)

- CI run of pull request 9, job `oldest`: 8 tests failed, iris came out GO where it is CAUTION.
  The same job passed on pull request 8, on `main` and on pull request 10 with the same code.
- 22 diagnostic jobs: the fault appears exactly when OpenBLAS uses its Cooperlake code path,
  by its own choice on the Xeon 6973P or forced on AMD machines with AVX-512. Six other code
  paths agree with the plain sum to 7e-16.
- With ADR-0021: 770 tests pass on the Cooperlake path in five jobs. So the models of
  scikit-learn gave the expected results there in these tests. That is no proof for other
  shapes of data, which is why the warning stays useful.
- Not known: whether a Databricks cluster can land on such a processor. One cell answers it:
  `import numpy as np; from surveyor.core.linalg import blas_is_sound; print(np.__version__, blas_is_sound())`.
- Measured after acceptance: NumPy 1.24.4, 1.25.2, 1.26.4 and 2.1.3 are right on the Cooperlake
  path, and 1.26.4 also on the Xeon 6973P itself. The warning names 1.26, the version with a
  measurement on that processor. ADR-0021 has the table.
- The owner's Databricks environment on 2026-12-23: NumPy 2.1.3, sound.

**What the code does now:** `surveyor.api` runs `blas_is_sound()` in each survey. On a faulty
machine the warning is in `report.dataset.warnings`, the digest shows it under "Notes on the
data", and the four model checks have a confidence of at most 0.5. A test forces the fault.
