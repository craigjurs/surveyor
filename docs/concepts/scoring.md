# Scoring

## In one sentence

Surveyor turns each measurement into a score from 0 to 1, averages the scores by category, and
averages the categories into one overall score with a grade and a verdict.

## Analogy

Think of a house inspection. The inspector rates the roof, the wiring and the plumbing
separately, then gives an overall view. A worn carpet lowers the rating a little. A gas leak stops
the sale, however good the kitchen is.

## How Surveyor uses it

**Ramps.** Each check measures something and places it between two anchors: a `good` value that
scores 1 and a `bad` value that scores 0. Values between them fall on a straight line, and values
beyond them stay at 1 or 0. `quality.duplicates` uses `good = 1%` and `bad = 20%`, so a dataset with
10.5% duplicate rows scores 0.50. Some checks blend two or more ramps.

**Severity.** A score of 0.80 or more is a PASS, 0.50 or more is a WARN, and anything lower is a
FAIL. INFO, SKIPPED and ERROR results have no score and don't count.

**Categories.** A category score is the weighted mean of its check scores. The overall score is
the weighted mean of the categories that have a score. The weights come from the rubric,
`src/surveyor/scoring/rubrics.toml`, and differ by task:

| Task | quality | target | coverage | information |
|---|---|---|---|---|
| any | 0.50 | | 0.25 | 0.25 |
| classification, regression | 0.25 | 0.35 | 0.20 | 0.20 |

Within the target category, leakage and signal count double, and class balance counts one and a half
times. To use your own weights, copy that file, change it, and pass it with `rubric=` or `--rubric`.

**Confidence.** Each check says how far to trust its score, also from 0 to 1. Overall confidence is
multiplied by the share of the rubric that was measured.

**Grade and verdict.**

| Overall score | Grade | Verdict |
|---|---|---|
| 0.90 or more | A | GO |
| 0.80 to 0.90 | B | GO |
| 0.65 to 0.80 | C | CAUTION |
| 0.50 to 0.65 | D | CAUTION |
| below 0.50 | F | NO-GO |

Three rules override the table. If a blocking check fails, the overall score is capped at 0.49 and
the verdict is NO-GO. If one check scores below 0.30, a GO becomes CAUTION, and the report names the
check. The three checks on repeated columns (`info.conditioning`, `info.redundancy`,
`info.spectrum`) are the exception: they can only warn, and a warning from them leaves a GO as it
is. If more than 25% of the selected checks end in an error, the verdict is
INCOMPLETE and there is no grade.

**A worked example.** Suppose a rubric has three categories: quality (weight 1), target (weight 2)
and coverage (weight 1).

| Category | Check scores | Category score | Confidence |
|---|---|---|---|
| quality | 1.00 and 0.60 | 0.80 | 1.0 |
| target | 0.65 | 0.65 | 0.8 |
| coverage | none ran | none | none |

- Overall score: (1 × 0.80 + 2 × 0.65) / (1 + 2) = 0.70. That is a C, and the verdict is CAUTION.
- Mean confidence of the measured categories: (1 × 1.0 + 2 × 0.8) / 3 = 0.867.
- Share of the rubric measured: (1 + 2) / (1 + 2 + 1) = 0.75.
- Overall confidence: 0.867 × 0.75 = 0.65.

If the target check were blocking and scored 0.10, the weighted mean would be 0.33 and the verdict
NO-GO.

## How to read the number

Read the verdict, then the blocking failures, then the lowest category. Look at confidence before
you compare two scores: a 0.85 at confidence 0.30 says that one area was fine and others were never
looked at.

This version has no coverage or information checks yet. So confidence can't rise above 0.50 for the
task `any`, or 0.60 for classification and regression.

## Pitfalls

- A score isn't a probability of success. 0.70 doesn't mean a 70% chance that the model works.
- Two overall scores compare fairly only with the same task, rubric version and configuration. The
  report records all three.
- A high mean can hide one bad check. Open the category.
- The anchors are judgement calls. [Calibration](calibration.md) tests whether they rank datasets
  sensibly; it can't prove them right.

## Further reading

- [Reading a report](reading-a-report.md)
- [Calibration](calibration.md)
- SPEC-00 sections 4.6 and 4.7 in `specs/00-foundation.md` have the exact rules.
