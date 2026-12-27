# Personal data and secrets

## When to use

`text.pii` did not pass. The evidence holds `record_share`, `findings_by_type`,
`records_by_type`, `n_secrets`, `masked_examples`, `record_indexes` and `names_places_dates`.
Any `secret_key` or `url_credentials` makes the check fail, and for the task `finetune` the
failure blocks the verdict.

This playbook handles the most sensitive content there is. Do not print, copy or write down
any value you find: not in your answer, not in a file, not in a search. Work with counts,
kinds, record indexes and the masked examples of the report.

## Questions to answer

1. Are there secrets? If so, this comes before everything else.
2. Which kinds of personal data are there, in how many records, and from which sources?
3. Are the values real, or sample values from manuals and tests?
4. Is the data in the body of the text, or in signatures, headers and footers?
5. Does the person have the right to use this data for the purpose? You can't answer this.
   Say who can.

## Steps

Read the counts. Set `CHECK = "text.pii"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

List the secrets by record and source first.

```python
from surveyor.text import pii
secret = [(i, sorted({f.kind for f in pii.find(records[i].text)} & set(pii.SECRET_TYPES)))
          for i in ev["record_indexes"]]
[(i, kinds, records[i].source) for i, kinds in secret if kinds]
```

Count the findings by source.

```python
import collections
by_source = collections.Counter()
for i in ev["record_indexes"]:
    for f in pii.find(records[i].text):
        by_source[(records[i].source or "no source").rsplit("/", 1)[0], f.kind] += 1
by_source.most_common(15)
```

See where in the record the findings sit. A position near the end in most records means
signatures.

```python
import numpy as np
where = [f.start / max(len(records[i].text), 1) for i in ev["record_indexes"] for f in pii.find(records[i].text)]
np.histogram(where, bins=[0, 0.1, 0.9, 1.0])[0]  # at the start, in the body, at the end
```

Check for sample values without showing them: a sample repeats.

```python
import hashlib
seen = collections.Counter(hashlib.sha256(records[i].text[f.start:f.end].encode()).hexdigest()[:8]
                           for i in ev["record_indexes"] for f in pii.find(records[i].text))
sum(1 for n in seen.values() if n > 1), len(seen)  # values that repeat, distinct values
```

## What to report

- Secrets first: how many, of which kind, in which records and sources. Say plainly that a
  found key has to be withdrawn at the service that issued it, whatever happens to the text.
- The count of each kind of personal data and the share of records.
- The sources that hold most of it, and whether it sits in signatures or in the body.
- Your reading (exploratory): real values, sample values that repeat, or unknown.
- That patterns don't find names, addresses in running text or health details, and whether
  the optional name count ran (`names_places_dates`).
- No value, not even in part. Use the masked examples of the report if an example is needed.

## Fix options

- **Withdraw every found key and password** at its service, now. Then remove it from the
  text. Removing alone is not enough: the key was readable by everyone who had the file.
- **Remove the records.** Right when few records are affected and they are not needed.
- **Mask the values** with a marker such as `[EMAIL]`, on a copy, and survey again. Right
  when the records are needed and the value is not. `surveyor.text.pii.mask` shows the form.
- **Cut signatures and headers** before the survey. Right when the findings sit at the end of
  emails and tickets.
- **Keep the data, with a decision.** Right only when the person has the right to use it for
  this purpose and has said so. Name the privacy officer or legal contact as the one to ask.
- **Install the extra `pii`** and survey again, to count names, places and dates too.

## Stop when

Every secret is listed for withdrawal, and the person knows which kinds of personal data are
in which sources and who has to decide about them. Do not mask or delete here.
