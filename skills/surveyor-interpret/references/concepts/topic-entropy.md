# Topics and how evenly a corpus covers them

## In one sentence

Topic entropy is a number from 0 to 1 that says how evenly the records of a corpus spread over
its topics: 1 when every topic has the same share, and near 0 when one topic holds almost
everything.

## Analogy

A buffet with ten dishes. If each dish fills a tenth of the table, a guest has a real choice.
If nine tenths of the table is potato salad and the other nine dishes share one corner, the
menu still lists ten dishes, and most plates will be potato salad.

## How Surveyor uses it

`coverage.text_diversity` has to find the topics before it can count them. Nobody labels them.

**Step 1. Points.** Every record becomes a point. See [embeddings](embeddings.md).

**Step 2. Cells.** The k-means method cuts the cloud of points into cells. The number of cells
is the square root of half the number of records, at least 5 and at most 50: 20 cells for 800
records.

**Step 3. Cells that belong together become one topic.** This step matters. K-means always
delivers the number of cells it was asked for, and it cuts any cloud into pieces of similar
size, also a cloud that is one topic. Counting cells would call every corpus diverse. So
Surveyor looks at the centre of each cell, and joins cells whose centres point the same way
(average cosine similarity of at least 0.5). What is left are topics that are really apart.

| Corpus of 2,000 made-up records | Cells | Share of the largest cell | Topics after joining | Score |
|---|---|---|---|---|
| 1 topic | 32 | 6% | 1 | 0.00 |
| 10 topics of equal size | 32 | 6% | 10 | 1.00 |

Before joining, the two corpora look the same: 32 cells, the largest with 6%.

**Step 4. Two numbers.**

- `largest_topic_share`: the share of the records in the biggest topic.
- `topic_entropy`: for each topic take its share p, compute p times the logarithm of 1/p, add
  these up, and divide by the logarithm of the number of topics. Four topics with a quarter
  each give 1. Four topics with shares of 85%, 5%, 5% and 5% give 0.42.

**The score** is 60% from the entropy (1 at 0.85 or more, 0 at 0.50 or less) and 40% from the
largest share (1 at 15% or less, 0 at 50% or more). A corpus with a single topic scores 0.

**What the report shows.** For each topic its share and its top terms: the words that set it
apart from the rest. A word is shown only if it is in at least 5 records, and never if it
contains a digit, so that nothing from a single record leaks into the report.

## How to read the number

- **Many topics, entropy near 1, largest share below 15%:** broad and even.
- **Few topics with an entropy near 1:** even, and narrow. Two topics of 50% each have an
  entropy of 1 and a largest share of 50%, which costs the 40% part of the score.
- **A largest share above 50%:** most of the corpus is about one thing.
- **One topic:** no part of the corpus stands apart from the rest.

Narrow is not wrong. A help desk for one product should have a narrow corpus. The score says
how broad the corpus is, and you decide how broad it should be. The direct test of fit is
[query coverage](query-coverage.md).

## Pitfalls

- **Topics are groups of similar wording.** With the built-in embedder, one subject written in
  two styles or two languages can come out as two topics.
- **Shared templates merge topics.** If every record carries the same long header, all centres
  point the same way and everything becomes one topic. `text.rag_corpus` reports such
  boilerplate.
- **The top terms are a hint, not a label.** Read them as "records in this group tend to use
  these words".
- **The limit of 0.5 for joining cells is a judgment.** It was set on corpora with a known
  number of topics, where cells of one topic had centres at 0.75 and cells of different topics
  at 0.19 to 0.25.

## Further reading

- Shannon (1948), "A mathematical theory of communication", *Bell System Technical Journal*.
- scikit-learn user guide, "K-means":
  <https://scikit-learn.org/stable/modules/clustering.html#k-means>
- Reference page: [spread over topics](../checks/coverage.text_diversity.md)
