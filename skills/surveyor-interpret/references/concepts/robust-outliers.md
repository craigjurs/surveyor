# Robust outliers

## In one sentence

Measure "far from normal" with the median, because an extreme value can't move it much.

## Analogy

A billionaire walks into a cafe. The average customer is now a millionaire, and nobody else has
gained a penny. The median customer hasn't changed, so the billionaire stands out.

## How Surveyor uses it

Take eight salaries in thousands: 30, 32, 35, 38, 40, 41, 45 and 900.

The usual rule flags a value more than 3 standard deviations from the mean. Here the mean is 145 and
the standard deviation is 305, so 900 sits 2.5 standard deviations out and passes. It has stretched
the ruler it's measured with.

`quality.outliers` uses a ruler that doesn't stretch:

1. Take the **median**: 39.
2. Take each value's distance from the median. The median of those distances is the **MAD**, the
   median absolute deviation: 5.
3. Score each value as 0.6745 × (value − median) / MAD. The factor makes the result comparable with
   standard deviations for bell-shaped data.
4. Anything beyond 3.5 is an outlier. Here 900 scores 116, and the limits are 13 and 65.

If half the values or more are identical, the MAD is 0. The check then falls back to quartiles, and
the report says which method each column used.

Prices, counts and incomes have a long tail: most values are small and a few are large. That is their
shape, and nothing is wrong with the large ones. When a column has no negative values and leans to
the right, and the two tails of its logarithms are more alike in length, the same steps run on the
logarithms. The report then
shows a method that ends in `_log`. Zeros count as normal values.

The score comes from the average share of outliers over the continuous columns. At 1% or less it's
1, and at 10% or more it's 0.

## How to read the number

A column with `rate: 0.04` has 4 values in 100 outside `lower_fence` and `upper_fence`. Compare the
limits with what you know. An upper limit of 65 for age means that the column's retired people are
being flagged, and nothing is wrong with them.

`iforest_flag_rate` comes from an isolation forest, a method that looks at all numeric columns at
once. It can notice a row where each value is normal alone and the combination is odd, such as a
height of 190 cm with a weight of 40 kg. It's there for information and doesn't affect the score.

## Pitfalls

- **An outlier isn't an error.** In fraud detection, the outliers are what you came for.
- **The scale is chosen for each column.** Fares in the Titanic data are judged on a log scale. Ages
  aren't, because on a log scale the babies would be far below everyone else.
- **Columns with negative values stay on the plain scale,** so a long tail there still gets flagged.
- **Two clusters can hide an outlier.** The method assumes one hump.

## Further reading

- Iglewicz, B. and Hoaglin, D. (1993), *How to Detect and Handle Outliers*. The source of 0.6745 and
  3.5.
- Liu, Ting and Zhou (2008), "Isolation Forest", ICDM.
- [Reference page for the check](../checks/quality.outliers.md)
