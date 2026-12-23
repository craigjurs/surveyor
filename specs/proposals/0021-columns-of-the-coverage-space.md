---
proposal: 0021
title: Numeric columns that are not measurements stay out of the coverage space
affects: [SPEC-03@1.0.0 (now 1.1.0), sections 4.1, 4.4.5 and 5]
status: Accepted
date: 2026-12-23
---
## Problem

SPEC-03 4.1 builds the coverage space from every numeric feature column. Three kinds of numeric
column are not measurements on a line, and each one produces empty regions that are not real.

1. **Few distinct values.** A passenger class of 1, 2 or 3 has nothing between its values by
   design. On `titanic`, `coverage.pairwise` reports that 94% of the area between `pclass` and
   `fare` is empty. On `diabetes` the two-valued column `sex` takes `coverage.pairwise` from 1.00
   to 0.00.
2. **Mostly missing.** `body` in `titanic` is 91% missing. More than half of the rows would be
   dropped, so 4.1 fills the gaps with the median, and 91% of the rows pile up at one value.
3. **One value fills most rows.** `capital-gain` in `adult` is 0 in 92% of the rows. The range
   from 0 to the few large values counts as a hole.

## Proposed change (exact new text or formula)

SPEC-03 4.1, replace the first step:

> Take the numeric feature columns, but leave out:
> - a column with at most `coverage.counted_levels` (default 20) distinct values. It is counted
>   like a category column by `coverage.categorical` and may be a group column of
>   `coverage.stratified`;
> - a column with a missing rate above `coverage.max_missing_rate` (default 0.5);
> - a column where one value fills more than `coverage.max_mode_share` (default 0.5) of the rows.
>
> Evidence of every check that uses the space lists these columns with the reason, under
> `left_out_columns`.

SPEC-03 5, add the three settings to `[coverage]`.

**A consequence for `coverage.reference`.** Once a column such as `pclass` is out of the space,
the distance test of 4.5.7 can't see that the reference data has a class that training lacks.
Train on first and second class of `titanic` and give all passengers as reference: as specified
54.2% of the reference rows are far from every training row (score 0.27). With the column
counted, 1.1% are (score 0.87, a pass). So this proposal adds to 4.5.7: a reference row is also
not covered when its value in a counted column, numeric or categorical with at most 50 levels,
occurs in no training row. The score uses the share of rows that are far or have such a value,
with the same anchors. With that rule the example scores 0.27 again and names `pclass = 3`. A
category column was never in the space, so for text categories this is new: as specified, a
plan or a region that training never saw goes unnoticed by the distance test. The setting is
`count_unseen_levels`, default true.

**What the code does now:** the three settings exist with the defaults above. The owner was asked
on 2026-12-23 whether to build with them or as written. The build went on with them while waiting,
because the method as written fails on most real tables. Setting them to 0, 1.0 and 1.0 gives
SPEC-03 1.0.0 as written, and tests cover both.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-03 if read as a correction before first release of the checks, MAJOR if scores
that were published must stay. No coverage score has been published yet. I suggest 1.1.0.

## Evidence (test output, calibration numbers, references)

Coverage category score, classification or regression task, seed 0. "These three" has only the
settings of this proposal at 20, 0.5 and 0.5.

| Dataset | As specified | These three | Columns left out |
|---|---|---|---|
| `diabetes` | 0.58 | 0.86 | `sex` |
| `titanic` | 0.32 | 0.57 | `pclass`, `sibsp`, `parch`, `body` |
| `adult` | 0.35 | 0.55 | `education-num`, `capital-gain`, `capital-loss` |
| `iris`, `wine`, `breast_cancer` | 0.52, 0.85, 0.79 | the same | none |

**Not solved by this proposal: codes stored as numbers.** `hospital_clean` has `ZipCode` and
`PhoneNumber` as numbers, and `tax_clean` has `zip` and `area_code`. They have many distinct
values, so none of the three rules leaves them out, and a postcode against a phone number is
83% empty. Coverage is 0.47 and 0.40 for these two cleaned tables, and their verdict goes from GO
to CAUTION. A fix needs schema inference to know a code from a measurement, which is SPEC-01.
Until then the person can give such a column a type, for example
`schema={"zip": "categorical"}`.

The limit of 20 is the one at which schema inference (SPEC-01) already notes a whole-number
column as "low cardinality". A column above the limit that still moves in whole steps is the
subject of proposal 0023.
