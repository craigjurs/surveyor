# ROC AUC

## In one sentence

AUC is the chance that a model gives a random row of one class a higher score than a random row of the other.

## Analogy

Show a doctor two patients, one sick and one healthy, and ask who is sick. AUC is how often the doctor
picks the right one. Tossing a coin gets 0.50.

## How Surveyor uses it

`target.signal` scores classification on AUC: 0.85 or more scores 1, and 0.55 or less scores 0.
`target.leakage` uses the AUC of each feature alone.

With more than two classes, Surveyor computes the AUC of each class against all the others and takes
the plain mean. A rare class counts as much as a common one.

## How to read the number

| AUC | What it says |
|---|---|
| 0.50 | No better than guessing |
| 0.70 | A pattern, with many mistakes |
| 0.85 | A strong pattern |
| 0.99 | Suspiciously good: check for [leakage](leakage.md) |

`target.signal` also compares probabilities. `log_loss` above `log_loss_baseline` means they are worse
than always giving the class shares, and the check fails. That can happen with a fair AUC: the model
ranks the rows well, but is far too sure of itself.

## Pitfalls

- **AUC hides rare classes.** With 1 positive in 1,000, an AUC of 0.95 can still mean that most alarms
  are false.
- **It isn't accuracy.** 0.85 doesn't mean that 85% of the predictions are right.
- **It's a quick model's score.** Treat it as evidence that a pattern exists, not as a forecast of your
  final result.

## Further reading

- Fawcett (2006), "An introduction to ROC analysis", *Pattern Recognition Letters* 27(8).
- Reference page: [learnable signal](../checks/target.signal.md)
