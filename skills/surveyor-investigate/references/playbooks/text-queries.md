# Text queries

## When to use

`coverage.text_queries` did not pass. The evidence holds `uncovered_share`, `n_uncovered`,
`uncovered` (each with `index`, `kind`, `text` and `best_similarity`),
`reference_similarity`, `reference_piece_words`, `best_similarity_quantiles`, `embedder`
and, for the task `rag`, `support_depth_quantiles` and `single_source_probes`.

The questions and topics are the person's own input and may be shown. Records are not: put
only record indexes and source names in what you write.

## Questions to answer

1. For each uncovered question: is the subject truly absent, or is it there in other words?
2. Do the uncovered questions share a subject? Then one gap explains them.
3. How far below the reference are they? Just below is a weak signal. Near 0 is a clear one.
4. Are the documents much longer than the questions, so that one document covers many
   subjects?
5. For retrieval: which covered questions rest on a single document?

## Steps

Read the uncovered questions. Set `CHECK = "coverage.text_queries"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

```python
import pandas as pd
gaps = pd.DataFrame(ev["uncovered"]).sort_values("best_similarity")
gaps, ev["reference_similarity"]
```

For each uncovered question, test whether its main words occur in the corpus at all. A
question whose words are absent is a question in other words, or a missing subject.

```python
import re
words = lambda s: set(re.findall(r"[a-z]{4,}", s.lower()))
used = set().union(*(words(r.text) for r in records))
for q in gaps.text:
    w = words(q)
    print(len(w & used), "of", len(w), "words are in the corpus:", q)
```

Ask the person for the corpus's own word for each missing one ("reimbursed" and "refund"),
ask the question again in those words, and see whether it is covered now.

```python
import surveyor
again = surveyor.survey(DATA, task=report["task"]["type"], queries=REWORDED)
e = {r.check_id: r for r in again.results}["coverage.text_queries"].evidence
e["uncovered_share"], [u["text"] for u in e["uncovered"]]
```

Compare the length of the records to the length of the questions.

```python
pd.Series(corpus.tokens()).describe().round(0), ev["reference_piece_words"]
```

Records of thousands of tokens against questions of ten words: survey the corpus cut into
sections or chunks, as the retrieval system will see it.

## What to report

- The uncovered questions with their best similarity and the reference.
- For each, your reading (exploratory): subject absent, subject present in other words, or
  too close to call.
- Which rewordings became covered.
- Whether the records are long compared to the questions.
- For retrieval: how many questions rest on one document.
- That a covered question has a record nearby. It does not mean the record answers it.

## Fix options

- **Add documents or examples** for the subjects that are absent. Name the subjects.
- **Reword the questions** in the vocabulary of the corpus and survey again. Right when the
  subject is there and only the words differ. Note that real users will use their own words
  too.
- **Use a neural embedder** (`[genai] embedder`). Right when users and documents use
  different words for the same thing, which is common.
- **Survey chunks, not whole documents.** Right when documents are long and cover many
  subjects.
- **Collect real questions** from a search log or a help desk. Right when the list was
  written from memory: a longer and truer list makes this check worth more.
- **Add a second source** for questions that rest on one document, when they matter.

## Stop when

Each uncovered question is marked as absent, present in other words, or unclear, and the
person knows which subjects need material. Do not write documents or answers here.
