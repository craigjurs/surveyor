# Spectral entropy

## In one sentence

Spectral entropy is one number between 0 and 1 that says how much a series looks like noise: 1
is pure noise, and near 0 is one clean, repeating rhythm.

## Analogy

A radio. Tuned to a station, the sound has a tune: a few notes carry it and you can hum along.
Between stations there is hiss, which is every pitch at once in equal parts, and nobody can hum
the next second of hiss. Spectral entropy measures how close the sound is to hiss.

## How Surveyor uses it

Any series can be written as a sum of waves of different lengths. The **spectrum** says how much
of the movement each wave length carries.

`ts.forecastability`

1. estimates the spectrum (Welch's method),
2. turns it into shares that add up to 1,
3. computes the entropy of those shares, `−Σ p ln p`, and divides by the largest value it could
   have, so the result lies between 0 and 1.

If a few wave lengths carry everything, the shares are uneven and the entropy is low. If all
carry the same, it is 1.

The score is 1 at an entropy of 0.60 or less and 0 at 0.95 or more. The check reports two
companions:

- **Autocorrelation** at lag 1 and at the season length: how much the series looks like itself
  one step and one season earlier.
- **Ljung-Box test**: a small p-value says the series is not white noise.

**The random walk test.** In a random walk each value is the last one plus a step nobody can
foresee. Such a series has one telltale property: the change over 7 steps varies exactly 7
times as much as the change over 1 step. Surveyor computes that **variance ratio** over the
horizon, after taking out the season and the average step (the drift).

- Ratio near 1: a random walk. The entropy of the *changes* is scored, because the changes say
  what can be foreseen. A season still counts (it shows in the changes), and so does a steady
  drift: the part of the movement that the drift explains is credited.
- Ratio far below 1: noise around a line or a season. That can be forecast, and the entropy of
  the values is scored.
- Ratio above 1: steps that keep their direction. Also scored on the values.

"Near 1" means within 0.20, or within two standard errors for a short series.

## How to read the number

- **Below 0.6:** a clear rhythm or trend. Something repeats, and a model can learn it.
- **0.6 to 0.95:** some structure in a lot of noise. Forecasts will be rough.
- **Above 0.95:** as good as noise. Expect no model to beat the average by much.

## Pitfalls

- **A wandering series looks forecastable and isn't.** A random walk has low entropy, because
  its slow wander puts all the movement into long waves. Yet its next step is a coin flip.
  Surveyor tests for this (see below) and then scores the changes of the series, not its values.
- **A series close to a walk is treated as one.** A series that pulls back to its level only
  slowly (each value is 0.95 times the last plus noise) is a walk for all practical purposes over
  a short horizon, and is scored like one. Over a long horizon it is not.
- **It measures rhythm, not the reason.** A series driven by prices or weather can look noisy on
  its own and still be forecastable with those columns.
- **Short series give noisy spectra.** Below about 50 observations, read it loosely.
- **Rare events are invisible.** A series that is flat except for three spikes has little
  entropy to speak of, and the spikes are the whole problem.

## Further reading

- Goerg (2013), "Forecastable component analysis", *Proceedings of the 30th International
  Conference on Machine Learning*.
- Ljung and Box (1978), "On a measure of lack of fit in time series models", *Biometrika*.
- Reference page: [forecastability](../checks/ts.forecastability.md)
