# Text topics

## When to use

`coverage.text_diversity` did not pass, or the person asks what the corpus is about. The
evidence holds `n_topics`, `n_cells`, `topic_entropy`, `largest_topic_share`, `topics` (each
with `topic`, `share` and `top_terms`), `outlier_indexes` and `embedder`.

Put only counts, shares, top terms and record indexes in what you write. Never quote a record.

## Questions to answer

1. Is the corpus meant to be narrow? A narrow corpus for a narrow job is fine.
2. What is the largest topic, in the person's words, and is its size intended?
3. Which subjects that the person expects are missing or small?
4. Are the topics real subjects, or artefacts: a template, a language, a file type?
5. What are the records that fit no topic?

## Steps

Read the topics. Set `CHECK = "coverage.text_diversity"`.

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
pd.DataFrame(ev["topics"]).assign(top_terms=lambda t: t.top_terms.str.join(", "))
```

Ask the person to name each topic from its terms, and to list the subjects they expected.
This is the step that turns groups of words into something to act on.

Test whether the topics follow the source or the file type and not the subject.

```python
kinds = pd.Series([(r.source or "no source").rsplit(".", 1)[-1] for r in records]).value_counts()
folders = pd.Series([(r.source or "no source").rsplit("/", 1)[0] for r in records]).value_counts()
kinds.head(8), folders.head(8)
```

If one folder or one file type has about the share of the largest topic, the topic may be that
folder. Test it: survey the corpus without that folder and see whether the topic goes.

Test whether a template makes the topics. The retrieval check reports repeated lines.

```python
rag = {r["check_id"]: r["evidence"] for r in report["results"]}.get("text.rag_corpus", {})
rag.get("boilerplate_share"), rag.get("n_boilerplate_lines")
```

Check the expected subjects directly, with the person's list.

```python
import surveyor
again = surveyor.survey(DATA, task=report["task"]["type"], topics=EXPECTED_SUBJECTS)
found = {r.check_id: r for r in again.results}["coverage.text_queries"]
found.evidence["uncovered_share"], [u["text"] for u in found.evidence["uncovered"]]
```

## What to report

- The topics with their shares and top terms, and the name the person gave each.
- The largest topic and whether its size is intended.
- Which expected subjects are uncovered, from the second survey.
- Your reading (exploratory): narrow by design, lopsided by accident, or topics that follow a
  template, a language or a folder and not a subject.
- That topics are groups of similar wording. With the built-in embedder, one subject in two
  styles can be two topics.

## Fix options

- **Accept it.** Right when the corpus is for a narrow job. Say so in the project notes, so
  that nobody expects the model to know more.
- **Add records for the missing subjects.** Right when the model or the retrieval system has
  to cover them. Name the subjects and about how many records each topic has now.
- **Thin out the largest topic** for fine-tuning. Right when one topic would drown the
  others. Keep a sample of it. For retrieval, do not thin: more documents on a subject do no
  harm there.
- **Strip the template** and survey again. Right when repeated lines make the topics.
- **Use a neural embedder** (`[genai] embedder`). Right when subjects are split by style or
  language.

## Stop when

Each topic has a name the person agrees with, and you can say which expected subjects are
thin or missing. Do not collect or generate records here.
