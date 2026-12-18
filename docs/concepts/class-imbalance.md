# Class imbalance

## In one sentence

Classes are imbalanced when one of them has far fewer rows than another.

## Analogy

A smoke alarm that never rings is right 99.9% of the time. It's also useless.

## How Surveyor uses it

`target.balance` blends two measurements, half each:

- **Rows in the smallest class.** 200 or more scores 1, and 20 or fewer scores 0.
- **Evenness.** This is the entropy of the class shares divided by its highest possible value, so 1
  means equal classes. 0.90 or more scores 1, and 0.40 or less scores 0.

If the smallest class has fewer than 10 rows, the check fails whatever the blend says. It doesn't
block.

## How to read the number

With two classes, evenness of 0.90 is a split of about 32 to 68, and 0.40 is about 8 to 92.

`imbalance_ratio: 24` means that the largest class has 24 times as many rows as the smallest. Look at
`min_class_count` first. A 1% class with 5,000 rows gives a model something to learn from, and a 30%
class with 12 rows doesn't.

## Pitfalls

- **Don't judge a model by accuracy here.** Use results per class, or [AUC](roc-auc.md).
- **Keep the shares equal when you split.** Otherwise the test set can end up with no rare rows.
- **Copying the rare rows adds no information.** Copies in both the training and the test rows make the
  result look better than it is.
- **Rare can be normal.** Fraud is rare. The score says the job is hard, not that the data is wrong.

## Further reading

- He and Garcia (2009), "Learning from imbalanced data", *IEEE Transactions on Knowledge and Data
  Engineering* 21(9).
- Reference page: [class balance](../checks/target.balance.md)
