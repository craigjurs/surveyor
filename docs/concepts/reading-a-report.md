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
2. **The header**: file name, task, target, overall score, grade, verdict and confidence. If one very
   low check kept the verdict from being GO, its name is here.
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

Scan the bundled iris file with `--task classification --target species` and you get this:

```
GO  score 0.82  grade B  confidence 0.55
  pass    1.00  quality.cardinality: 0 of 1 category column with too many levels; on average 0.0% of the rows are in rare levels.
  pass    1.00  quality.constant: Every column varies.
  pass    1.00  quality.duplicates: 1 exact duplicate of an earlier row (0.7%), and 1 (0.7%) if you ignore IDs and time.
  pass    1.00  quality.missing: No values are missing.
  pass    1.00  quality.outliers: 0.0% of the values in 4 continuous columns are outliers, on average.
  warn    0.49  quality.size: The dataset has 150 rows and 4 usable features, or 38 rows for each feature.
  pass    1.00  quality.types: No column has a type problem.
  warn    0.58  target.balance: 3 classes; the smallest has 50 rows (33.3%).
  pass    1.00  target.label_consistency: 0 rows (0.0%) share all features with a row that has a different target.
  warn    0.33  target.leakage: 2 features to check. The best single feature, petal length (cm), reaches AUC 0.988.
  skipped    -  target.learning_curve: Skipped: needs at least 200 rows with a target
  warn    0.80  target.sample_sufficiency: The smallest class has 50 rows for 4 encoded features: 12.5 for each. 20 or more is comfortable.
  pass    1.00  target.signal: A quick model reaches AUC 0.98, where 0.50 is guessing.
  pass    1.00  target.validity: 150 rows with a target; 0.0% have none.
  1 more for other tasks: see 'surveyor tasks' and --task.
```

The measurements predict the species very well, and the data is clean. The warnings say two things.
First, the dataset is small. Second, two petal measurements are almost good enough on their own, so ask
whether they were taken before the species was known. For iris they were. Confidence is 0.55 because the
coverage and information checks don't exist yet.

## Pitfalls

- **Skipped is neither good nor bad.** Read the reason. It often means you didn't declare a target
  or a time column, or that the check is for another task.
- **An ERROR is a hole in the report.** It doesn't lower the score, so check for errors before you
  trust a GO.
- **`<rare>` and `<redacted>` are deliberate.** Reports hold totals and rates, never rows. Labels
  seen in fewer than 5 rows become `<rare>`, and cell values in error messages become
  `<redacted>`.
- **The same fingerprint means the same data, in any row order.** The fingerprint adds up row
  hashes, so shuffling the rows doesn't change it.

## Further reading

- [Scoring](scoring.md)
- [Glossary](glossary.md): every statistical word of a report in one or two plain sentences.
- `surveyor explain CHECK_ID` prints the explanation for one check.
- `surveyor schema --json` prints the JSON Schema of the report.
