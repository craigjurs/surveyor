# mRMR: relevant and not redundant

## In one sentence

Minimum redundancy, maximum relevance (mRMR) orders features so that each next one tells much
about the target and little that the features before it already told.

## Analogy

Picking a jury. You want people who know the matter, and you don't want twelve who all read the
same newspaper.

## How Surveyor uses it

`info.redundancy` measures [mutual information](mutual-information.md) between every pair of the
top 50 features, on 5,000 rows, and turns it into a strength from 0 to 1. For two numeric
columns that is the information coefficient. With a category column it is the share of that
column's entropy, because a category with two levels can't hold more than its own entropy.

- **Groups:** features linked by a strength above `information.redundancy_threshold` (0.90) form
  one group. The score looks at the share of features in such groups: 1 at 10% or less, 0 at
  60% or more. The check never does worse than a warning.
- **`mrmr_ranking`** (with a target): start with the feature that tells most about the target.
  Then again and again take the feature with the largest
  `I(feature; target) − mean I(feature; features already taken)`. The first 20 are listed.

## How to read the number

- **A group of five:** five columns, one source of information. Keep the one that is easiest to
  get and to explain.
- **The ranking:** a short list to start from when you want few features.

## Pitfalls

- **It is greedy.** The ranking is good, not the best possible one.
- **One feature at a time.** As for relevance, features that only matter together rank low.
- **Dropping isn't always right.** Tree models cope with repeats, and several noisy copies
  together can be better than one.

## Further reading

- Peng, Long and Ding (2005), "Feature selection based on mutual information", *IEEE
  Transactions on Pattern Analysis and Machine Intelligence* 27.
- Reference page: [redundancy](../checks/info.redundancy.md)
