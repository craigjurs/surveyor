---
proposal: 0046
title: A check that the series of a hierarchy add up
affects: [SPEC-05@1.1.0, sections 3 and 4.3, SPEC-00 task fields and report schema]
status: Proposed
date: 2026-12-26
---
## Problem

Many forecasting tables hold series that belong together in levels: stores inside regions,
products inside categories. Often the table also holds the totals, either as rows of their own
(a row for "North" next to the rows of its stores) or as a column (`region_sales` repeated on
every store row).

When the parts don't add up to the total in the history, something is wrong in the data: a
store is missing for some weeks, a row is counted twice, or the total comes from another system
with other rules. It is like a budget whose line items don't match the bottom line. A forecast
built on such a table inherits the mismatch, and nobody can say which of the two numbers to
trust.

None of the nine checks of section 4.3 looks at this. `ts.gaps` sees a missing time stamp in one
series, and not that the total of that week no longer matches its parts.

**Not built.** This proposal asks for a tenth check. It does not change any check that exists.

## Proposed change (exact new text or formula)

### A new task field

> `hierarchy` (optional, forecasting only): a list of columns from the widest level to the
> narrowest, for example `["region", "store"]`. Every column must also be in `groups`. Without
> it, `ts.hierarchy` is SKIPPED with the hint "name the hierarchy columns to run this check".

Shell form: `--hierarchy region,store`. Python form: `survey(..., hierarchy=["region", "store"])`.
A parity test covers both.

### Where the totals come from

> A total is read in one of two ways:
>
> 1. **Total rows.** A row whose narrower column is empty, or holds the value of
>    `ts.hierarchy.total_label` (default `"Total"`), is the total of its parent for that time
>    stamp.
> 2. **Total columns.** `ts.hierarchy.totals` maps a level to a column that holds its total,
>    for example `{"region": "region_sales"}`.
>
> If the table has neither, only the structure rules below are checked and the evidence says
> `totals_found: false`.

### The check `ts.hierarchy`

> For every parent and time stamp that has a total, compute
> `gap = |total − sum of the children| / max(|total|, 1e-9)`.
> A cell is a **mismatch** when `gap > ts.hierarchy.rel_tol` (default 0.005, which allows for
> rounding).
>
> `mismatch_share` = mismatched cells / cells with a total.
>
> Structure rules, checked with or without totals:
> - `children_with_two_parents`: children that appear under more than one parent (a store in
>   two regions).
> - `unstable_children_share`: share of time stamps in which the set of children of a parent
>   differs from its most common set.
>
> Score = `1 − min(1, mismatch_share / 0.10)`, lowered to at most 0.50 when
> `children_with_two_parents > 0`.
> PASS when `mismatch_share ≤ 0.01` and no child has two parents. WARN up to 0.05. FAIL above.
> The check is never blocking.
>
> Evidence (aggregates only, R-00.23): `levels`, `cells_checked`, `mismatch_share`,
> `median_gap`, `max_gap`, `children_with_two_parents`, `unstable_children_share`,
> `totals_found`, and the three parents with the largest share of mismatches (labels with fewer
> than `privacy.min_label_count` rows shown as `"<rare>"`).

The numbers 0.005, 0.01, 0.05 and 0.10 are starting values. They are to be set by calibration
before the check ships, as CAL requires, and not by me.

### Only for values that add

> The check assumes the target adds up (units, revenue, counts). For a target that does not
> (a price, a rate, a percentage), the user must not name a hierarchy. The check page and the
> hint say so.

### Advice, and what stays out

> When the check runs, its advice says: forecast every level, then make the forecasts add up
> (bottom-up, or MinT reconciliation), and score the levels with a scaled error such as RMSSE.

Surveyor does not reconcile forecasts and does not test whether forecasts add up. That is
modelling, and it comes after the survey.

### Weight

> `ts.hierarchy` belongs to the temporal dimension. It counts in the score only when
> `hierarchy` is given. Its weight is set in calibration so that a table with a clean hierarchy
> keeps the score it has today.

## Version impact (MAJOR / MINOR / PATCH and why)

- SPEC-05 MINOR (1.2.0): one new check, one new option group.
- SPEC-00 MINOR: new task field `hierarchy`. Report schema 1.6 (the field is recorded).
- Rubric MINOR. Package 0.5.0 or a 0.4.x follow-up, at the owner's choice.

A table without `hierarchy` gives the same report as before, with one more SKIPPED line.

## Evidence (test output, calibration numbers, references)

No numbers yet: the check does not exist. To be produced when it is built:

| Benchmark entry (synthetic, 3 regions × 8 stores, 104 weeks) | Expected |
|---|---|
| Totals equal the sum of the stores | PASS, `mismatch_share` 0 |
| Totals rounded to whole units | PASS (inside `rel_tol`) |
| One store missing in 10% of the weeks, totals unchanged | FAIL, mismatch near 0.10 in one region |
| One store listed under two regions | score at most 0.50 |
| A clean table scores above a table with mismatches | ordering |

A generator `make_hierarchy(mismatch_share=...)` in `surveyor.testing.synth` would feed these.

Reference: Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition,
chapter 11 (hierarchical and grouped series). The M5 competition data has this shape (items,
departments, categories, stores, states).

## Alternatives considered

- **Advice only, no check.** Cheapest. It leaves a real data fault unseen, which is the kind of
  thing Surveyor is for.
- **Find the hierarchy without being told.** Surveyor could guess that `store` nests inside
  `region`. A wrong guess gives a false alarm on every table with two id columns, so the user
  names the columns.
- **Total rows only, no total columns.** Simpler to build. Tables that repeat the total in a
  column are common in exports from reporting tools, so both are proposed. Dropping the second
  form would be an acceptable cut.
- **Make a mismatch blocking.** Too hard: a small, known difference between two source systems
  is common, and the lower level can still be forecast.
- **Grouped series that cross (region × product).** Left for later. This proposal covers levels
  that nest.
