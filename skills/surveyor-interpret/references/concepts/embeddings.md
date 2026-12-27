# Embeddings: text as points

## In one sentence

An embedding turns a text into a list of numbers, a point in space, so that two texts about the
same thing land close together and a computer can measure how alike they are.

## Analogy

A librarian who shelves every book by subject. You don't need to read two books to guess that
they are related: you look at how far apart they stand. The shelf position is the embedding.
A good librarian puts a book on sailing next to one on navigation even when the titles share
no word. A librarian who only reads titles puts them together only when the titles match.

## How Surveyor uses it

Three checks need to know how alike two texts are:

- `coverage.text_diversity` groups the records of a corpus into topics.
- `coverage.text_queries` looks for the record nearest to each question you expect.
- `text.rag_corpus` and `text.duplicates` use a different tool for near copies,
  [MinHash](minhash-lsh.md), because "almost the same words" is not the same question as
  "about the same thing".

Each record becomes a point with up to 256 coordinates. Every point is scaled to length 1, so
that a long text and a short text on the same subject land in the same place. The closeness of
two points is their **cosine similarity**: 1 when they point the same way, 0 when they have
nothing in common.

Surveyor has two librarians, set with `[genai] embedder`:

| Embedder | Reads | Needs | When to use |
|---|---|---|---|
| `lsa` (default) | Words and word pairs. See [LSA](lsa.md) | Nothing beyond scikit-learn. No download. | Always works. Same result on every machine. |
| `sentence-transformers:<model>` | Meaning, learned from a large body of text | The extra `genai`, and a model of some hundred megabytes | When your questions use other words than your documents do |

No check ever downloads anything by itself. Naming a model in the configuration is your yes to
a download, when that model is not on the machine yet.

An example with the built-in embedder, on 48 concept pages of this folder (those on tables
and time series):

| Question | Similarity to the nearest page |
|---|---|
| Twelve questions on subjects the pages cover, such as "how many clusters does the gap statistic find" | 0.56 to 0.93 |
| "how do I bake sourdough bread at home" | 0.00 |
| "visa requirements for travelling to Japan" | 0.00 |
| Ten other questions on subjects the pages don't cover, such as "symptoms of the common cold" | 0.00 to 0.56: words such as "common" are in the pages, in another sense |

## How to read the number

- **Cosine similarity near 1:** the two texts use the same vocabulary in the same proportions.
- **Around 0.3 to 0.6:** they share a subject.
- **Near 0:** nothing in common that this embedder can see.
- The numbers of two embedders can't be compared. 0.4 from `lsa` and 0.4 from a neural model
  mean different things. Surveyor therefore never uses a fixed limit: it measures what "close"
  means inside your corpus first. See [query coverage](query-coverage.md).

## Pitfalls

- **The built-in embedder matches words, not meaning.** "How might bills get reimbursed?" is
  far from a page on invoices and refunds, because no word matches. Ask in the words of the
  corpus, or use a neural embedder.
- **Shared boilerplate pulls everything together.** If every record starts with the same
  template, all points sit in one corner and topics are hard to tell apart.
- **Other languages.** The built-in embedder works on any language written with spaces between
  words. A corpus in several languages splits by language first, and by subject second.
- **An embedding is not understanding.** It says two texts are alike. It does not say either
  one is right.

## Further reading

- Manning, Raghavan and Schütze, *Introduction to Information Retrieval*, chapter 6, "Scoring,
  term weighting and the vector space model":
  <https://nlp.stanford.edu/IR-book/html/htmledition/scoring-term-weighting-and-the-vector-space-model-1.html>
- Reimers and Gurevych (2019), "Sentence-BERT: Sentence Embeddings using Siamese
  BERT-Networks": <https://arxiv.org/abs/1908.10084>
- Reference pages: [spread over topics](../checks/coverage.text_diversity.md),
  [coverage of the questions you expect](../checks/coverage.text_queries.md)
