# Adversarial validation

## In one sentence

Adversarial validation trains a model to tell two datasets apart: if it can, the two are different.

## Analogy

Shuffle photos from two holidays and ask a friend to sort them back. If the friend manages easily,
the two places look different. If it comes down to guessing, they look alike.

## How Surveyor uses it

`coverage.reference` runs when you pass reference data: rows like the ones the model will meet in
use (`reference=` in Python, `--reference` on the command line). It answers two questions.

1. **Is the reference data inside what the training data covers?** `ooc_share` is the share of
   reference rows that lie farther from every training row than the ruler of `coverage.holes`
   allows. The check groups those rows into regions and gives them in original units. A row
   with a category that no training row has, such as a plan that is new, is not covered either.
   `unseen_level_share` is the share of such rows, `unseen_levels` lists the values, and
   `not_covered_share` is the share of rows that are one or the other.
2. **Can a model tell the two apart?** It labels training rows 0 and reference rows 1, trains a
   gradient boosting model with 5-fold cross-validation and reports the AUC as `adv_auc`. The five
   features that the model relied on most are in `top_features`.

The score has two parts. 60% comes from `not_covered_share`: 0.02 or less scores 1, and 0.20 or more scores
0. 40% comes from `adv_auc`: 0.60 or less scores 1, and 0.90 or more scores 0. The target column is
left out, so the reference data doesn't need one.

## How to read the number

- **`adv_auc` near 0.5:** the model can't tell them apart. The training data looks like the
  reference data.
- **`adv_auc` of 0.7:** there are differences. Look at `top_features`.
- **`adv_auc` above 0.9:** the two are plainly different in at least one feature.
- **`ooc_share` of 0.12:** for 12% of the reference rows the training data has nothing nearby.

See [ROC AUC](roc-auc.md) for how to read an AUC.

## Pitfalls

- **One column can do it alone.** A date, an identifier or a batch number separates any two
  datasets perfectly. Remove such columns or mark them, then read the result again.
- **Different doesn't always hurt.** A feature that shifted but that the model hardly uses matters
  little. Compare `top_features` with what carries the signal.
- **A high AUC with a low `ooc_share`** means the mix changed but no new territory appeared.
  Reweighting may be enough. A high `ooc_share` means the model must work where it has seen nothing.
- **It can't see a change in the relation between features and target.** For that you need labelled
  reference data and a test of the model itself.

## Further reading

- Sugiyama and Kawanabe (2012), *Machine Learning in Non-Stationary Environments*, MIT Press.
- Rabanser, Günnemann and Lipton (2019), "Failing loudly: an empirical study of methods for
  detecting dataset shift", *NeurIPS 32*.
- Reference page: [reference](../checks/coverage.reference.md)
