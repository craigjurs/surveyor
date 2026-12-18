# R-squared

## In one sentence

R² is the share of the variation in a number that a model explains.

## Analogy

Guess every house price as the city average, and you'll be off by a lot. If knowing the size and the
street removes 60% of the squared error, R² is 0.60.

## How Surveyor uses it

`target.signal` scores regression on R² for hidden rows: 0.60 or more scores 1, and 0 or less scores 0.
`target.leakage` uses the R² of each feature alone.

The check also reports `relative_mae`, the model's average error divided by the error of always
guessing the median. Above 1, the model is worse than that guess, and the check fails.

## How to read the number

- **1.0** is a perfect prediction. On real data, look for [leakage](leakage.md).
- **0.38** means 38% of the variation is explained. For people's health or behaviour that can be
  useful.
- **0 or below** means that guessing the mean works as well or better. Hidden rows make values below 0
  possible.

## Pitfalls

- **A few extreme values can decide it.** With a target such as income, R² can be close to 0 although the
  model is fine for most rows. Check `target.distribution`, and try the logarithm of the target.
- **What counts as good depends on the field.** 0.60 is weak in physics and strong in psychology.
- **It has no units.** Read `mae` to see the size of the errors in the units of your target.

## Further reading

- Hastie, Tibshirani and Friedman (2009), *The Elements of Statistical Learning*, chapter 7.
- Reference page: [learnable signal](../checks/target.signal.md)
