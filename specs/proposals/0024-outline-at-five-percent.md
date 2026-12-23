---
proposal: 0024
title: Draw the outline of the data at 5% and 95%
affects: [SPEC-03@1.0.0 (now 1.1.0), sections 4.3 and 5]
status: Accepted
date: 2026-12-23
---
## Problem

SPEC-03 4.3 draws the outline of the data (the envelope) at the 1% and 99% quantiles of each
direction. 4.2 sets the ruler `tau` from the 95th percentile of the distances between
neighbouring rows. So the outline reaches further out than the ruler was made for: between the
95% and the 99% line, rows are thinner than `tau` allows by definition, and that rim counts as a
hole.

For a Gaussian the rim is small. For real columns with heavier tails it is not.
`california_housing` (20,640 rows, no known gaps) gets `coverage.holes` 0.00 with 28% of the
area "empty", and `coverage.pairwise` 0.00.

## Proposed change (exact new text or formula)

SPEC-03 4.3 and 5: `coverage.envelope_quantile` has the default 0.05 in place of 0.01.

**What the code does now:** 0.05. Setting it to 0.01 gives SPEC-03 1.0.0 as written.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR, with proposals 0021 and 0023 (SPEC-03 1.1.0). A default changes before any coverage score
was published.

## Evidence (test output, calibration numbers, references)

Coverage category score with proposals 0021 to 0023 applied. Overall score and verdict in
brackets.

| Data | Outline at 1% | At 5% | At 10% |
|---|---|---|---|
| `california_housing` | 0.26 (0.804 CAUTION) | 0.91 (0.965 GO) | 0.96 (0.978 GO) |
| `adult` | 0.79 (0.939 GO) | 0.87 (0.959 GO) | 0.87 (0.958 GO) |
| `titanic` | 0.94 | 0.92 | 0.86 |
| `iris` | 0.55 | 0.58 | 0.54 |
| Gaussian, 3,000 rows, clean: holes / density | 1.00 / 1.00 | 1.00 / 0.93 | 1.00 / 0.55 |
| The same with a planted hole of radius 1: holes | 0.59 | 0.26 | 0.00 |

These were measured before two later changes that are in ADR-0020: `coverage.density` is
skipped below 20 cells, and `coverage.categorical` also runs when the classes are the only
category column. With them and the outline at 5%, the calibration run gives `california_housing`
0.86 (0.953 GO) and `iris` 0.69.

At 5% the planted hole is found more clearly, because it fills a larger share of a smaller
outline, and clean data still passes. At 10% `coverage.density` starts to raise a false alarm on a
clean Gaussian, so 5% is the widest setting that works on all of these.

Before Phase 3 `adult` scored 0.987 and GO. With all the proposals it scores 0.959 and GO.

**What it costs.** A tighter outline holds fewer test points when there are many dimensions,
because 256 directions each cut off 10% of the rows. Test points inside the outline, for
`coverage.holes`:

| Data | Dimensions | At 1% | At 5% |
|---|---|---|---|
| `titanic` | 2 | 5,283 | 2,887 |
| `adult` | 3 | 11,432 | 3,740 |
| Gaussian, 20,000 rows | 4 | 6,808 | 1,798 |
| Gaussian, 20,000 rows | 6 | 2,191 | 274 |
| `diabetes` | 6 | 318 | 48 |
| `breast_cancer` | 7 | 219 | 8 |
| `california_housing` | 8 | 210 | 10 |
| `wine` | 8 | 32 | 3 |

Up to about 5 dimensions both settings have enough points. With 7 or 8, `coverage.holes` has too
few at either setting: it reports confidence 0.5 and "Few test points fell inside the data". At 1%
it then scores `california_housing` 0.00 from 210 points. At 5% it scores 1.00 from 10 points and
leaves the judgement to `coverage.pairwise`, which always works in 2 dimensions with enough
points. Neither is a measurement. The honest fix is a way to place probes inside the outline
directly, which is a larger change than this proposal.

