# Duplicates

## In one sentence

A copied row adds weight without adding information.

## Analogy

Ten people tell you the same rumour. If they all heard it from one person, you have one source, and
you feel ten times as sure as you should.

## How Surveyor uses it

`quality.duplicates` counts the rows that repeat an earlier row, in two ways:

- `exact_rate` compares every column.
- `hidden_rate` leaves out the ID columns and the time column. It finds a record that was loaded
  twice and got a new ID each time.

The score uses the larger of the two. At 1% or less it's 1, and at 20% or more it's 0.

Duplicates do the most harm when you split the data. If one copy goes to the training set and its
twin goes to the test set, the model is tested on something it has memorised, and the test score
comes out too high.

## How to read the number

A rate of 0.05 means 5 rows in 100 repeat an earlier one. The first copy isn't counted: three
identical rows count as two duplicates.

Look at `n_duplicate_groups` and `largest_group` together. 500 duplicates in 500 groups looks like
a file that was partly loaded twice. 500 duplicates in one group looks like a default record, or a
blank form.

## Pitfalls

- **Some repeats are real.** Two people can buy the same coffee at the same price. With few columns
  and few distinct values, repeats are expected. Iris has one, and it may well be two flowers.
- **Near-copies aren't found.** "12 High St" and "12 High Street" are different text. Near-duplicate
  text arrives in a later phase.
- **Removing copies can change the meaning.** In a table of events, deleting repeats deletes
  events.

## Further reading

- Lee et al. (2022), "Deduplicating Training Data Makes Language Models Better", ACL.
- [Reference page for the check](../checks/quality.duplicates.md)
