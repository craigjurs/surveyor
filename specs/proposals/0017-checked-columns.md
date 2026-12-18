---
proposal: 0017
title: Let the user mark strong features as checked for leakage
affects: [SPEC-02@2.0.0, R-02.5, R-02.8]
status: Accepted
date: 2026-12-17
---
## Problem

`target.leakage` can't tell a very good feature from one that gives the target away. It asks the user
to check when the column is recorded, which is the right question. But the user has no way to answer.
Three suspects bring the check to 0, and a check below 0.30 keeps the verdict from being GO (SPEC-00
4.7, rule 7). A dataset with several strong, honest features stays at CAUTION for good.

The owner chose this option over two others: leaving it, and letting suspects never hold back a GO.
The second would let the lifeboat column in `titanic` through, which is a real leak at AUC 0.965.

## Proposed change (exact new text or formula)

SPEC-02 5: `[target] checked_columns = []`, also as `survey(checked_columns=...)` and
`surveyor scan --checked-columns a,b`.

SPEC-02 4.4, `target.leakage`, new flag:

"`checked`: a column named in `config.target.checked_columns` that would be `suspect` or
`id_signal`. The user has confirmed that it is recorded before the outcome. It doesn't count in the
score, gets no recommendation, and is listed in the summary and the evidence. A `leak` stays a
`leak`, also for a checked column. A name that is not a column is an `InputError` with code
`COLUMN_NOT_FOUND`."

A column at the `leak` level still blocks, because an honest feature with AUC 0.99 alone is rare and
the cost of being wrong is high. Someone who is sure can raise `leak_auc` or `leak_r2`.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-02 and for the check: a new setting, and no change without it.

## Evidence (test output, calibration numbers, references)

`breast_cancer`, 569 rows. Five features reach AUC 0.955 to 0.966 alone. They are measurements of the
cells, taken before the diagnosis.

| Checked columns | `target.leakage` | Overall | Verdict |
|---|---|---|---|
| none | 0.00 | 0.818 | CAUTION |
| three of the five | 0.33 | 0.859 | GO |
| all five | 1.00 | 0.941 | GO |
