---
proposal: 0051
title: The text checks, measured on corpora with known answers
affects: [SPEC-06@1.1.0, sections 4.1 to 4.6 and 6]
status: Proposed
date: 2026-12-27
---
## Problem

I built Phase 6 and ran each check on corpora where the right answer is known: made-up
corpora with a set number of topics and planted flaws, the concept pages of this repository,
and Dolly 15k (15,011 instruction and response pairs written by people). Three rules of the
spec gave wrong answers, one gives a weak answer on short records, and several details were
left open. This proposal lists each one with its numbers and says what the build does now.
Points 1 to 6 and 8 are built. Point 7 is not: it would change a default of the spec, so it
waits for the owner.

### 1. The checks for tables misread a text survey

A text survey has no table, and the runner still gave the table checks the list of records
(kind, source, other fields). On a clean corpus of 600 pairs `quality.duplicates` reported
99.5% duplicate rows and `quality.constant` 2 of 3 columns constant. On a folder of mixed
documents `quality.missing` failed at 0.37 and `coverage.categorical` warned at 0.70.

**Built:** in a survey of text, every check whose `requires` lacks `"text"` is skipped with
the reason "reads rows of a table, and this survey is of text". The quality category then has
no scored check and is left out of the overall score, as SPEC-00 does for any category
without a scored check. The text and coverage categories keep their ratio of 0.70 to 0.20
(0.60 to 0.30 for retrieval).

### 2. Topic count: k-means cells cannot tell 1 topic from 10

Section 4.5 computes the entropy of k-means cells with `k = clip(round(sqrt(n/2)), 5, 50)`.
K-means always delivers k cells of similar size, whatever the corpus holds. On 2,000 made-up
records:

| True topics | Cells | Entropy of the cells | Largest cell | Score by the spec |
|---|---|---|---|---|
| 1 | 32 | 0.99 | 5% | 1.00 |
| 3 | 32 | 0.97 | 8% | 1.00 |
| 10 | 32 | 0.98 | 6% | 1.00 |
| 10, with 89% of the records in one | 32 | 0.95 | 7% | 1.00 |

The centres of the cells do tell: their median cosine similarity is 0.75 for one topic and
0.19 for ten.

**Built:** cells whose centres have an average-linkage cosine similarity of 0.5 or more are
joined into one topic. Entropy is taken over the joined topics and divided by the logarithm of
their number. A single topic scores 0. The anchors of the spec are unchanged.

| Corpus | Topics found | Score |
|---|---|---|
| 1 made-up topic | 1 | 0.00 |
| 3 made-up topics | 3 | 0.79 (the largest holds a third) |
| 10 made-up topics | 10 | 1.00 |
| 6-topic document corpus | 6 | 0.98 |

### 3. Topics by grammar and not by subject

On Dolly the spec's TF-IDF grouped the records by the form of the question. The largest topic
held 39% with the top terms "to, you, can, your, be", the next ones were "what is, is the" and
"list of, give me". The score was 0.56 for a set that is known for its breadth.

**Built:** the TF-IDF step drops the common English words (the stop word list of
scikit-learn). On Dolly the topics are now subjects (sports leagues; film, band, album;
countries and continents; energy, solar, universe), the largest holds 15%, and the score is
1.00. The made-up corpora give the same topic counts as before. A corpus in another language
keeps all its words, as before.

### 4. Query coverage: the reference of the spec loses real questions

Section 4.5 calls a question uncovered when its best similarity is below the 10th percentile
of each record's similarity to its nearest other record. Records are long and questions are
short, so the two are not comparable. On 2,000 made-up pairs the spec's reference was 0.66,
and 7 of 8 questions on covered topics fell below it.

A second fault: the LSA embedder ignores words it has never seen, so "how do I bake sourdough
bread at home" was judged on "how do I at home" alone. Without a correction, 0 of 12 off-topic
questions were caught on the concept pages.

**Built:**

- The reference is the 10th percentile of the best similarity, to another record, of a run of
  words cut from each sampled record. The run is as long as the median question (4 to 20
  words).
- The similarity of a question is multiplied by the share of its words, weighted by rarity
  and without the common English words, that the corpus uses at all.

| Corpus | Rule | Reference | On-topic questions lost | Off-topic questions caught |
|---|---|---|---|---|
| 2,000 made-up pairs, 10 topics | built | 0.46 | 0 of 10 | 8 of 8 |
| 48 concept pages | spec, with the word correction | 0.24 | 0 of 12 | 5 of 12 |
| 48 concept pages | built | 0.32 | 0 of 12 | 6 of 12 |
| 362 paragraphs of those pages | spec, with the word correction | 0.25 | 0 of 12 | 5 of 12 |
| 362 paragraphs of those pages | built | 0.35 | 1 of 12 | 7 of 12 |

**Not solved.** With the built-in embedder the check catches about half of the off-topic
questions on a small real corpus, and it can't catch a question made of everyday words. On
made-up documents with a tiny vocabulary, natural questions lose similarity for filler words
such as "relate" that the documents never use (5 of 10 lost). The concept page says so, and
the advice of the check names the neural embedder as the remedy.

### 5. Near copies in the test helper

`with_near_dups(share, edit_rate=0.05)` in section 7 has to produce copies that the check can
find within ±0.05. Changing 5% of the words one by one breaks a quarter of all five-word
runs: the Jaccard similarity falls to about 0.63, below the 0.8 of the spec, and none is
found.

**Built:** `edit_rate` is the share of words changed as one run of neighbouring words, which
is what an edited sentence looks like. Planted 20%, measured 19%.

### 6. Smaller points, all built

- **Report schema.** The spec says 1.4. Phase 5 took 1.5, so this is 1.6. `dataset.text_stats`
  is new.
- **Task fields.** `TaskSpec` gains `prompt` and `response`. Neither text task has a required
  field, because a folder needs none.
- **`--text-field`** is an alias of the existing `--text`.
- **A passage next to the instruction.** When the prompt field is found by its name and a
  field `context` or `input` exists, the passage is joined to the prompt, because the prompt
  is everything the model is given. One instruction ("Summarise the passage") over different
  passages is then no longer counted as a prompt with answers that disagree (150 before, 131
  after, and the rest are open requests such as "give me a list of" with many good answers).
  A side effect: two questions about one passage now count as near copies (14 before, 218
  after, 1.5% of Dolly).
- **Conflicting prompts** are found by MinHash agreement below 0.5 between the responses of
  records with the same prompt.
- **Tokens.** `tiktoken` is used only when its vocabulary is on the machine, so that no check
  downloads anything (R-06.1). Otherwise the count is an estimate and the report says so.
- **Detectors.** A long random token needs a digit, a small and a capital letter and few of
  `/ _ -`. A card number needs three or more distinct digits, so that 4111 1111 1111 1111 in
  a manual is not counted. An IBAN has to pass the mod-97 test. Calibration found one bug: a
  key made of capitals only, in a text without any digit, was skipped by a shortcut. Fixed,
  with a test.
- **Presidio** runs only when a spaCy model is installed, on the first 2,000 records, and
  gives counts that are not scored.
- **Files.** Hidden files are not counted. A PDF without the extra `genai` is counted as not
  read with the reason `missing_extra`. Slides and workbooks are not judged for "stops
  mid-sentence", like code.
- **Dolly is fetched as one file** with a pinned SHA-256, not through the `datasets` library.
  This avoids a large dependency for one benchmark entry.
- **One more cache key,** `TEXT_SIGNATURES`, for the MinHash signatures that three checks
  share.
- **Faulty BLAS.** The two checks that use the embedder are in the list of checks whose
  confidence is capped at 0.5 on a machine with the faulty maths library (ADR-0021).
- **`surveyor.text.read_corpus`** is public. The playbooks use it to read records the way a
  survey does.

### 7. Near copies of short records are undercounted (not built)

Section 4.4 sets five-word runs and a Jaccard limit of 0.8. In a text of 30 words, one changed
passage of 2 words breaks 6 of 26 runs, and the similarity is 0.62. I planted 20% near copies
(one changed passage, 5% of the words) in Dolly, where a third of the records have fewer than
50 words. Clean Dolly has copies of its own, mostly records that ask different questions
about one passage, so a perfect count on the planted set would be near 21.6%.

| Limit | Counted in clean Dolly | Counted with 20% planted | Planted copies found, 20 to 50 words | 50 to 100 words | over 100 words |
|---|---|---|---|---|---|
| 0.8 (spec) | 1.6% | 16.0% | 26% | 65% | 99% |
| 0.7 | 2.2% | 19.7% | 66% | 100% | 100% |
| 0.6 | 2.8% | 21.4% | 94% | 100% | 100% |
| 0.5 | 3.2% | 22.0% | 99% | 100% | 100% |

(Records under 20 words are found at 91% to 95% at every limit, because a copy of so short a
record often comes out word for word the same.)

For documents of some hundred words the spec's limit works. For fine-tuning pairs of 20 to 50
words it finds a quarter of the copies. A lower limit also counts more pairs that only share
a passage: 2.8% of clean Dolly at 0.6, against 1.6%.

## Proposed change

1. Adopt points 1 to 6 as built, and write them into sections 4.1 to 4.6 of SPEC-06.
2. For point 7, choose one:
   - **A. Lower the default `near_dup_jaccard` to 0.6.** Counts 21.4% where 21.6% is right,
     at the price of 2.8% instead of 1.6% counted in the clean set. One number, easy to
     explain. Recommended.
   - **B. Keep 0.8.** The check stays as the spec has it and says in its page that it
     undercounts copies of short records.
   - **C. Make the limit depend on length:** 0.6 below 100 words and 0.8 above. Best numbers,
     and one more rule to explain.
3. Bump SPEC-06 to 1.2.0.

## Alternatives considered

- **Count topics with a model that chooses k itself** (HDBSCAN, or BIC over Gaussian
  mixtures). Both need a density scale that differs from corpus to corpus, and HDBSCAN would
  be a new dependency. Joining k-means cells needs one number, 0.5, which sat far from both
  groups on every corpus tried (0.75 against 0.19 to 0.28).
- **Skip the table checks by listing tasks in `applies_to`.** That would drop them for the
  task `any` as well, or need every table check edited. One rule in the runner does it.
- **Use the neural embedder by default** for query coverage. It would catch questions in
  other words, and it needs a download of some hundred megabytes, which R-06.1 forbids
  without the user's own setting.
- **Characters instead of words for near copies** (runs of 20 characters). More even over
  lengths, and a change to section 4.4 that I did not measure enough to propose.

## Impact

- **Code:** built on the branch `phase-6-genai`, except point 7 (one default in
  `GenaiConfig`, one line in the check page, one benchmark expectation).
- **Tests:** 89 tests in `tests/unit/test_text.py` and `tests/unit/test_text_checks.py`, and
  12 benchmark entries for Phase 6.
- **Reports:** none exist for the text tasks before 0.5.0, so no score changes.
- **Versions:** SPEC-06 1.1.0 to 1.2.0 when accepted. Report schema 1.6. Package 0.5.0.
