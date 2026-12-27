# Query coverage: can the corpus answer what people will ask?

## In one sentence

Query coverage takes the questions and topics you expect, looks for the nearest record in the
corpus for each one, and reports the share that has nothing close enough.

## Analogy

Stocking a shop before it opens. You have a list of what customers asked for at the old
branch. Before the first day you walk the shelves with the list and tick off what you find.
Every line without a tick is a customer who leaves with nothing, and you would like to know
that today and not from the complaints.

## How Surveyor uses it

`coverage.text_queries` runs when you give it something to look for:

- `queries`: example questions, one per line in a text file, or a list.
- `topics`: subjects the corpus should cover, in the same form.

Without either, the check is skipped. It can't guess what your users will ask.

**Step 1. Points.** The corpus and the questions are turned into points by the same
[embedder](embeddings.md).

**Step 2. The nearest record.** For each question, find the record with the highest
similarity. Call it the best similarity of the question.

**Step 3. How close is close enough?** There is no number that is right for every corpus and
every embedder. So Surveyor measures it on the corpus itself. It cuts a run of words out of
each of up to 5,000 records, as long as your questions are (between 4 and 20 words), and
treats each piece as a question. Each piece is about something the corpus covers, by
construction. For each, Surveyor notes the best similarity to any *other* record. The
**reference similarity** is the value that 90% of these pieces reach. A question of yours that
scores below it is further from the corpus than nine in ten pieces of the corpus itself are,
and counts as **uncovered**.

**Step 4. Words the corpus has never seen.** The built-in embedder ignores words it doesn't
know. "How do I bake sourdough bread at home" would be judged on "how do I ... at home" alone.
So the similarity of a question is multiplied by the share of its words (weighted by rarity,
ignoring function words such as "how" and "the") that occur in the corpus at all.

**The score** is 1 when at most 5% of the questions and topics are uncovered, and 0 at 40%.

For a retrieval corpus the check also counts, for each question, how many records are above
the reference: the **support depth**. A question with one supporting record depends on that
one document being right.

Measured on corpora where the answer is known:

| Corpus | Reference | Questions on a covered subject lost | Questions on an absent subject caught |
|---|---|---|---|
| 2,000 made-up pairs on 10 subjects | 0.46 | 0 of 10 | 8 of 8 |
| 48 concept pages of this folder | 0.32 | 0 of 12 | 6 of 12 |
| The same pages cut into 362 paragraphs | 0.35 | 1 of 12 | 7 of 12 |

(The pages are those on tables and time series. The pages on text quote the test questions,
so they were left out.)

The check is cautious by design: it rarely calls a covered question uncovered, and with the
built-in embedder it misses about half of the uncovered ones in a small corpus. Two of the
twelve absent questions were made of everyday words that the pages also use ("what is the
meaning of the result in this case"), and no method that matches words can catch those. Read
a low `uncovered_share` as "no gap was found", not as "there is no gap".

## How to read the number

- **`uncovered_share`:** the share of your questions and topics with no record close enough.
- **`uncovered`:** the list, each with its number in your file, its best similarity and its
  text. This is your own input, so it is shown. Text from records is never shown.
- **`reference_similarity`:** the bar. Compare the best similarity of a question to it.
- **`support_depth_quantiles`** (retrieval): how many records back a question. A median of 1
  or 2 means thin support.

## Pitfalls

- **Close is not correct.** A record near the question may still not answer it, or answer it
  wrongly. The check tells you where the corpus is silent. It can't tell you where it is
  right.
- **Other words, same meaning.** With the built-in embedder, "How might bills get
  reimbursed?" is far from every page about invoices and refunds. Write the questions the way
  your users and your documents write, or set a neural embedder.
- **Long documents, short questions.** A 30-page document about ten subjects is one point in
  the middle of them, and a question on one subject is far from it. Survey the corpus cut the
  way you will index it: one record for each section or chunk. See
  [chunking](rag-chunking.md).
- **Your list is the limit.** The check knows only the questions you gave it. Twenty
  questions written in an afternoon say less than 500 from a search log.
- **Templates raise the bar.** If every record shares a long template, every piece finds a
  near twin, the reference rises, and real questions fall below it.

## Further reading

- Manning, Raghavan and Schütze, *Introduction to Information Retrieval*, chapter 8,
  "Evaluation in information retrieval":
  <https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-in-information-retrieval-1.html>
- Thakur and others (2021), "BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of
  Information Retrieval Models": <https://arxiv.org/abs/2104.08663>
- Reference page: [coverage of the questions you expect](../checks/coverage.text_queries.md)
