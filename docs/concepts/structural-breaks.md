# Structural breaks

## In one sentence

A structural break is a moment after which a series runs at a different level, so that what
came before no longer describes what comes next.

## Analogy

A river gauge that reads steadily for years and then, the day a dam opens upstream, drops a
metre and stays there. Averages over the whole record now describe a river that no longer
exists. Only the readings since the dam are about today's river.

## How Surveyor uses it

`ts.structural_breaks` looks for changes of the mean level.

1. It takes the season out (see [STL](stl-decomposition.md)) and removes the steady trend, so
   that neither is mistaken for a jump.
2. It estimates the noise of the series from differences one season apart, in a way that a few
   jumps hardly disturb.
3. It tries every place to split the series in two and keeps the split that explains the most,
   if it explains more than noise would. It then splits the parts again, up to 5 breaks
   (binary segmentation). No part may be shorter than `min_segment`.

It reports the break dates, and how long the **last regime** is, the stretch since the last
break: as a share of the series and in seasons.

The score is about that last regime, because it is all a model can learn the present from. No
break gives 1. With a break, the score is 1 when the last regime holds 3 seasons or more and 0
when it holds 1 or less.

## How to read the number

- **`n_breaks: 0`:** one regime. The whole history counts.
- **A break long ago:** the score stays high. Consider training on the last regime only.
- **A break near the end:** the score is low. There is little data about how the series
  behaves now.
- **`break_dates`:** compare them with what you know. A price change, a new system, a merger?

## Pitfalls

- **A found break is a question, not an answer.** Ask what happened on that date. A change in
  how the data is recorded is a data problem. A change in the world is a modelling problem.
- **A wandering series gives breaks everywhere.** A random walk has no fixed level to break
  from. If `ts.seasonality_trend` says `difference`, read the breaks loosely.
- **A bend in the trend counts as breaks.** Growth that speeds up is cut into steps.
- **Only the level is tested.** A series that becomes twice as noisy at the same level, or
  whose season changes shape, passes.
- **Small breaks in noisy series are missed.** A jump of less than about twice the usual noise
  is not found.

## Further reading

- Bai and Perron (2003), "Computation and analysis of multiple structural change models",
  *Journal of Applied Econometrics*.
- Truong, Oudre and Vayatis (2020), "Selective review of offline change point detection
  methods", *Signal Processing*.
- Reference page: [structural breaks](../checks/ts.structural_breaks.md)
