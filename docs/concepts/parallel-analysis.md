# Parallel analysis

## In one sentence

Parallel analysis counts the directions in a dataset that are stronger than the strongest
directions of the same columns after all relations between them have been destroyed.

## Analogy

Shuffling each player's hand of cards on its own. Any pattern across the hands that was there
before and is gone after the shuffle was a real pattern.

## How Surveyor uses it

Even pure noise has a largest direction, so a threshold is needed. `info.noise_floor` finds it
from the data (Horn 1965):

1. Shuffle the rows of every column on its own. The columns keep their values and lose every
   relation to each other. The indicator columns of one category column move together.
2. Compute the eigenvalues of the shuffled matrix.
3. Repeat 20 times (`information.parallel_analysis_reps`). The threshold for the first
   direction is the 95th percentile of the first eigenvalues, and so on for each place. With 20
   repeats that is the largest of the 20.
4. `k_signal` is the number of leading directions above their threshold, up to the first that is
   not.

`signal_share` is the share of the variance in those directions. For clustering and
representation the check scores both numbers and fails when `k_signal` is 0. For other tasks it
informs and has no score, because features need not share structure to predict a target.

## How to read the number

- **`k_signal` = 0:** every column varies on its own. Groups or a compact representation are
  unlikely.
- **`k_signal` = 3, `signal_share` = 0.7:** three shared ideas hold most of the variation.
- The check also reports [the Marchenko-Pastur count](marchenko-pastur.md) as a cross-check.

## Pitfalls

- **The test is made at the 5% level.** About one dataset of pure noise in twenty gets
  `k_signal` = 1.
- **With many rows, weak structure passes.** A direction can be above the noise and still hold
  1% of the variance. Read `signal_share` with it.
- **Only the first 50 directions are tested.**

## Further reading

- Horn (1965), "A rationale and test for the number of factors in factor analysis",
  *Psychometrika* 30.
- Reference page: [noise floor](../checks/info.noise_floor.md)
