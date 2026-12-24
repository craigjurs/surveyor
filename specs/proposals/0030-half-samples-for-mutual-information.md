---
proposal: 0030
title: The interval of mutual information comes from half samples, not from a bootstrap
affects: [SPEC-04@1.0.0 (now 1.1.0), R-04.3, section 4.3 info.relevance step 5, section 5]
status: Accepted
date: 2026-12-23
---
## Problem

SPEC-04 asks for "20 bootstrap resamples (of the 10,000 rows)" to get a 90% interval for each
feature's mutual information. A bootstrap draws rows with replacement, so about a third of the
rows appear more than once. The estimator works with distances to the nearest neighbours. A
repeated row has a neighbour at distance 0, and the estimator reads that as a perfect relation.

Measured: two independent columns (true mutual information 0) come out at about 1.0 nat in
every bootstrap sample. For two columns with a true value of 0.223 nats the bootstrap samples
give 1.16. The interval would lie far above the estimate that it belongs to.

## Proposed change (exact new text or formula)

SPEC-04, `info.relevance`, step 5:

> Uncertainty: 20 random halves of the rows, drawn without replacement. The estimate is computed
> on each half. Half the range from the 5th to the 95th percentile of those 20 values, divided
> by sqrt(2), is put on either side of the full-sample estimate and cut at 0. That is the 90%
> interval `mi_interval_90`.

The division by sqrt(2) is there because a half sample scatters sqrt(2) times as much as the
full one. The interval is centred on the full-sample estimate because the estimator has a small
bias that depends on the number of rows.

R-04.3: "(bootstrap interval or permutation threshold)" becomes "(resampling interval or
permutation threshold)".

Section 5 gets `resample = "half"` (other value: `"bootstrap"`, the text of 1.0.0).
`mi_bootstrap = 20` keeps its name and is the number of halves.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-04 MINOR: one setting more, and another default for a number that no release has shown
yet.

## Evidence (test output, calibration numbers, references)

- Spread of the half-sample values, divided by sqrt(2), against the true spread of the estimate
  over fresh samples, for correlations 0, 0.3, 0.6 and 0.9: ratio 1.05 to 1.27. So the interval
  is honest and a little wide.
- `tests/unit/test_information.py::test_a_bootstrap_reads_information_into_noise`: three noise
  columns against a noise target, 2,000 rows. Half samples: every upper end below 0.05 nats.
  Bootstrap: every lower end above 0.5 nats.
- Politis, Romano and Wolf (1999), *Subsampling*, on resampling without replacement.
