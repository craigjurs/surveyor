# Duplicates

## In one sentence

A copied row adds weight without adding information.

## Analogy

Ten people tell you the same rumour. If they all heard it from one person, you have one source, and
you feel ten times as sure as you should.

## How Surveyor uses it

`quality.duplicates` counts the rows that equal an earlier row in every column. That number is
`exact_rate`. A row that differs from every other row in even one column, such as an ID or a
load time, isn't a duplicate.

At 1% or less the score is 1, and at 20% or more it's 0.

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
- **A table with a row ID never has duplicates.** If each row has its own ID, no two rows are
  equal, and the check reports none. A record that was loaded twice under two IDs isn't found. To
  look for those, drop the ID column and survey again.
- **Near-copies aren't found.** "12 High St" and "12 High Street" are different text. Near-duplicate
  text arrives in a later phase.
- **Removing copies can change the meaning.** In a table of events, deleting repeats deletes
  events.

## Further reading

- Lee et al. (2022), "Deduplicating Training Data Makes Language Models Better", ACL.
- [Reference page for the check](../checks/quality.duplicates.md)
