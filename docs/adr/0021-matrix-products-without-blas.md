# ADR-0021: Surveyor's own matrix products do not go through BLAS

Date: 2026-12-23. Status: accepted.

## Context

On 2026-12-23 the CI job with the oldest allowed versions (pandas 1.5.3, NumPy 1.23.5, the
versions of a Databricks runtime) failed eight coverage tests once and passed three other times
on the same code and the same packages. The cause is the machine. GitHub gave that run a
processor that the OpenBLAS inside the NumPy 1.23.5 wheel takes for Cooper Lake, and on that
code path `a @ b` returns wrong numbers.

Measured on a throwaway branch, 22 jobs:

| OpenBLAS code path | Machines | `a @ b` against the plain sum, largest difference | Tests |
|---|---|---|---|
| Zen, Haswell, SkylakeX, Sandybridge, Barcelona, Prescott | AMD EPYC 7763, 9V45, 9V74; Intel Xeon 8573C | 7e-16 | pass |
| Cooperlake, chosen by OpenBLAS itself | Intel Xeon 6973P | 1.7 | 6 fail |
| Cooperlake, forced with `OPENBLAS_CORETYPE` | AMD EPYC 9V45 | 1.7 | 6 fail |

The product was a 3000 by 5 matrix times a 5 by 256 matrix of numbers between -1 and 1, so a
difference of 1.7 is garbage, and it changed from run to run. One thread or many made no
difference. With such products the outline of the data is wrong, few probes fall inside it, and
the coverage checks skip or report other numbers: iris came out GO where it is CAUTION.

This is a fault of a library, on machines a user can have. Surveyor allows that NumPy
(proposal 0020).

## Decision

`surveyor.core.linalg.product(a, b)` multiplies two matrices with `np.einsum(..., optimize=False)`,
which uses NumPy's own loops and no BLAS. The coverage space, the outline and
`quality.missing` use it. On a sound machine the numbers agree with `a @ b` to the last digits:
the committed calibration summary still matches.

Cost: 0.04 s for the largest product of a survey (32,768 probes, 8 dimensions, 256 directions),
against 0.01 s with BLAS.

`surveyor.core.linalg.blas_is_sound()` compares the two on a small example. Nothing calls it
yet. Whether a survey should run it and warn is a change of behaviour, so that is proposal 0029.

Proof: with this change the whole fast test suite passes on the Cooperlake code path, 770 tests
in each of five jobs (Intel Xeon 6973P, and AMD EPYC 9V45 and 9V74 with the path forced), where
`blas_is_sound()` is False.

## What this does not cover

The models of scikit-learn, its PCA, and `np.linalg.svd` in the coverage space call BLAS and
LAPACK themselves. On a machine with the fault their results can be wrong too, and Surveyor
can't replace them. A survey warns on such a machine (proposal 0029, SPEC-00 R-00.39).

Which NumPy has the fault, measured in a second run with the Cooperlake path forced or chosen:

| NumPy | OpenBLAS inside | `a @ b` on the Cooperlake path |
|---|---|---|
| 1.23.5 | 0.3.20 | wrong (difference up to 27.8 over four shapes) |
| 1.24.4 | 0.3.21 | right (one job, path forced on an AMD EPYC 9V74) |
| 1.25.2 | 0.3.23 | right (two jobs, one on an Intel Xeon 8370C) |
| 1.26.4 | 0.3.23 | right (two jobs, one on the Intel Xeon 6973P where 1.23.5 fails) |
| 2.1.3 | 0.3.27 | right (it has no such path and uses SkylakeX) |

So the ways out for a user are NumPy 1.26 or later, or the environment variable
`OPENBLAS_CORETYPE=SKYLAKEX` set before Python starts, which was right with 1.23.5 on every
machine tried.
