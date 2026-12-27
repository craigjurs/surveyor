# Latent semantic analysis (LSA)

## In one sentence

LSA places each text by the words it uses, weighs rare words more than common ones, and then
squeezes thousands of word counts into a few hundred numbers that keep what distinguishes one
text from another.

## Analogy

Describing a meal. You could list all 300 ingredients in the kitchen with the grams used of
each. Or you could say "mostly Italian, a little spicy, no meat". The second description has
three numbers instead of 300 and loses almost nothing that matters. LSA finds those few
directions for text: the combinations of words that tend to show up together.

## How Surveyor uses it

LSA is the built-in [embedder](embeddings.md). It runs in three steps.

**Step 1. Count words and word pairs.** "The refund was late" gives the words `refund` and
`late` and the pair `refund late`, once the common words are set aside. A word or pair has to
appear in at least 2 records to count, and one that appears in more than 95% of the records is
dropped because it tells nothing apart. Common English words such as "the", "is" and "what"
are dropped too. With them, records group by their grammar (all the "what is" questions
together) and not by their subject. At most 50,000 words and pairs are kept.

**Step 2. Weigh them (TF-IDF).** A word counts more when it is frequent in this record (term
frequency, TF) and less when it is in most records (inverse document frequency, IDF). In a
corpus about customer service, "the" is in every record and weighs almost nothing. "Customs"
is in 3% of them and weighs a lot. Surveyor uses the logarithm of the count, so a word used 10
times counts about 3 times as much as a word used once, not 10 times.

**Step 3. Squeeze (truncated SVD).** The table of weights has one column for each word: up to
50,000. Singular value decomposition finds the 256 directions along which the records differ
most, and each record is written as 256 numbers along these directions. Words that appear in
the same records, such as "parcel", "courier" and "tracking", end up along the same direction.
See [PCA and SVD](pca-and-svd.md) for how this works.

Then every record is scaled to length 1.

When the corpus has more than 50,000 records, the three steps are learned from 50,000 of them
drawn at random, and applied to all.

## How to read the number

You don't read LSA coordinates one by one. What you read is the similarity of two texts, see
[embeddings](embeddings.md), and the top terms of a topic in `coverage.text_diversity`, which
are the words with the highest average weight in that topic compared to the whole corpus.

## Pitfalls

- **No synonyms.** LSA knows that "parcel" and "courier" belong together only if your corpus
  uses them together. It has never seen a text besides yours. A word your corpus never uses
  has no place at all.
- **Word order is mostly lost.** "The dog bit the man" and "the man bit the dog" are the same
  point, apart from the word pairs.
- **Tiny corpora.** With a handful of records there is little to learn from. Below 10 records
  the topic check is skipped.
- **Templates dominate.** Text that repeats in every record is removed in step 1 only when it
  is in more than 95% of them. A header on 60% of the records becomes a "topic".

## Further reading

- Deerwester, Dumais, Furnas, Landauer and Harshman (1990), "Indexing by latent semantic
  analysis", *Journal of the American Society for Information Science*.
- Manning, Raghavan and Schütze, *Introduction to Information Retrieval*, chapter 18:
  <https://nlp.stanford.edu/IR-book/html/htmledition/latent-semantic-indexing-1.html>
- scikit-learn user guide, "Truncated singular value decomposition and latent semantic
  analysis": <https://scikit-learn.org/stable/modules/decomposition.html#lsa>
