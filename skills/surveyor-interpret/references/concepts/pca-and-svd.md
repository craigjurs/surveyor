# PCA and the singular value decomposition

## In one sentence

Principal component analysis (PCA) finds the directions along which a table of numbers varies
most, and says how much of the total variation each direction holds.

## Analogy

A cloud of midges over a pond. From most sides it looks like a blob. From one side you see that
it is a flat disc: two directions hold nearly all of its shape, and the third hardly matters.

## How Surveyor uses it

The information checks put all usable feature columns into one matrix, with every column on the
same scale (see [FAMD](famd.md)). The singular value decomposition (SVD) of that matrix gives its
singular values `s_1 >= s_2 >= ...`. Each direction has an eigenvalue `λ_i = s_i² / (n − 1)`, the
variance of the data along it. The share of one direction is `λ_i` over the sum of all of them.

- `info.spectrum` reports these shares, the number of directions needed for 90% of the variance
  (`k90`), and two summaries of how many directions matter (see
  [effective rank](effective-rank.md)).
- `info.noise_floor` asks which of the directions stand above what noise alone gives (see
  [parallel analysis](parallel-analysis.md)).
- `info.conditioning` uses the largest and the smallest singular value of the numeric columns
  (see [condition number and VIF](condition-number-and-vif.md)).

Up to 2,000 columns or rows, the decomposition is exact. Beyond that, a randomized method finds
the 200 largest directions, and the report says so in `truncated_to`.

## How to read the number

- **A few large shares, then a long flat tail:** the columns share a few underlying ideas.
- **All shares about equal:** every column brings something of its own.
- **`k90` far below the number of columns:** most columns could be rebuilt from a few.

## Pitfalls

- **It sees straight lines only.** Points on a circle fill two directions equally, though one
  number, the angle, describes them. `info.redundancy` uses a measure without that limit.
- **Scale decides everything.** Without standardising, the column with the largest numbers
  would be the first direction. Surveyor always standardises.
- **A direction is a mixture of columns.** It rarely has a meaning of its own.

## Further reading

- Jolliffe and Cadima (2016), "Principal component analysis: a review and recent developments",
  *Philosophical Transactions of the Royal Society A* 374.
- Reference pages: [spectrum](../checks/info.spectrum.md),
  [noise floor](../checks/info.noise_floor.md)
