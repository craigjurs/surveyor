---
proposal: 0007
title: The missing-value list leaves out markers that pandas reads as missing
affects: [SPEC-01@1.1.0, R-01.1]
status: Accepted
date: 2026-12-17
---
## Problem

SPEC-01 4.1 describes `io.na_values` as "pandas defaults plus `"-"`" and then lists nine strings.
The pandas defaults have more: `#N/A`, `#N/A N/A`, `#NA`, `<NA>`, `n/a`, `-nan`, `-NaN`,
`-1.#IND`, `-1.#QNAN`, `1.#IND` and `1.#QNAN`. The two halves of the sentence disagree.

It matters for spreadsheets. Excel writes `#N/A` for a failed lookup. With the nine strings, a
numeric column with a few `#N/A` cells loads as text, and `quality.missing` doesn't count them.

## Proposed change (exact new text or formula)

Section 4.1 and the `[io]` example in section 5: "`io.na_values` defaults to every string that
pandas 2.0 reads as missing, plus `"-"`", followed by the full list of 20.

**What Phase 1 does now:** the nine strings, as listed. Users can set `io.na_values`.

**Addition from the reference datasets:** also add `?`, and ignore spaces around a marker. pandas does
neither. `?` is how the UCI repository writes missing values, so it is in many teaching and benchmark
datasets. The published `adult.data` has ` ?`, with a space, in 4,262 cells.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR by the rules in `specs/README.md`, because it changes the result for files that contain these
strings. No release has used the current list.

## Evidence (test output, calibration numbers, references)

`pandas._libs.parsers.STR_NA_VALUES` in pandas 3.1.2 holds 19 strings. Eight of the spec's nine are
among them; `-` is the addition.

`data/reference/adult/adult.csv`, 32,561 rows as published by UCI:

| Markers | Missing values found |
|---|---|
| the nine strings, or the pandas list | none. The report says "No values are missing." |
| with `?` and spaces ignored | 0.9% of cells, in `workclass`, `occupation` and `native-country` |

The score is 1.00 either way, since 0.9% is below the 2% where points are lost. The wrong sentence is
the problem.
