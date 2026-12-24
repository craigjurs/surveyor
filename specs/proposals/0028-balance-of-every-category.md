---
proposal: 0028
title: Every report shows the balance of each category column
affects: [SPEC-01@4.0.0 (now 4.1.0), section 4.3 (a new check), SPEC-02 rubric, SPEC-07 interpret skill]
status: Accepted
date: 2026-12-23
---
## Problem

A reader of a report can't see how the values of a column are spread. The owner asked for this on
2026-12-23: "Its important to know that something is 80/20 in fact. Maybe you just always report
the percent of each category?"

What exists today:

- `surveyor profile` keeps the row counts of the five most common values of a `categorical` or
  `boolean` column (`top_labels`). It gives counts and no shares, and a survey report doesn't
  hold it: `report.dataset.columns` has the type, the missing rate and the number of distinct
  values of a column, and nothing about which values.
- `quality.constant` speaks only when one value fills 99% of a column.
- `target.balance` reports the class shares of the target, and of no other column.
- Since SPEC-03 1.1.0 a numeric column where one value fills more than half the rows is left out
  of the coverage space. The summary of `coverage.holes` names it. That is a side remark of a
  coverage check, and it says nothing about category columns.

So a table where 85% of the rows are of one group, or where a flag is 92% "no", gets no line in
the report that says so.

## Proposed change (exact new text or formula)

SPEC-01 4.3, a new check:

> #### quality.balance (v1.0.0)
>
> Reports how the rows are spread over the values of each column that has few values. It always
> runs, it never fails, and it has weight 0 in the built-in rubric: it informs and doesn't judge.
> Whether 80/20 is a problem depends on the use, which the reader knows and the check doesn't.
>
> Columns: feature columns and the target, of type `categorical` or `boolean`, and numeric columns
> with at most 20 distinct values. For each, `levels`: every value with its row count and its
> share of the non-missing rows, largest first. At most 10 values are listed, and the rest are
> summed as `other` with the number of values in it. A value with fewer than
> `privacy.min_label_count` rows goes into `<rare>` (R-00.23). `top_share` is the share of the
> most common value, and `missing_rate` is given beside it.
>
> Other numeric columns: listed under `dominant_values` only when one value fills at least
> `dominant_share` (default 0.5) of the non-missing rows, with that value and its share. A
> single number that half the rows share is a default, a floor or a "none" code, and the reader
> should know.
>
> Columns of type `identifier`, `text`, `datetime`, `constant` and `empty` are not listed.
> Category columns with more than 50 values get one line with `n_unique` and `top_share`.
>
> Score: always 1.0. Severity: PASS. Confidence 1.0.
> Summary: names up to three columns with the highest `top_share`, for example "The most
> lopsided columns: capital-loss (95.3% are 0), capital-gain (91.7% are 0), native-country
> (91.2% United-States). Balance is listed for 12 columns." If no column has a `top_share` of 0.5 or
> more: "No column has a value that fills half the rows. Balance is listed for 9 columns."
> The HTML report shows the levels of each column as a table of shares.

SPEC-02, built-in rubric: `"quality.balance" = 0.0` for every task.

SPEC-07: the interpret skill mentions the balance of a column when it explains a finding about
that column, and the survey skill names the most lopsided columns in its summary.

Not proposed: a score or a warning threshold. If the owner wants one later, the evidence is
there to build it on.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-01 MINOR (4.1.0): a new check, and no existing score changes because its weight is 0.
SPEC-02 MINOR for the rubric entry; rubric 1.2.0. The report schema stays at 1.4: the check uses
the evidence field that every check has. Package MINOR or PATCH, as the owner prefers.

## Evidence (test output, calibration numbers, references)

What the table would say for two reference datasets. Shares of non-missing rows.

`titanic` (1,309 rows):

| Column | Values | Balance |
|---|---|---|
| `sex` | 2 | male 64.4%, female 35.6% |
| `pclass` | 3 | 3: 54.2%, 1: 24.7%, 2: 21.2% |
| `embarked` | 3 | S 69.9%, C 20.7%, Q 9.4% |
| `sibsp` | 7 | 0: 68.1%, 1: 24.4%, 2: 3.2%, and 4 more |
| `parch` | 8 | 0: 76.5%, 1: 13.0%, 2: 8.6%, and 5 more |

`adult` (32,561 rows):

| Column | Values | Balance |
|---|---|---|
| `sex` | 2 | Male 66.9%, Female 33.1% |
| `race` | 5 | White 85.4%, Black 9.6%, Asian-Pac-Islander 3.2%, and 2 more |
| `workclass` | 8 | Private 73.9%, Self-emp-not-inc 8.3%, Local-gov 6.8%, and 5 more (5.6% missing) |
| `native-country` | 41 | United-States 91.2%, Mexico 2.0%, and 39 more |
| `capital-gain` | 119, numeric | 0 in 91.7% of the rows |
| `capital-loss` | 92, numeric | 0 in 95.3% of the rows |
| `hours-per-week` | 94, numeric | not listed: the most common value, 40, fills 46.7% |

Today's report says none of this about `race`, `native-country` or `sex`, and `quality.constant`
reports "Every column varies" for `capital-loss` at 95.3%.

`hours-per-week` shows where the mark of 0.5 falls. With a mark of 0.4 it would be listed.
