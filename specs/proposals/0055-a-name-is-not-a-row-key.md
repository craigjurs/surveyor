---
proposal: 0055
title: The duplicates check sets aside row keys, not every unique column
affects: [SPEC-01@4.3.0, section 5 quality.duplicates]
status: Proposed
date: 2026-12-28
---
## Problem

`quality.duplicates` counts hidden copies: rows that match an earlier row once the `identifier`
columns and the time column are left out. The idea is that a record loaded twice gets a new ID
and is otherwise the same.

A text column becomes an `identifier` when nearly all of its values differ (rule 8 of the type
inference). That holds for a transaction reference, and it also holds for a name: a beer, a
product, a person. A name is not a key that a loader hands out. It is part of what the row says.
When the check leaves it out, two different things with the same measurements count as copies.

## Proposed change (exact new text or formula)

In SPEC-01, `quality.duplicates`, the definition of `hidden_rate` becomes:

> `hidden_rate` = same, after dropping the **row keys** and the time column (if declared
> later); catches rows that differ only by an ID. A row key is an `identifier` column that
> does not carry the note `"key column: values repeat"` and for which one of these holds:
> the column name matches the key pattern of section 4.1 rule 5,
> `(?i)(^id$|_id$|^id_|uuid|^key$|_key$)`; or it matches the row number pattern
> `(?i)(index|^unnamed: \d+$)`; or the user set the type with a schema override.
> Any other `identifier` stays in the comparison.

The check goes to version 1.2.0.

## Evidence (test output, calibration numbers, references)

The clean beers reference table has 2,410 rows. Since proposal 0054 its `id` column is an
`identifier`, and its beer name always was one.

- With `id` and the name left out: 236 hidden copies (9.8%), score 0.54.
- With only `id` and the row number left out: 33 (1.4%).

Most of the 236 are different beers of one brewery with the same style, size and strength.

## Alternatives considered

- **Leave out no text column at all.** Simpler, but a text key such as a UUID in a column named
  `order_uuid` would then hide real copies.
- **Decide by how the values look** (length, digits, letters). Harder to explain, and a product
  code and a short name look alike.
- **Leave it as it is.** The false alarm then shows on any table with a name column and an ID.

## Impact (which requirements, tests, public API or schema change)

- SPEC-01 `quality.duplicates` text, the check at version 1.2.0, its tests and its generated
  page. No change to the report schema or the public API.
- A copy that differs only in a unique text column with an ordinary name (for example `ref`) is
  no longer counted. A schema override that types the column `identifier` brings it back.
- The benchmark summary is rerun, and any score that moves is reported.
