---
proposal: 0026
title: The holes figure shows filled areas, not single rows
affects: [SPEC-03@1.0.0 (now 1.1.0), section 4.4.1]
status: Accepted
date: 2026-12-23
---
## Problem

SPEC-03 4.4.1 asks for a figure: "scatter of the first two dimensions with data (subsample
2,000) and hole probes". A scatter of 2,000 rows writes 2,000 pairs of real values into the
report. R-00.23 allows aggregates only, and a pair of exact values (an age and an income) can
identify a person.

## Proposed change (exact new text or formula)

SPEC-03 4.4.1, replace the figure sentence with:

> plus a figure spec: the first two dimensions divided into a 40 by 40 grid. One series holds the
> centres of the cells that contain at least `privacy.min_label_count` rows, and one holds up to
> 400 hole probes. No row of the data is in the figure.

**What the code does now:** this. I did not build the scatter of rows, because it would break
R-00.23, which SPEC-00 puts above a single check.

## Version impact (MAJOR / MINOR / PATCH and why)

PATCH: the figure shows the same thing with less detail.

## Evidence (test output, calibration numbers, references)

`tests/unit/test_coverage.py::test_the_figure_shows_areas_and_no_single_row` checks that no point
of the figure equals a row of the data.
