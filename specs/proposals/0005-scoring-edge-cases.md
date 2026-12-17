---
proposal: 0005
title: Scoring edge cases in SPEC-00 4.6 and 4.7
affects: [SPEC-00@1.2.1, R-00.21, R-00.28]
status: Proposed
date: 2026-12-17
---
## Problem

1. **`ramp` with equal anchors.** 4.6 says it returns 1.0 "if x is on the good side". When
   `good == bad`, nothing says which side is good. A missing-rate check with both anchors at 0.1
   would want low values to score 1.
2. **Nothing scored.** 4.7 doesn't say what verdict and grade to give when no check has a score,
   for example when every check was skipped.
3. **INCOMPLETE passes the gate.** R-00.28 compares only the score with `--fail-under`. If 30% of
   checks crash and the rest score 0.95, the verdict is INCOMPLETE but the exit code is 0, so a CI
   gate goes green.
4. **Does `other` carry weight?** 4.7 gives "every category" weight 1.0. R-00.16 lists seven
   categories including `other`, and SPEC-02 4.2 lists six. It changes overall confidence: one
   measured category gives 1/7 or 1/6.

## Proposed change (exact new text or formula)

1. 4.6: give `ramp` and `log_ramp` a keyword `higher_is_better: bool = True`, "used only when good
   == bad", and have each check pass its direction.
2. 4.7, new rule 9: "If no category has a score, the overall score and grade are `null` and the
   verdict is `INCOMPLETE`, unless a blocking check failed."
3. R-00.28: exit code 1 also when `--fail-under` is given and the verdict is `INCOMPLETE`.
4. 4.7: "The Phase 0 rubric covers the six categories in SPEC-02 4.2. `other` has weight 0."

**What Phase 0 does now:** (1) equal anchors assume higher is better; (2) as proposed, because some
answer is needed; (3) the spec as written, except that a `null` score exits with 1; (4) the literal
reading, seven categories.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR by the rules in `specs/README.md`, because point 3 changes an exit code and point 4 changes a
number. No release has used either. Points 1 and 2 alone would be MINOR.

## Evidence (test output, calibration numbers, references)

- `ramp(0.5, good=0.1, bad=0.1)` returns 1.0 today. For a missing rate, that calls 50% missing
  perfect.
- Iris has overall confidence 0.143 (1/7) now and would have 0.167 (1/6) after point 4. Scores and
  verdicts don't move.
