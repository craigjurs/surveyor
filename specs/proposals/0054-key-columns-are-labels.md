---
proposal: 0054
title: Key columns are labels, not measurements
affects: [SPEC-01@4.2.0, section 4.1 type inference, rule 5]
status: Proposed
date: 2026-12-28
---
## Problem

A key is a whole number that names something: an order, a user, a supplier. Its size means
nothing. Rule 5 of the type inference calls a whole-number column an `identifier` only when
three things hold together: nearly every value is different, the name looks like a key, and the
values rise or fall steadily in row order. Two common kinds of key fail this.

1. **A unique key whose rows are not in key order.** A table read from a warehouse, or a hash
   sample of one, has no such order. The column becomes `numeric_continuous`.
2. **A key that repeats** (a foreign key, such as `user_key` in a table of orders). It is never
   unique, so no rule catches it. With more than `max(20, 5% of rows)` values it becomes
   `numeric_continuous`, with fewer it becomes `numeric_discrete`.

Both are then treated as measurements. The coverage checks look for empty space between key
values, and `quality.outliers` looks for extreme ones. The findings mean nothing, and they cost
the table part of its grade.

## Proposed change (exact new text or formula)

Rule 5 of SPEC-01 section 4.1 becomes:

> 5. Numeric dtype (int or float, excluding bool):
>    - integer-valued, `n_unique > 20`, and the column name matches the **key pattern**
>      `(?i)(^id$|_id$|^id_|uuid|^key$|_key$)` → `identifier`. If `unique_ratio < 0.99`, add
>      the note `"key column: values repeat"`.
>    - integer-valued and `n_unique <= max(20, 0.05 × len(v))` → `numeric_discrete`, with the
>      note `"low-cardinality integer: may be categorical"` if `n_unique <= 20`.
>    - integer-valued, `unique_ratio >= 0.99`, monotonic increasing or decreasing in row order,
>      and the column name matches `(?i)(index|^unnamed: \d+$)` → `identifier`.
>    - otherwise → `numeric_continuous`.

What changes:

- The first line is new and comes first. A name that ends in `_id` or `_key` now decides, with
  no demand on row order or on uniqueness.
- The key pattern is narrower than the old one. `index` and `key$` are left out of it, so that
  `price_index` and `turkey` are not taken for keys. `index` keeps the old, strict test.
- A key with 20 values or fewer stays `numeric_discrete`, as now.
- An `identifier` is left out of the checks that need numbers, as now. The report lists it with
  its count of different values, and it can still be found as a group column.

The user can still say otherwise with a schema override, in both directions.

## Evidence (test output, calibration numbers, references)

A purchase order table of 591,420 rows and 21 columns, surveyed by the owner in a Databricks
workspace on 2026-12-28 with version 0.5.0 and no task. Surveyor loaded a hash sample of 99,818
rows.

- Six key columns were typed `numeric_continuous`: two unique keys (99,818 values in 99,818
  rows) and four repeating keys (about 5,200 to 11,100 values).
- `coverage.holes` 0.15, `coverage.pairwise` 0.00 (it named two key columns as the emptiest
  pair), `coverage.density` 0.47 and `coverage.stratified` 0.21, each naming key columns.
- Coverage scored 0.29, quality 0.77 and information 1.00. Overall 0.71, grade C, CAUTION.

On a made-up table of 20,000 rows (two unique keys, one repeating key, two measurements, one
category, one date), a schema override that marks the keys as `identifier` moved
`coverage.density` from 0.62 to 0.80. Without the override the repeating key was
`numeric_continuous`.

## Alternatives considered

- **Type a repeating key as `categorical`.** It is the truest description, but
  `quality.cardinality` then fails the column for having thousands of levels, which trades one
  false alarm for another.
- **Drop only the row-order test.** This fixes unique keys and leaves repeating keys as
  measurements, which was four of the six columns above.
- **Leave it to schema overrides.** It works today, but the user has to know to do it, and a
  loop over many tables has to guess from the names anyway.

## Impact (which requirements, tests, public API or schema change)

- SPEC-01 rule 5 and its tests. `profile.py` (`_numeric_type`, `_ID_NAME`). No change to the
  report schema or to the public API.
- Scores change for tables with key columns that were typed as numbers. The benchmark summary
  and the calibration suite are rerun, and any anchor that moves is reported, not adjusted.
- Open point: a measurement whose name ends in `_id` or `_key` and that has more than 20 whole
  values would be set aside by mistake. I know of no such column in the reference datasets, and
  the override covers it.
