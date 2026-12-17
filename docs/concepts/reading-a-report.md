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
5. **The footer**: versions, seed, data fingerprint and config digest.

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
NO-GO  score 0.12  grade F  confidence 0.14
  fail    0.12  meta.row_count: The dataset has 150 rows and 5 columns.
```

The score is 0.12 because 150 rows sit close to the `bad` anchor of 30: (150 − 30) / (1000 − 30).
Confidence is 0.14 because one category of seven was measured. The sound conclusion is "this is
small", and nothing about whether iris is clean.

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
