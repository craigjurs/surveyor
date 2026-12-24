---
proposal: 0035
title: info.conditioning stops at a warning, and a check that stops at a warning does not hold a GO back
affects: [SPEC-04@1.0.0 (now 1.1.0), section 4.3; SPEC-00@3.2.0 (now 3.3.0), section 4.7 rule 7]
status: Accepted
date: 2026-12-24
---
## Problem

SPEC-00 rule 7 keeps a verdict from GO when any scored check is below 0.30. SPEC-04 gives
`info.conditioning` a score of 0 when one numeric column is an exact copy or sum of others. So a
table with a price in dollars and the same price in cents gets CAUTION for that alone.

Repeated columns make the coefficients of a plain linear model unstable. They leave a tree model
alone, and a regularised linear model too. The check's own advice says so. A verdict of CAUTION
for the whole dataset says more than the finding supports.

The same holds for `info.spectrum` and `info.redundancy`. SPEC-04 caps their severity at WARN
("redundancy is rarely fatal there"), and rule 7 looked at the score only, so they could hold a
GO back all the same.

The owner decided in the review of Phase 4 (2026-12-24): `info.conditioning` is a warning only.

## Proposed change (exact new text or formula)

SPEC-04, `info.conditioning`:

> Severity capped at WARN: repeated columns trouble a linear model and leave a tree model alone.

SPEC-00, section 4.7, rule 7:

> **Verdict.** GO if overall ≥ 0.80, no blocking failure, and no scored check below 0.30. NO-GO
> if overall < 0.50 or a blocking failure. Otherwise CAUTION. The report names the checks below
> 0.30 that kept the verdict from being GO. A check that its spec caps at WARN
> (`Check.warns_only`) does not keep the verdict from GO, whatever its score, as long as its
> severity is not FAIL.

The capped checks are `info.conditioning`, `info.redundancy` and `info.spectrum`. The last one
may fail for a `representation` task, and then it holds a GO back like any other check.

Every other check keeps the rule of proposal 0012, also when it warns with a very low score.
`target.leakage` does that for features it asks the reader to look at, and it should go on
holding a GO back.

Scores and weights do not change. The check still counts in its category and in the overall
score, and it still appears among the priorities.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-04 MINOR (with proposals 0030 to 0034 in 1.1.0). SPEC-00 MINOR (3.3.0): a verdict can
change from CAUTION to GO for a dataset whose only very low check is one of the three capped
ones. No score changes. The rubric stays at 1.3.0.

## Evidence (test output, calibration numbers, references)

- Titanic without the leaking columns, with `fare_pence` (fare × 240) and `family`
  (`sibsp` + `parch`) added: `info.conditioning` scores 0.00 with the two dependency sets named.
- A synthetic table of 3,000 rows and 6 independent features with a clear signal: GO. With one
  feature added a second time in other units: `info.conditioning` 0.00, severity WARN, and the
  verdict is the same as without the copy
  (`test_repeated_columns_alone_do_not_turn_go_into_caution`).
- Calibration benchmark: 72 of 72 expectations pass, and no verdict or score of the 26 datasets and
  variants differs from the run before the change. Breast cancer stays CAUTION: `info.redundancy`
  scores 0.00 there and no longer holds it back, and `target.leakage` (0.00, five features to
  look at) still does.

## Alternatives considered

- A floor of 0.30 on the score of `info.conditioning`. It hides how bad the collinearity is and
  leaves the same problem for the two other capped checks.
- Weight 0 for the check. Then it would not count at all, and for regression, where linear
  models are common, it should.
- Let no check with a severity below FAIL hold a GO back. I built this first. It let breast
  cancer through as GO, although `target.leakage` scores 0.00 there with a warning for five
  features to look at. The rule now names the capped checks.
- Leave rule 7 and cap only the severity. Then the word in the report changes and the verdict
  does not, which is not what was decided.
