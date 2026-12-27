# Distances in tables with numbers and categories

## In one sentence

To look for groups, Surveyor has to say how far apart two rows are, and for a table that mixes
numbers with categories there are three common ways to say it, each with its own blind spot.

## Analogy

Comparing two people. One is 5 cm taller, the other lives in a different town. Which of the
two differences is bigger? There is no natural answer. You have to pick an exchange rate
between centimetres and towns, and different exchange rates make different pairs of people look
alike.

## How Surveyor uses it

The setting `[clustering] mixed_distance` picks the exchange rate for a table with categories.
The three clustering checks then run the same way on top. A table of numbers alone ignores it.

- **`famd`** (the default). Every column counts about the same, whether it is a number or a
  category with 2 or 20 values. Inside a category, a rare value weighs more than a common one.
  See [FAMD](famd.md).
- **`kprototypes`**. Numbers are put on one scale. Every category column in which two rows
  differ adds the same fixed cost, `gamma` (default 0.5), however rare the values are. This is
  the distance of Huang's k-prototypes method.
- **`gower`**. A number counts as its share of the range of its column, a category as same (0)
  or different (1), and the distance is the average over the columns. Surveyor places the
  rows as points whose squared distance is that average, which loses nothing. Every row is compared
  with every other, so at most `gower_max_rows` (2,000) rows are used, drawn at random.

Surveyor uses the *distance* of the last two methods and then groups and counts as always
(k-means, gap statistic, silhouette, stability). It does not run the original k-prototypes or
k-medoids programs. The evidence of every clustering check names the distance under `matrix`.

Measured on tables of 600 rows with 4 known groups, 5 tables each. "Found" is how well the true
groups are recovered when 4 are asked for (1.00 is perfect). "Count" is how many groups the gap
statistic reports in the 5 tables.

| Where the groups show | `famd` found / count | `kprototypes` found / count | `gower` found / count |
|---|---|---|---|
| In numbers and categories | 1.00 / 4, 4, 4, 1, 4 | 1.00 / 4, 4, 4, 4, 4 | 0.95 / 4, 4, 4, 4, 4 |
| In numbers only, categories are noise | 0.98 / 4, 4, 4, 4, 4 | 0.98 / 4, 4, 4, 4, 4 | 0.00 / 3, 3, 3, 3, 3 |
| In categories only, numbers are noise | 0.92 / 1, 2, 1, 1, 1 | 0.00 / 1, 1, 1, 1, 1 | 0.92 / 4, 7, 5, 10, 5 |
| Numbers on very unlike scales | 1.00 / 4, 4, 4, 1, 4 | 1.00 / 4, 4, 4, 4, 4 | 0.95 / 4, 4, 4, 4, 4 |
| Noise categories with a rare value (95% / 5%) | 0.99 / 1, 1, 1, 1, 1 | 0.99 / 4, 4, 4, 4, 1 | 0.64 / 1, 1, 1, 1, 1 |
| No groups at all (the right count is 1) | 1, 1, 1, 1, 1 | 1, 1, 1, 1, 1 | 3, 3, 3, 3, 3 |

## How to read the number

- **`famd`** finds the groups in every situation, and miscounts them when a category has a
  rare value or when the groups live in the categories alone. The report says so when a column
  has a value that fewer than 1 row in 10 holds.
- **`kprototypes`** counts right wherever the numbers carry the groups, also with rare values.
  It is blind to groups that live in the categories alone, unless you raise `gamma`.
- **`gower`** is the one to try when you believe the groups live in the categories: it finds
  them, though it may count too many. It sees groups in tables that have none, so never trust
  it by itself.
- **Two distances that agree** on the number of groups are worth more than either alone.

## Pitfalls

- **No distance is right for every table.** The table above is the reason there is a setting.
- **`gower` on a table without groups reports 3.** Check with `famd` or `kprototypes` whether
  there are groups at all before reading its count.
- **`gamma` is an exchange rate, and you set it.** 0.5 says one category mismatch equals half a
  squared standard deviation of a number. Larger values make categories matter more.
- **A category with many noise values drowns `gower`.** With 20 values almost every pair of
  rows differs in that column, and that says nothing.
- **Changing the distance changes the score.** Compare reports made with the same setting.

- **`gower` on a machine with a faulty maths library.** Gower's distance needs one large
  matrix decomposition. Surveyor checks the answer, and on the rare machine where the library
  gets it wrong (the report warns about such a machine at the top) it stops with an error
  instead of giving wrong groups. `famd` and `kprototypes` work there.

## Further reading

- Huang (1998), "Extensions to the k-means algorithm for clustering large data sets with
  categorical values", *Data Mining and Knowledge Discovery*.
- Gower (1971), "A general coefficient of similarity and some of its properties", *Biometrics*.
- Pagès (2014), *Multiple Factor Analysis by Example Using R*, the chapter on FAMD.
- Reference page: [number and separation of groups](../checks/cluster.structure.md)
