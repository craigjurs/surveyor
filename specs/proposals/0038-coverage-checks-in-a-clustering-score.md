---
proposal: 0038
title: For clustering, the checks that measure empty space inform and don't count
affects: [SPEC-05@1.1.0, new section 4.5; SPEC-02 rubric, tasks.clustering.checks]
status: Proposed
date: 2026-12-24
---
## Problem

The clustering rubric gives the category `coverage` a weight of 0.25. Three of its checks,
`coverage.holes`, `coverage.density` and `coverage.pairwise`, measure empty space inside the
data and uneven density. Groups are exactly that: dense places with empty space between them.

So the better the groups, the lower the coverage score, and the overall score moves the wrong
way.

## Proposed change (exact new text or formula)

New section 4.5 of SPEC-05, and the rubric:

> **4.5 Coverage checks in a clustering task.** `coverage.holes`, `coverage.density` and
> `coverage.pairwise` run and are reported, with weight 0 for the task `clustering`: they don't
> count in the category or the overall score and can't hold a GO back. Empty space between
> groups is what the task looks for. `coverage.categorical`, `coverage.stratified` and
> `coverage.reference` keep their weight.

```toml
[tasks.clustering.checks]
"coverage.holes" = 0.0
"coverage.density" = 0.0
"coverage.pairwise" = 0.0
```

The task `representation` is left as it is. Its question is a different one, and a
representation of data with holes does have a gap in what it has seen.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. Rubric 1.4.0, a MINOR step: the task `clustering` could not be run before this
version, so no existing score changes.

## Evidence (test output, calibration numbers, references)

Four groups in five columns, 1,000 rows, before and after:

| Data | Overall before | Verdict before | Overall after | Verdict after |
|---|---|---|---|---|
| tight groups (spread 0.5) | 0.66 to 0.73 | CAUTION | 0.90 to 0.94 | GO |
| blurry groups (spread 2.0) | 0.89 | GO | 0.83 to 0.84 | CAUTION in 2 of 3 tables, GO in 1 |
| evenly spread points, no groups | 0.70 | CAUTION | 0.52 to 0.58 | CAUTION |

Before, blurry groups scored higher than tight ones, and tight groups scored below data with no
groups at all. The category `coverage` was 0.0 for the tight groups.

## Alternatives considered

- **Leave the spec as it is (option B).** The report then says CAUTION for the cleanest
  clustering data, for a reason the reader has to explain away.
- Set the category weight of `coverage` to 0 for clustering. That would also silence the checks
  on categories and on a reference dataset, which still mean something.
- Measure coverage inside each group. More honest, and a new method that needs its own spec.

The owner is asked to choose between this proposal and option B. The build has this proposal
switched on, in three lines of `rubrics.toml`.
