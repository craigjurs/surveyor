# Cross-validation

## In one sentence

Cross-validation trains a model several times, each time hiding a different part of the rows, and tests it on the part it didn't see.

## Analogy

To find out whether a class understood a lesson, you don't ask the questions you solved on the board.
You ask new ones. Cross-validation takes turns, so that every question is new once.

## How Surveyor uses it

`target.signal` splits the rows into 5 parts. It trains on four, predicts the fifth, and repeats until
every row has one prediction from a model that never saw it. `target.leakage` uses 3 parts, to save
time.

The parts depend on your task:

- **Classes:** each part has about the same share of every class.
- **Numbers:** the rows are split at random.
- **Groups:** all rows of one group go in the same part. Name the column with `groups=` in Python or
  `--groups` on the command line.

Datasets above 50,000 rows are sampled first. Change that with `target.max_model_rows`, and the number
of parts with `target.cv_folds`.

## How to read the number

The score comes from all the held-out predictions together. `auc_fold_std` or `r2_fold_std` says how
much the parts differ. Above 0.1 they disagree a lot, and the check reports low confidence.

## Pitfalls

- **Declare your groups.** Suppose each patient has ten rows. Without groups, the model sees nine of
  them and recognises the patient in the tenth. In one of our tests, with features and outcomes that
  are pure chance, that gives an AUC above 0.95.
- **Time isn't handled yet.** Random parts let a model learn from the future. Splits that respect time
  arrive with forecasting.
- **It can't tell you about new situations.** All parts come from the same dataset, with the same
  blind spots.

## Further reading

- Hastie, Tibshirani and Friedman (2009), *The Elements of Statistical Learning*, section 7.10.
- Reference page: [learnable signal](../checks/target.signal.md)
