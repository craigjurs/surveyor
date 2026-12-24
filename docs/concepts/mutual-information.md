# Mutual information

## In one sentence

Mutual information measures how much knowing one column reduces the uncertainty about another,
whatever the shape of their relation.

## Analogy

A weather forecast. If it rains on 3 days of 10 whatever the forecast said, the forecast holds
no information about rain. The more the chance of rain differs between "rain" and "dry"
forecasts, the more information it holds.

## How Surveyor uses it

Mutual information `I` is 0 when two columns have nothing to do with each other and grows
without limit as one determines the other. Surveyor reports it in nats and turns it into numbers
from 0 to 1:

- **Information coefficient** (Linfoot) `= sqrt(1 − exp(−2 I))`. For two bell-shaped columns it
  equals the absolute correlation, and it also sees curved relations.
- **Uncertainty coefficient** `= I / H(Y)`, for a class target: the share of the uncertainty
  about the class that the feature removes.

`info.relevance` estimates `I` between each feature and the target on 10,000 rows, with the
nearest-neighbour estimators of Kraskov et al. (2004) and Ross (2014) and 3 neighbours. Two
safeguards come with every estimate:

- **Is it more than nothing?** The target is shuffled 20 times. A feature is `relevant` when its
  estimate is above the 95th percentile of what it scores against shuffled targets, which for
  20 shuffles is all of them. A column of pure noise passes in about 1 case of 20.
- **How sure is it?** The estimate is repeated on 20 random halves of the rows. Their spread
  gives the 90% interval `mi_interval_90`.

`info.redundancy` uses the same measure between pairs of features (see [mRMR](mrmr.md)).

## How to read the number

- **Information coefficient 0.1:** barely more than nothing. **0.5:** a clear relation.
  **0.9:** one column nearly determines the other.
- **`relevant: false`:** the estimate could come from chance alone.

## Pitfalls

- **One feature at a time.** Two features that only matter together both score near 0.
  `target.signal` looks at all features at once.
- **Estimates from few rows are rough.** Read the interval.
- **Category columns with many levels look informative by chance.** The shuffle test corrects
  for that, which is why `relevant` matters more than the size of the number.

## Further reading

- Kraskov, Stögbauer and Grassberger (2004), "Estimating mutual information", *Physical Review
  E* 69.
- Ross (2014), "Mutual information between discrete and continuous data sets", *PLoS ONE* 9.
- Reference pages: [relevance](../checks/info.relevance.md),
  [redundancy](../checks/info.redundancy.md)
