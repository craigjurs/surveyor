---
proposal: 0055
title: A duplicate is an exact copy of a row
affects: [SPEC-01@4.3.0, quality.duplicates; SPEC-05@1.2.0, section on quality checks for a forecasting task]
status: Accepted
date: 2026-12-30
---
## Problem

`quality.duplicates` reported two numbers. `exact_rate` counted rows that equal an earlier row
in every column. `hidden_rate` counted rows that equal an earlier row after the identifier
columns and the time column were left out, to find a record that was loaded twice under two IDs.
The score used the larger of the two.

`hidden_rate` needs a guess about which columns to leave out, and the guess goes wrong. A text
column in which every value is different is typed `identifier` (type inference rule 8). A
product name is such a column. On the clean beers reference table (2,410 rows) the check left
out both the ID and the beer name and reported 236 hidden copies (9.8%, score 0.54). The rows
were different beers.

A first version of this proposal kept `hidden_rate` and narrowed the guess: leave out only
columns whose name looks like a key. That removed the false alarm on beers (33 hidden copies
left) and opened a new gap: a unique code in a column with an ordinary name stays in the
comparison, and a real copy is missed.

## Decision

The project owner decided on 2026-12-30: "A duplicate is a complete duplicate of all values in
the row. Otherwise it's not a duplicate. End of story."

The check makes no guess. Two rows that differ in any column are two rows.

## Proposed change (exact new text or formula)

SPEC-01, `quality.duplicates`, version 2.0.0:

> A duplicate is a row that equals an earlier row in every column. Identifier columns and the
> time column are part of the comparison. Two rows that differ in any column are two rows.
>
> Raw metric: `exact_rate` = share of rows that duplicate an earlier row
> (`df.duplicated(keep="first")`), using all columns.
>
> Score: `ramp(exact_rate, good=0.01, bad=0.20)`.
>
> The rule is the same for every task.
>
> Evidence: `exact_rate`, `n_exact`, `n_duplicate_groups`, size of the largest duplicate group.

`hidden_rate` and `n_hidden` leave the evidence. The summary no longer has the clause "if you
ignore IDs and time". The advice about rows that match apart from ID or time is gone.

SPEC-01 section 10, calibration: a table with planted copies that differ only in an added `id`
column reports no duplicate.

SPEC-05: the sentence on `quality.duplicates` for a forecasting task says that the check counts
only rows that equal an earlier row in every column, as for every task.

The version step is major (1.x to 2.0.0) because two evidence fields are removed. The report
schema number does not change: evidence fields of one check are not part of the schema.

## Consequences

- **A table in which every row has its own ID has no duplicates.** The check reports none, by
  definition. Most warehouse tables are like this. The check stays useful on files and extracts
  without a row ID.
- **A record loaded twice under two IDs is not reported.** That is a real data problem, and it
  is not a duplicate row under this definition. A person who wants to look for it drops the ID
  column and surveys again, or follows the `duplicate-groups` playbook, which shows how to
  count such rows by hand and labels the count as exploration.
- The type inference of proposal 0054 does not change. An `identifier` is still left out of
  the coverage and outlier checks. It is no longer left out of anything in this check.
- The note `"key column: values repeat"` stays in the profile. This check no longer reads it.

## Evidence

Reference tables, before (main at `fe44842`) and after:

| Table | Rows counted before | Rows counted after | Score before | Score after |
|---|---|---|---|---|
| beers, clean | 236 hidden, 0 exact | 0 | 0.54 | 1.00 |
| beers, dirty | 47 hidden, 0 exact | 0 | 0.95 | 1.00 |

The benchmark run with this change is in `benchmarks/results/latest-summary.json`.

## Tests

- Copies that differ only in an `id` column: `exact_rate` 0, score 1, no `hidden_rate` field.
- 500 rows written twice: 500 duplicates. The same table with one more column that differs in
  every row: 0 duplicates, whatever the column is called and whatever type the user gives it.
- A table with a time column that differs in every row: 0 duplicates. Without it: the exact
  count and the group sizes.

## Not done

A count of rows that match apart from the ID, shown as a note that does not affect the score.
It can be added later if it is wanted.
