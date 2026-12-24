# Condition number and VIF

## In one sentence

The condition number says how close a set of numeric features is to repeating itself exactly,
and the variance inflation factor (VIF) says which features are to blame.

## Analogy

Two witnesses who always tell the same story. You learn the story, but you can never find out
which of the two saw it. A linear model has the same trouble with two features that move
together.

## How Surveyor uses it

`info.conditioning` looks at the standardised numeric features (classification and regression):

- **Condition number** `κ = largest singular value / smallest singular value`. If the smallest
  is below 10⁻¹² of the largest, some features are exact combinations of others: `κ` is
  infinite, `singular` is true, and `dependency_sets` lists which features belong together.
- **VIF** of a feature `= 1 / (1 − R²)`, where `R²` says how well the other features predict
  it. A VIF of 10 means that 90% of the feature is already known from the others. `high_vif`
  lists the features above 10.

The score is 1 at `κ` of 30 or less and 0 at 1,000 or more, on a logarithmic scale. The check
counts fully for regression and half for classification.

## How to read the number

- **`κ` below 30:** a linear model can tell the features apart.
- **`κ` of 100 to 1,000:** coefficients of a linear model swing with small changes of the data.
  Predictions can still be fine.
- **Infinite:** a plain linear model has no single answer.

## Pitfalls

- **Tree models hardly care.** Gradient boosting and random forests predict as well with
  repeated features. Only the reading of feature importance suffers: it is split among the
  repeats.
- **It is about numeric features only.** `info.redundancy` also sees category columns and
  relations that are not straight lines.
- **Regularisation is the usual cure**, not dropping columns by hand.

## Further reading

- Belsley, Kuh and Welsch (1980), *Regression Diagnostics*, chapter 3.
- Reference page: [conditioning](../checks/info.conditioning.md)
