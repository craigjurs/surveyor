# Sampling large tables

## In one sentence

When a table has more rows than Surveyor loads, it surveys a fixed sample and says so in the report.

## Analogy

A cook tastes one spoonful to judge the pot. That works if the soup was stirred, and it tells you
the taste, not how much soup there is. Surveyor takes its spoonful the same way every time, and it
counts the pot separately.

## How Surveyor uses it

Surveyor loads up to `connectors.max_load_rows` rows, 1,000,000 unless you change it. A table or a
Spark DataFrame with more rows is sampled before it is loaded. Files and pandas DataFrames are
never sampled.

The sample is chosen by a hash, not by chance. Each row is turned into a number from 0 to 999,999,
and the row is kept if its number is below a limit. For a quarter of the table the limit is
250,000. The filter that Surveyor sends looks like this:

```sql
WHERE pmod(xxhash64(0, `customer`, `amount`, `day`), 1000000) < 250000
```

The first value, `0`, is the seed. Three things follow from choosing rows this way:

- **The same rows every time.** The same table version and the same seed give the same sample, so
  two surveys can be compared.
- **Copies stay together.** Two identical rows get the same number. Both are kept or both are
  dropped, so the duplicate rate of the sample matches the table.
- **Groups stay whole.** If you name `groups`, for example a customer ID, only those columns are
  hashed. A customer is in the sample with all their rows or with none.

A forecasting series is never sampled by rows, because a series with holes isn't a series. With
`groups`, whole series are sampled. Without them, Surveyor stops with `TOO_LARGE_FOR_TASK` and
suggests a shorter time window or a coarser frequency.

Three checks would give the wrong answer if they counted the rows of the sample, because they ask
"is there enough data?". They use the size of the whole table:

| Check | What it uses when the data is a sample |
|---|---|
| `quality.size` | The row count of the whole table |
| `target.sample_sufficiency` | Class or row counts scaled up to the whole table |
| `target.balance` | Class counts scaled up; shares come from the sample |

Scaled counts carry `"estimated": true` in the evidence, and the summary says "about".

## How to read the number

The report's `dataset` block has four fields:

- `total_rows`: rows in the source.
- `loaded_rows`: rows Surveyor surveyed.
- `sample_fraction`: `loaded_rows / total_rows`. It's the share that was loaded, which lands
  close to the share that was asked for, not exactly on it.
- `sampling_method`: `none`, `hash_rows` or `hash_groups`.

A `sample_fraction` of 0.1 means every rate in the report (missing values, duplicates, outliers)
was measured on a tenth of the table. Rates from 100,000 rows or more are steady. A count that is
marked as estimated is the sample's count divided by `sample_fraction`.

In calibration, a 400,000-row table surveyed whole and from samples down to 5% gave overall scores
within 0.014 of each other.

## Pitfalls

- **Rare things can be missed.** A class with 30 rows in 20 million has about 1.5 rows in a sample
  of a million. If the rare class is the point of the project, survey a view that keeps all of it.
- **Near-copies aren't kept together.** Two rows that differ in one column, such as a load time,
  get different numbers. Rows that are equal in every column get the same number, so exact
  duplicates are kept or dropped together.
- **The fingerprint is of the sample.** Two surveys of one table with different seeds or limits
  have different fingerprints.
- **A view can change under you.** A Delta table has a version, and the report records it. A view
  or a non-Delta table has none, so "the same rows every time" holds only while the data is
  unchanged.
- **The sample's rows are reordered.** A cluster can return rows in any order, so Surveyor sorts a
  sample by a hash of each row. The order in the table has no meaning for the survey.

## Further reading

- The SQL reference of your warehouse, for the functions `xxhash64` and `pmod`.
- Lohr (2021), "Sampling: Design and Analysis", 3rd edition, chapter 2.
