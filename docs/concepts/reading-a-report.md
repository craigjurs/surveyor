# Reading a report

## In one sentence

A report gives the verdict first, then the category scores, then the evidence behind every check.

## Analogy

It reads like a blood test. The doctor's note at the top says whether to worry. The table below
shows which values are out of range, and each line can be traced to a measurement.

## How Surveyor uses it

`surveyor scan data.csv` writes the same report twice: `surveyor-report.html` for people and
`surveyor-report.json` for programs. The HTML file needs no network, so you can email it.

From top to bottom, the HTML report has:

1. **Blocking failures**, in a red panel. The panel is there only when something blocks.
2. **The header**: file name, task, overall score, grade, verdict and confidence.
3. **The category table**: one row for each category in the rubric. "Not measured" means that no
   check in it produced a score.
4. **The checks**, grouped by category. Open one to see what it measures, why that matters, what a
   low score means, what to do, and the evidence.
5. **The columns**: each column's type, gaps and distinct values, and anything odd about how the
   file was read.
6. **The footer**: versions, seed, data fingerprint and config digest.

Each check has one of six severities:

| Severity | Meaning |
|---|---|
| PASS | The score is 0.80 or more |
| WARN | The score is from 0.50 to 0.80 |
| FAIL | The score is below 0.50 |
| INFO | Describes the data and has no score |
| SKIPPED | Didn't run; the report says why |
| ERROR | Broke while running; the report gives the error type and message |

## How to read the number

Scan the bundled iris file and you get this:

```
GO  score 0.92  grade A  confidence 0.17
  pass    1.00  quality.cardinality: 0 of 1 category column with too many levels; on average 0.0% of the rows are in rare levels.
  pass    1.00  quality.constant: Every column varies.
  pass    1.00  quality.duplicates: 1 exact duplicate of an earlier row (0.7%), and 1 (0.7%) if you ignore IDs and time.
  pass    1.00  quality.missing: No values are missing.
  pass    1.00  quality.outliers: 0.0% of the values in 4 continuous columns are outliers, on average.
  warn    0.44  quality.size: The dataset has 150 rows and 5 usable features, or 30 rows for each feature.
  pass    1.00  quality.types: No column has a type problem.
```

The score is the mean of seven checks: six at 1.00 and one at 0.44. Confidence is 0.17 because one
category of six was measured. The sound conclusion is "clean, and small". Whether iris can predict
the species is a question for checks that arrive in later phases.

## Pitfalls

- **Skipped is neither good nor bad.** Read the reason. It often means you didn't declare a target
  or a time column.
- **An ERROR is a hole in the report.** It doesn't lower the score, so check for errors before you
  trust a GO.
- **`<rare>` and `<redacted>` are deliberate.** Reports hold totals and rates, never rows. Labels
  seen in fewer than 5 rows become `<rare>`, and cell values in error messages become
  `<redacted>`.
- **The same fingerprint means the same data, in any row order.** The fingerprint adds up row
  hashes, so shuffling the rows doesn't change it.

## Further reading

- [Scoring](scoring.md)
- `surveyor explain CHECK_ID` prints the explanation for one check.
- `surveyor schema --json` prints the JSON Schema of the report.
