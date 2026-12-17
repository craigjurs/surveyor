---
proposal: 0012
title: One very low check score keeps the verdict from being GO
affects: [SPEC-00@2.0.0, SPEC-02]
status: Accepted
date: 2026-12-17
---
## Problem

The verdict follows the average, so six good checks can hide one that failed. A dataset with 25%
duplicate rows scores 0 on `quality.duplicates`, 0.86 overall, and gets GO.

The owner agreed on 2026-12-17 that one very low check should cap the verdict at CAUTION. The limit of
0.30 was given as an example, and this proposal uses it.

## Proposed change (exact new text or formula)

SPEC-00, scoring rule 7, first sentence: "GO if overall ≥ 0.80, no blocking failure, and no scored
check below 0.30." The rest stays, so such a dataset gets CAUTION. NO-GO is unchanged.

The report names the check that held the verdict back, for example "CAUTION because
`quality.duplicates` scored 0.00". Scores and grades don't change, only the verdict.

Build it in Phase 2, with the other scoring changes.

**What Phase 1 does now:** the average alone decides.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR for SPEC-00: the verdict changes for some datasets. The rubric version goes up too.

## Evidence (test output, calibration numbers, references)

Of the 17 calibration datasets, two would go from GO to CAUTION. None would change in another way:

| Dataset | Overall | Check below 0.30 |
|---|---|---|
| `wine` | 0.878 | `quality.size`, 0.27: only 178 rows |
| `beers_clean` | 0.805 | `quality.cardinality`, 0.00: many rare breweries and cities |

Both findings are true, so CAUTION is fair. `beers_clean` does show that the rule gives a harsh check
more power, so `quality.cardinality` is worth watching.

With `with_duplicates(make_tabular(seed=0), rate)`, the rule starts to apply at about 15% duplicates:

| Duplicates | `quality.duplicates` | Overall | Verdict now | Verdict with the rule |
|---|---|---|---|---|
| 10% | 0.53 | 0.93 | GO | GO |
| 14% | 0.32 | 0.90 | GO | GO |
| 15% | 0.26 | 0.89 | GO | CAUTION |
| 25% | 0.00 | 0.86 | GO | CAUTION |
