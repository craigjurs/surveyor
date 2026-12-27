# MinHash and near copies

## In one sentence

MinHash gives every text a short fingerprint of 128 numbers such that two texts that share
most of their wording share most of their fingerprint, which makes it possible to find near
copies among a million records without comparing every pair.

## Analogy

Two people each own a few thousand books, and you want to know how much their libraries
overlap without listing them all. Ask each one: "of all your books, which title comes first in
the alphabet?" If the libraries are nearly the same, they will often give the same answer. Now
ask the same question in 128 different made-up alphabets. The share of questions on which they
agree is close to the share of books they have in common.

## How Surveyor uses it

**What counts as the same.** Each text is put in lower case, punctuation is removed and spaces
are tidied. Then it is cut into **shingles**: every run of 5 words in a row. "the parcel was
left at the depot" gives "the parcel was left at", "parcel was left at the" and "was left at
the depot". Two texts are alike when they share most of their shingles. The share is the
**Jaccard similarity**: shingles in both, divided by shingles in either.

**The fingerprint.** Each shingle is turned into a number by a fixed hash function (BLAKE2b,
so that the number is the same on every machine and in every run). For each of 128 different
ways to scramble these numbers, the smallest result is kept. Those 128 smallest values are the
fingerprint. The share of positions in which two fingerprints agree estimates the Jaccard
similarity, within about 0.04.

**Finding candidates without comparing everything (LSH).** The 128 numbers are cut into 32
bands of 4. Two records are compared only if at least one band is identical. Near copies
almost always share a band. Unrelated texts almost never do. This is called locality-sensitive
hashing.

**Deciding.** Candidates whose fingerprints agree in at least 80% of positions
(`near_dup_jaccard = 0.8`) are joined into a group. A group is one text and its copies.

Three checks use this:

- `text.duplicates` counts exact copies (same text after tidying) and near copies, and for
  fine-tuning pairs it finds one prompt with answers that disagree.
- `text.rag_corpus` reports groups of near-copy documents as possible versions of one
  document.
- `text.contamination` compares your test set against the corpus. See
  [contamination](contamination.md).

Planted example: 600 records, 120 of them replaced by copies of other records with 5% of the
words rewritten in one passage. The check found 19% near copies where 20% were planted.

## How to read the number

- **`exact_share`:** records that repeat an earlier one word for word.
- **`near_share`:** records that are a near copy of an earlier one and not an exact one.
- **Together below 1%:** normal. **Above 15%:** the score is 0. A corpus with 15% copies holds
  less than its size suggests.
- **`largest_groups`:** sizes and record numbers. One group of 500 is usually a template or an
  export error. Many groups of 2 are usually records entered twice.

## Pitfalls

- **Short texts.** A text of fewer than 5 words has one shingle, itself. "Yes." and "yes"
  count as copies, and that is all the check can say about them.
- **Small edits everywhere are not a near copy.** Changing every 20th word breaks a quarter of
  all 5-word runs, and the Jaccard similarity falls to about 0.6. The check finds copies with
  a passage changed, not paraphrases. For paraphrases you need an
  [embedding](embeddings.md).
- **Copies are not always wrong.** A thousand customers may really have written "Thank you".
  The check counts, and you decide.
- **Templates.** Records that share a long template and differ in a few fields are near copies
  by this measure. That is often worth knowing.

## Further reading

- Broder (1997), "On the resemblance and containment of documents", *Proceedings of
  Compression and Complexity of Sequences*.
- Leskovec, Rajaraman and Ullman, *Mining of Massive Datasets*, chapter 3, "Finding similar
  items": <http://www.mmds.org/>
- Reference page: [copies and near copies](../checks/text.duplicates.md)
