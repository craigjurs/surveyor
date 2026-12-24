---
proposal: 0034
title: info.target_information calibrates the predicted probabilities before it measures them
affects: [SPEC-04@1.0.0 (now 1.1.0), section 4.3 info.target_information, section 5, R-04.4]
status: Accepted
date: 2026-12-23
---
## Problem

`info.target_information` takes the log loss of the predictions that `target.signal` made on
held-out rows. Log loss punishes a prediction that is sure and wrong very hard. The quick model
of `target.signal` is too sure of itself on small tables, and a handful of confident misses then
hides most of what the model knows.

Measured on Titanic without the two leaking columns (1,309 rows): the model reaches an AUC of
0.84, so it clearly knows something. But 4% of the rows hold 36% of the loss, and the formula of
SPEC-04 gives "at least 0.08 of the 0.96 bits (8.3%)", a score of 0.07 and a FAIL. One column
alone, `sex`, has a mutual information of 0.20 bits with the target. A floor for all features
together that lies below one of them is correct as a floor and useless as a finding.

## Proposed change (exact new text or formula)

SPEC-04, `info.target_information`, classification:

> Before the loss is taken, the predicted probabilities `p` of a row are replaced by
> `q ∝ b × (p / b)^(1/T)`, where `b` is the out-of-fold prediction of the model that ignores the
> features (the class shares) and `T` is one number, the temperature. `T = 1` leaves `p` as it
> is, and a very large `T` gives `b`. For the rows of fold k, `T` is the value in [0.25, 100]
> with the lowest mean log loss on the rows of the other folds. `CE` is the mean log loss of
> `q`.

The bound stays valid: any predictive distribution gives a lower bound, and no row's label
takes part in its own `q`. No model is fitted again (R-04.4): the calibration uses the cached
predictions and learns one number per fold.

Evidence gets `calibrated`, `temperature` (the median over the folds) and
`cross_entropy_as_predicted_bits`. Section 5 gets `calibrate_predictions = true` (`false` is the
text of 1.0.0). Regression is unchanged.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-04 MINOR: the default result of a check that no release has shown yet, and a setting.

## Evidence (test output, calibration numbers, references)

Share of the target's uncertainty that the features explain, as specified and calibrated:

| Dataset | Rows | As specified | Calibrated | Temperature |
|---|---|---|---|---|
| Titanic without `boat` and `body` | 1,309 | 8.3% | 28.9% | 2.5 |
| Titanic | 1,309 | 66.8% | 81.8% | 2.8 |
| breast_cancer | 569 | 71.9% | 83.9% | 2.8 |
| adult | 32,561 | 49.5% | 49.6% | 1.1 |
| synthetic, strong signal | 2,000 | 61.8% | 68.0% | 1.9 |
| synthetic, random labels | 2,000 | 0.0% | 0.0% | 54 |
| random labels, 5% minority | about 1,050 | 0.0% | 0.1% | 61 |

- The large table (adult) hardly moves: there the model is calibrated already.
- With random labels the temperature runs to its upper end, the predictions become the class
  shares, and the result stays 0. So calibration does not invent information.
- Guo, Pleiss, Sun and Weinberger (2017), "On calibration of modern neural networks", for
  temperature scaling.
