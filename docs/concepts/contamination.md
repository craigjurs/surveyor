# Contamination: test questions that are in the training data

## In one sentence

A test set is contaminated when some of its records, or near copies of them, are also in the
data the model learns from, so that a good test result shows memory and not ability.

## Analogy

An exam where a tenth of the questions were handed out as homework the week before, with the
answers. The class average goes up. Nobody has learned more.

## How Surveyor uses it

`text.contamination` runs when you pass a test set with `eval_data` (`--eval` on the command
line). Without one it is skipped.

1. Each test record and each corpus record is tidied (lower case, no punctuation, single
   spaces) and gets a hash and a [MinHash fingerprint](minhash-lsh.md).
2. A test record is an **exact** match when its hash is in the corpus.
3. It is a **near** match when its fingerprint agrees with that of a corpus record in at least
   80% of positions (`near_dup_jaccard`).
4. `contaminated_share` is the share of test records with either kind of match.

**The score** falls from 1 at no contamination to 0 at 5%. Above 5% the check fails. This is
strict on purpose. The check does not block, because the corpus may still be good to train
on. What is no longer good is the test.

Example: 600 training pairs and a test set of 200, of which 10 were copied from the training
pairs. The check reports 10 exact matches, a share of 5%, and the numbers of the 10 test
records.

For a retrieval corpus the reading is different. A test question whose answer document is in
the corpus is what you want. What the check finds there is test *text* that sits in the corpus
word for word, for example a set of model answers that someone filed with the documents.

## How to read the number

- **`contaminated_share` of 0:** no test record has a copy or near copy in the corpus.
- **A fraction of a percent:** often common short records ("Thank you.") that are in both by
  nature. Look at `eval_indexes`.
- **Several percent or more:** the split was made after copies were made, or not made by the
  right unit. Remove the matches from the training data, or build a new test set.
- **`n_exact` and `n_near`:** exact matches point to a split error. Near matches point to
  templates or to records that were edited after they were copied.

## Pitfalls

- **Paraphrases pass.** The check finds shared wording. The same question in other words is
  not found, and a model may still have learned its answer.
- **The base model is out of reach.** If your test set was published, the model you fine-tune
  may have read it before you started. No check on your files can see that.
- **Split by the right unit.** If one customer wrote 40 tickets, a split by ticket puts the
  same customer on both sides. Split by customer, by document or by date.
- **A clean result is about wording only.** It does not say the test set is a fair sample of
  what the model will meet.

## Further reading

- Magar and Schwartz (2022), "Data Contamination: From Memorization to Exploitation":
  <https://arxiv.org/abs/2203.08242>
- Kapoor and Narayanan (2023), "Leakage and the reproducibility crisis in
  machine-learning-based science", *Patterns*: <https://doi.org/10.1016/j.patter.2023.100804>
- Here: [leakage](leakage.md), the same problem for tables.
- Reference page: [test records found in the training data](../checks/text.contamination.md)
