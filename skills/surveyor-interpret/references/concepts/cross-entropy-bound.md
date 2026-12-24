# The cross-entropy bound

## In one sentence

The gap between how uncertain the target is on its own and how uncertain it is after a model's
prediction is a floor for the information that the features hold about the target.

## Analogy

Twenty questions. Before any answer you need a certain number of yes/no questions to find the
thing. If after hearing the clues you need fewer, the clues were worth the difference, at least.
Better questions might show they were worth more, never less.

## How Surveyor uses it

`info.target_information` uses the predictions that `target.signal` made on rows the model had
not seen. It fits nothing itself.

- **Classes:** `H(Y)` is the entropy of the class shares, in bits: 1 bit for two equal classes.
  `CE` is the mean log loss of the predictions, in bits. Then
  `I >= H(Y) − CE`, and `fraction_explained = (H(Y) − CE) / H(Y)`.
- **Calibration first.** A quick model on few rows is too sure of itself, and log loss punishes
  a confident miss very hard. So the check first moves the predicted probabilities towards the
  class shares by one number, the `temperature`, which it learns on the other folds. A
  temperature of 1 changes nothing, and 2.5 means the model was much too sure.
  `cross_entropy_as_predicted_bits` is the loss before that step.
  `information.calibrate_predictions = false` switches it off.
- **Numbers:** `I >= 0.5 × log2(variance of the target / mean squared error)` bits, and
  `fraction_explained = 1 − MSE / variance`, the R² on unseen rows.

The score is 1 at a fraction of 0.50 or more and 0 at 0.05 or less.

## How to read the number

- **"At least 0.62 of the 0.97 bits (64%)":** the features remove about two thirds of the
  uncertainty about the class.
- **A fraction near 0:** the quick model found nothing. That is a floor: a better model or
  better features could find more.

## Pitfalls

- **It is a floor, not the truth.** The true information can be higher, never lower.
- **Calibration uses one number.** A model that is too sure in one region and too cautious in
  another still loses some of what it knows.
- **It inherits the folds of `target.signal`.** Leakage raises it just as it raises the AUC.

## Further reading

- Cover and Thomas (2006), *Elements of Information Theory*, 2nd edition, chapter 2.
- Reference page: [target information](../checks/info.target_information.md)
