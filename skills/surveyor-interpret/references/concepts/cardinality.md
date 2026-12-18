# Cardinality

## In one sentence

Cardinality is how many different values a column has, and both extremes cause trouble.

## Analogy

A shopkeeper learns what the regulars like. There's little to learn from a hundred people who each
came in once. And if every customer is the same person, the shopkeeper learns nothing about
customers in general.

## How Surveyor uses it

Two checks look at the two ends.

**Too many values: `quality.cardinality`.** It looks at category columns, such as country or
product.

- A column has high cardinality if it has more than 50 levels and more than 5% of its values are
  distinct.
- A level is rare if it has fewer than 5 rows, or fewer than 1% of the rows, whichever is larger.

Half of the score is the share of category columns with high cardinality. The other half is the
average share of rows in rare levels.

**Too few values: `quality.constant`.** It flags a column when one value, or a gap, fills at least
99% of the rows. Such a column can't help tell one row from another.

Columns that look like IDs are left out of the first check. Nearly every value in them is different,
and that's their job.

## How to read the number

`rare_share: 0.18` means 18% of the rows have a level that the model will seldom see. The usual
fixes are to merge the rare levels into "other", or to group levels by meaning, such as city into
region.

In `top_levels`, labels with fewer than 5 rows appear as `<rare>`. That protects people: a job title
held by one person can identify them.

## Pitfalls

- **A rare flag can be the whole point.** A fraud column that is 99.5% "no" gets flagged as nearly
  constant. Keep it.
- **One column per level gets big fast.** 5,000 postcodes become 5,000 columns, most of them zeros.
- **Numbers can be categories.** A store number of 12 isn't twice store number 6. If Surveyor reads
  such a column as a number, override its type. See [schema inference](schema-inference.md).

## Further reading

- Micci-Barreca (2001), "A preprocessing scheme for high-cardinality categorical attributes in
  classification and prediction problems", *SIGKDD Explorations* 3(1).
- Reference pages: [cardinality](../checks/quality.cardinality.md) and
  [constant columns](../checks/quality.constant.md)
