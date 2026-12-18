# Leakage

## In one sentence

Leakage is when the training data holds information that you won't have at the moment you need a prediction.

## Analogy

A student gets a practice exam with the answers printed on the back. The practice score is perfect.
The real exam has nothing on the back.

## How Surveyor uses it

`target.leakage` takes one feature at a time, fits a small model on it, and measures how well it
predicts rows it hasn't seen. Honest features are rarely close to perfect on their own.

| Flag | Classes (AUC) | Numbers (R²) | Result |
|---|---|---|---|
| `leak` | 0.99 or more | 0.98 or more | Blocks: the verdict is NO-GO |
| `suspect` | 0.95 or more | 0.90 or more | WARN at most |
| `id_signal` | 0.95 or more | 0.90 or more | WARN at most: an ID says something about the target |

Each suspect takes a third off the score.

When the target and the feature are both numbers, the check also compares their ranks: is the largest
value of one in the same row as the largest value of the other, and so on down? It uses whichever of
the two results is higher. A small model can't reproduce extreme values, so without ranks it would
miss a copy of a price or an income.

## How to read the number

A suspect is a question, not a verdict: **when is this column filled in?** If it is after the outcome,
drop the column. If it is before, keep it and tell Surveyor that you checked:

```bash
surveyor scan cancer.csv --task classification --target diagnosis --checked-columns "worst perimeter,worst radius"
```

In Python that is `survey(..., checked_columns=[...])`, and in a configuration file
`checked_columns` under `[target]`. A checked column no longer counts against the score, and the report
says that you marked it. A column at the `leak` level still blocks.

The Titanic file shows the difference. `boat` is the number of the lifeboat a passenger reached, and it
predicts survival with an AUC of 0.97. That number only exists for people who got into a boat, so it
is leakage. In the breast cancer data, five measurements of the cells are also suspects. They come
from an image taken before the diagnosis, so they are fine.

## Pitfalls

- **It looks at one column at a time.** Two columns that only give the target away together, such as a
  start and an end date, get past it.
- **A noisy copy counts as a suspect, not a leak.** The target plus some random error stays below
  the blocking limit.
- **An ID that predicts the target** often means the rows were sorted or collected by outcome.
- **Leakage between rows is a different problem.** If one customer has many rows, name the customer
  column as a group. See [cross-validation](cross-validation.md).

## Further reading

- Kaufman, Rosset and Perlich (2012), "Leakage in data mining: formulation, detection, and
  avoidance", *ACM Transactions on Knowledge Discovery from Data* 6(4).
- Reference page: [target leakage](../checks/target.leakage.md)
