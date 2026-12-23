---
proposal: 0025
title: Hole tests and calibration variants that the method can meet
affects: [SPEC-03@1.0.0 (now 1.1.0), sections 7 and 8, SPEC-CAL manifest]
status: Accepted
date: 2026-12-23
---
## Problem

Three expectations in SPEC-03 can't be met by the method that the same spec defines.

1. **Section 7, "Planted hole ... in 2D and 5D".** `with_hole` removes a ball in two columns. In
   5D that is a tube through the other three columns, 1 standard deviation wide. With five columns
   the usual distance between neighbouring rows is about as large (`tau` near 0.2 of the scaled
   range with 5,000 rows), so `coverage.holes` sees a hole fraction of 0.000 to 0.003, against
   0.000 to 0.013 on clean data. `coverage.pairwise` finds it: the pair is listed first with a
   hole fraction of 0.13. The spec gives `coverage.pairwise` exactly this purpose in 4.4.3.
2. **Section 8, `wine+hole` with a coverage drop of 0.15 or more.** `wine` has 178 rows and 13
   columns. Removing a band of 150 around the median of `proline`, the column with the most
   variance, leaves 118 rows. Coverage goes from 0.88 to 0.83 as specified, and from 1.00 to 0.86
   with proposals 0021 to 0024. The variant scores lower, as SPEC-CAL asks. A drop of 0.15 is
   out of reach: `coverage.holes` works in 8 combined dimensions and sees nothing, so only
   `coverage.pairwise` reacts, and the category is a mean of several checks.
3. **Section 8, `california+region_drop` with a drop of 0.15 or more.** As specified,
   `coverage.holes` and `coverage.pairwise` already score 0.00 on the clean data (proposals 0023
   and 0024), so nothing can drop: coverage is 0.18 with and without the region. With proposals
   0021 to 0024, removing the Central Valley around Fresno (1.2 degrees around 36.7 N, 119.8 W,
   1,099 rows) raises the empty share of latitude with longitude from 0.25 to 0.46 and lowers
   `coverage.pairwise` from 0.72 to 0.50. The coverage category goes from 0.86 to 0.75, a drop of
   0.11, because the category is a mean of several checks. A region at the edge of the data, such
   as Los Angeles, moves the outline and opens no hole: it is not found either way.

## Proposed change (exact new text or formula)

SPEC-03 section 7, replace the planted-hole line with:

> Planted hole (`with_hole` radius 1.0 at the centre of a 2D Gaussian): `coverage.holes` reports a
> `hole_fraction` at least 0.05 above the clean value, and a region within 0.5 standard deviations
> of the planted centre. The same hole in two of five columns: `coverage.pairwise` lists that
> pair first, with a hole fraction above 0.10.

SPEC-03 section 8, replace the expectation for the variants with:

> `wine+hole` removes a band in the middle of the column with the most variance and scores below
> `wine` on coverage. `california+region_drop` removes a box in the middle of the state and scores
> below `california_housing` on `coverage.pairwise`, by 0.15 or more.

A question for the spec author that this proposal doesn't answer: should one very empty pair
lower the score of `coverage.pairwise`? Today a dataset with one missing region scores like one
without. A blend of the 0.9 quantile and the worst pair would react. I have not tested it enough
to propose numbers.

**What the code does now:** the tests check what the first replacement says, and a test records
that `coverage.holes` doesn't see the 5D tube. The calibration manifest holds both variants with these two orderings. Both
pass with proposals 0021 to 0024. As specified, the one for California fails at 0.000 against
0.000.

## Version impact (MAJOR / MINOR / PATCH and why)

PATCH for the tests. MINOR for the calibration manifest (a new variant name).

## Evidence (test output, calibration numbers, references)

The numbers above. `tests/unit/test_coverage.py::test_a_tube_through_five_dimensions_is_seen_by_pairwise_not_by_holes`
holds the 5D case.
