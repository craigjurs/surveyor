# Text length

## When to use

`text.length` did not pass. The evidence holds `token_quantiles`, `too_short_share`,
`too_long_share`, `truncation_share` with their counts, `short_below_tokens`,
`long_above_tokens`, `n_judged_for_truncation` and `example_indexes`. For the task `rag` it
also holds `expected_chunks`, `chunk_tokens`, `chunk_overlap` and `largest_document_chunks`.

Put only counts, record indexes and source names in what you write. Never quote a record.

## Questions to answer

1. Which of the three parts costs the score: too short, too long or cut off?
2. Are the short records empty of content (a title, "ok", "see above") or short and complete?
3. Do the cut-off records stop at the same length? That points to a limit in an export.
4. Do the long records come from one source or one kind of file?
5. Do the limits of the survey match the model or the splitter that will be used?

## Steps

Load the report and the records. Set `CHECK = "text.length"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

Look at where the lengths pile up. A pile at one exact length is a limit somewhere.

```python
import numpy as np, pandas as pd
tokens = pd.Series(corpus.answer_tokens() if report["task"]["type"] == "finetune" else corpus.tokens())
chars = pd.Series([len(r.answer if r.kind != "document" else r.text) for r in records])
chars.value_counts().head(5), tokens.describe().round(1)
```

See which sources the short and the cut-off records come from.

```python
low = ev["short_below_tokens"]
short = tokens[tokens < low].index
pd.Series([(records[i].source or "no source").rsplit(".", 1)[-1] for i in short]).value_counts().head(10)
```

For cut-off records, look at the last characters only, as counts. A comma or a letter at the
end in most of them means the text was cut.

```python
ends = pd.Series([(r.answer if r.kind != "document" else r.text).rstrip()[-1:] for r in records])
ends.map(lambda c: "letter or digit" if c.isalnum() else c).value_counts().head(8)
```

## What to report

- The three shares with their counts, and which one costs the score.
- The token quantiles, and any exact length at which many records stop.
- The sources or file types that hold the short, long or cut-off records.
- Your reading (exploratory): a length limit in an export, stubs and title pages, answers that
  are short by nature, or a few very large files.
- Whether the limits fit: `max_tokens` against the context of the model, `chunk_tokens`
  against the splitter.

## Fix options

- **Export again without the limit.** Right when records stop at one exact length.
- **Drop or merge stubs.** Right for title pages, empty tickets and one-word answers that
  teach nothing. A short answer that is complete ("Yes, until 31 March.") can stay.
- **Split long records** at headings or turns. Right when a record is longer than the model
  can read: the model would see only its start.
- **Set the limits to your system** under `[genai]`: `max_tokens`, `min_tokens`,
  `chunk_tokens`, `chunk_overlap`. Right when the defaults don't match. Say that you
  changed them.
- **Leave it.** Right when short answers are what the model should give.

## Stop when

You can say which part costs the score, where those records come from and whether a limit
cut them. Do not rewrite records here.
