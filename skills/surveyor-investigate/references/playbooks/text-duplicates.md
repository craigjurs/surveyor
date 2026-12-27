# Text duplicates

## When to use

`text.duplicates` did not pass. The evidence holds `exact_share`, `near_share`, `n_groups`,
`largest_groups` (each with `size` and `member_indexes`), `near_dup_jaccard` and, for
fine-tuning, `conflicting_prompts`, `conflicting_prompt_records` and
`conflicting_prompt_indexes`.

Put only counts, record indexes and source names in what you write. Never quote a record.

## Questions to answer

1. Is it one large group or many pairs? A large group is a template or a faulty export. Many
   pairs are records entered twice.
2. What differs inside a group: a name, a date, a greeting, or the substance?
3. Do the copies come from several sources that overlap?
4. For fine-tuning: where one prompt has several answers, do the answers disagree in substance?
5. Would a split into training and test data put copies on both sides?

## Steps

Load the report and the records. Set `CHECK = "text.duplicates"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

Look at the sizes of the groups.

```python
import pandas as pd
sizes = pd.Series([g["size"] for g in ev["largest_groups"]])
sizes.describe().round(1), ev["n_groups"], ev["exact_share"], ev["near_share"]
```

For the largest groups, count how many words differ between the first member and the others.
A handful of words in a long text is a template with fields.

```python
import difflib
for g in ev["largest_groups"][:5]:
    first, *rest = g["member_indexes"]
    a = records[first].text.split()
    changed = []
    for other in rest[:5]:
        b = records[other].text.split()
        same = sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
        changed.append(max(len(a), len(b)) - same)
    print(g["size"], "records,", len(a), "words, words changed:", changed)
```

See whether the copies cross sources.

```python
for g in ev["largest_groups"][:5]:
    print(g["size"], sorted({(records[i].source or "no source").rsplit("/", 1)[0] for i in g["member_indexes"]})[:4])
```

For conflicting prompts, measure how far apart the answers are in length. Read them yourself
to judge whether they disagree, and report the judgment, not the text.

```python
pairs = ev.get("conflicting_prompt_indexes", [])
[(i, len(records[i].answer.split())) for i in pairs[:10]]
```

## What to report

- The exact and near shares, the number of groups and the size of the largest.
- What differs inside the large groups, as a count of words and a kind (a name, a date, a
  number), not as text.
- Whether copies cross sources.
- For conflicting prompts: how many prompts, and your reading of a sample (exploratory): the
  answers agree in other words, differ in detail, or contradict each other.
- What share of the corpus would be left after removing copies.

## Fix options

- **Keep one of each exact group.** Nearly always right. Copies add weight, not knowledge.
- **Keep one of each near group**, the newest or the longest. Right for versions of one
  document and for records entered twice.
- **Keep templates, thin them out.** Right when the fields are the content, such as product
  sheets. Keep a sample of each large group so that one template does not dominate.
- **Resolve conflicting prompts** by choosing the right answer with someone who knows the
  subject, or by adding to the prompt what tells the cases apart. A model trained on both
  learns to answer at random.
- **Split by group.** Whatever you keep, put all members of a group on the same side of a
  training and test split. See the `text-contamination` playbook.

## Stop when

You can say what kind of copies these are, where they come from and how much text is left
without them. Do not delete records here.
