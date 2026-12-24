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

## How to read the number

- **Below 0.6:** a clear rhythm or trend. Something repeats, and a model can learn it.
- **0.6 to 0.95:** some structure in a lot of noise. Forecasts will be rough.
- **Above 0.95:** as good as noise. Expect no model to beat the average by much.

## Pitfalls

- **A wandering series looks forecastable and isn't.** A random walk has low entropy, because
  its slow drift puts all the movement into long waves. Yet its next step is a coin flip. When
  the entropy is low and the lag-1 autocorrelation is above 0.9, the summary says so. Look at
  `ts.baseline_backtest`: if nothing beats "tomorrow equals today", that is what you have.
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
