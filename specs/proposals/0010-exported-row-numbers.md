---
proposal: 0010
title: A row-number column from a pandas export hides every duplicate
affects: [SPEC-01@1.1.0, R-01.4]
status: Proposed
date: 2026-12-17
---
## Problem

`df.to_csv("data.csv")` writes the row numbers as a first column with an empty name, unless the
author adds `index=False`. pandas reads it back as `Unnamed: 0`. It is one of the most common
leftovers in shared CSV files.

Rule 5 of SPEC-01 4.2 calls a running number an `identifier` only if its name matches
`(?i)(^id$|_id$|^id_|uuid|key$|index)`. `Unnamed: 0` doesn't match, so it becomes a
`numeric_continuous` feature. Every row is then different, and `quality.duplicates` finds nothing.

## Proposed change (exact new text or formula)

Add `^unnamed: \d+$` to the name pattern in rule 5:
`(?i)(^id$|_id$|^id_|uuid|key$|index|^unnamed: \d+$)`. The other conditions stay: whole numbers,
nearly all distinct, in order.

**What Phase 1 does now:** the pattern as written. `--schema-override "Unnamed: 0=identifier"`
gives the right result.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR by the rules in `specs/README.md`: the type and scores change for such files.

## Evidence (test output, calibration numbers, references)

`with_duplicates(make_tabular(seed=0), 0.25)`, saved both ways:

| File | `quality.duplicates` | Overall |
|---|---|---|
| without the row numbers | 0.00 | 0.86 |
| with the row numbers | 1.00 | 1.00 |
