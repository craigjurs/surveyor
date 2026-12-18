---
proposal: 0019
title: The learning curve of a sampled table should say that it is of the sample
affects: [SPEC-09@3.1.1 (now 3.2.0), section 4.6, SPEC-02 target.learning_curve]
status: Accepted
date: 2026-12-18
---
## Problem

SPEC-09 4.6.4 names three checks that use the size of the whole table when the data is a sample,
and says "Other checks are unchanged." `target.learning_curve` is one of the others. It asks
whether more rows would help, and it answers from the rows that were loaded.

For a sampled table that answer can mislead. The reference dataset Adult (32,561 rows) shows it,
read as a table with a lower row limit:

| Rows loaded | `target.learning_curve` | Overall |
|---|---|---|
| 32,561 (all) | 0.98 | 0.987 |
| 19,915 | 0.97 | 0.987 |
| 9,956 | 0.90 | 0.982 |
| 4,970 | 0.75 | 0.973 |

At 4,970 rows the check says that more data would likely help. The table has six times as many
rows already. The recommendation "collect more rows" is wrong for this person: the right advice is
"raise the row limit".

With the default limit of 1,000,000 rows the curve is flat for nearly every table, so the effect
on scores is small. The build follows the spec as written.

## Proposed change (exact new text or formula)

SPEC-09 4.6.4, add:

> `target.learning_curve` keeps its score. When the data is a sample and the check does not pass,
> its summary adds: "This was measured on a sample of {loaded_rows} rows. The table has
> {total_rows}." Its first recommendation becomes: "Raise `connectors.max_load_rows` and survey
> again before you collect more data." The check moves up one MINOR version.

The score does not change, so calibration is not affected.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-09: a fourth check gets wording for sampled data. No score changes.

## Evidence (test output, calibration numbers, references)

- The table above, from `data/reference/adult/adult.csv` read through the stand-in warehouse with
  `connectors.max_load_rows` of 20,000, 10,000 and 5,000.
- The sampling ladder of the calibration run (400,000 rows, down to 5%): overall score within
  0.014 of the unsampled score.
