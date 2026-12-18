# Learning curves

## In one sentence

A learning curve shows how a model's score changes as it gets more rows to learn from.

## Analogy

Learning a language, the first hundred words change everything. The ten-thousandth hardly matters.

## How Surveyor uses it

`target.learning_curve` trains the model of `target.signal` on 10%, 25%, 50%, 75% and 100% of the
training rows, and tests each one on the same hidden rows. It needs 200 rows or more.

The check looks at the end of the curve. `tail_slope` is the score with all rows minus the score with
half of them, which is what the last doubling gained. A gain of 0.005 or less scores 1, and 0.05 or
more scores 0.

## How to read the number

A `tail_slope` of 0.04 on AUC means that the last doubling raised AUC by 0.04. The next doubling will
probably bring a bit less.

- **Still rising:** collect more rows before you spend time on tuning.
- **Flat and high:** you have enough rows of this kind.
- **Flat and low:** more of the same rows won't help. Look for better features.

## Pitfalls

- **A good score here doesn't mean a good dataset.** Pure noise gives a flat curve too. Read it
  together with `target.signal`.
- **Small datasets wobble.** Look at `std` next to each point before you trust a small rise.
- **It only covers more rows of the same kind.** Rows from a new region or season can help when the
  curve is flat.

## Further reading

- Perlich, Provost and Simonoff (2003), "Tree induction vs. logistic regression: a learning-curve
  analysis", *Journal of Machine Learning Research* 4.
- Reference page: [learning curve](../checks/target.learning_curve.md)
