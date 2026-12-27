# Text contamination

## When to use

`text.contamination` did not pass. The evidence holds `contaminated_share`,
`n_contaminated`, `n_exact`, `n_near`, `n_eval_records`, `near_dup_jaccard` and
`eval_indexes` (record indexes in the test set, not in the corpus).

Put only counts and record indexes in what you write. Never quote a record.

## Questions to answer

1. Are the matches exact or near? Exact points to a split made after copying. Near points to
   templates or edited copies.
2. Are the matches short common records ("Thank you.") that are in both by nature?
3. How was the split made: at random by record, by customer, by document, by date?
4. Do the training records share authors, documents or threads with the test records, beyond
   the copies?
5. Was a result already reported on this test set?

## Steps

Read the counts. Set `CHECK = "text.contamination"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

Load the test set the same way.

```python
test = read_corpus(EVAL, report["task"]["type"]).records
hit = [test[i] for i in ev["eval_indexes"]]
ev["n_exact"], ev["n_near"], ev["n_eval_records"]
```

See how long the matched test records are. Very short ones are often harmless.

```python
import pandas as pd
pd.Series([len(r.text.split()) for r in hit]).describe().round(0)
```

Find the corpus record that each matched test record equals, to see where the copies sit.

```python
import re
tidy = lambda s: re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", s.lower())).strip()
place = {tidy(r.text): r.index for r in records}
pairs = [(t.index, place.get(tidy(t.text))) for t in hit]
pairs[:15]  # (index in the test set, index in the corpus or None for a near match)
```

Corpus indexes in one block mean a whole file was put on both sides. Scattered indexes mean a
random split after duplication.

If the records have a field for the author, the document or the thread, count how many values
are on both sides.

```python
field = GROUP_FIELD  # such as "customer_id", or skip this step
both = {r.metadata.get(field) for r in records} & {r.metadata.get(field) for r in test}
len(both - {None})
```

## What to report

- The share of test records with a match, split into exact and near.
- How long the matched records are, and whether they are common short texts.
- Where the copies sit in the corpus: one block or scattered.
- How the split was made, from the person, and how many authors or documents are on both
  sides if a field for that exists.
- Your reading (exploratory): harmless overlap, a split after duplication, a split by the
  wrong unit, or a test file that was added to the training data.
- That any result measured on this test set so far is too good by an unknown amount.

## Fix options

- **Remove the matches from the training data.** Right when the test set is fixed, for
  example a public benchmark. Remove near matches too.
- **Build a new split** after removing duplicates, by the right unit: customer, document,
  thread, or date. Right when you control both sides. Run `text.duplicates` first and keep
  each group on one side.
- **Remove the matches from the test set.** Right when the matches are short common texts.
  Say how many records the test set has left.
- **Measure again** and replace earlier results. A result from a contaminated test should
  not be compared to the new one.
- **Leave it**, for retrieval, when the "test set" is a list of questions and the matches are
  documents that should be found. Then this check does not apply as it does for fine-tuning.

## Stop when

You can say how the copies got on both sides and which side to clean. Do not split or
retrain here.
