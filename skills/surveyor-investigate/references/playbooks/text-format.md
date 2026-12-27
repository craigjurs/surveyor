# Text format

## When to use

`text.finetune_format` did not pass. The evidence holds `bad_share`, `n_bad`, `by_problem`
(counts for `missing_prompt`, `missing_response`, `invalid_roles`, `unknown_roles`,
`empty_messages`, `placeholders`, `special_tokens`), `refusal_share`, `n_refusals`,
`example_indexes`, `refusal_indexes` and `response_to_prompt_tokens`.

Put only counts, role orders, record indexes and source names in what you write. Never quote
a record.

## Questions to answer

1. Is one problem in nearly every record? Then the export has the wrong shape, and the data
   may be fine.
2. Which role orders occur, and how often?
3. Are the placeholders unfilled templates, or does the data teach templates on purpose?
4. Are the refusals wanted? How often should the model decline?
5. Which training service will be used, and what does it accept?

## Steps

Read the counts. Set `CHECK = "text.finetune_format"`.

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
pd.Series(ev["by_problem"]).sort_values(ascending=False), ev["bad_share"], ev["refusal_share"]
```

For chats, count the role orders. The order is structure, not content, so it can be shown.

```python
orders = pd.Series([" ".join(str(m.get("role"))[:1] for m in (r.messages or ())) for r in records
                    if r.kind == "chat"])
orders.value_counts().head(10)  # "s u a" is system, user, assistant
```

Count the role names. A file from another tool may say `human` and `gpt`, or `bot`.

```python
pd.Series([str(m.get("role")) for r in records for m in (r.messages or ())]).value_counts()
```

For placeholders and special tokens, count which ones, not where.

```python
import re
marks = re.compile(r"\{\{?\s*\w+\s*\}?\}|<PLACEHOLDER>|<\|\w+\|>|\[/?INST\]|</s>")
pd.Series([m for r in records for m in marks.findall(r.text)]).value_counts().head(15)
```

For refusals, see which prompts lead to them, by source or by length, and read a sample
yourself.

```python
refused = ev["refusal_indexes"]
pd.Series([(records[i].source or "no source") for i in refused]).value_counts().head(5), len(refused)
```

## What to report

- The count of each problem and the share of records affected.
- The role orders and role names that occur, with counts.
- Which placeholders and special tokens occur, with counts.
- The share of refusals, and your reading of a sample (exploratory): fitting refusals of
  requests the model should decline, or refusals of ordinary requests.
- The response-to-prompt ratio, if it is extreme.
- What the chosen training service accepts, if the person named one. Look it up: the rules
  change.

## Fix options

- **Convert the file.** Right when role names or the shape are those of another tool: map
  `human` to `user`, `gpt` or `bot` to `assistant`, and survey again.
- **Drop records with a missing half or an empty message.** They teach nothing.
- **Repair the order.** Merge two user messages in a row, and drop a last user message that
  has no answer. Right when the content is good and only the turns are off.
- **Fill or remove placeholders.** Right when templates were never filled. If the model
  should write templates, keep them and say so.
- **Remove special tokens** from the text. The training tool adds its own.
- **Thin out refusals** to the share you want the model to show. Keep those that decline
  what it should decline.

## Stop when

You can say whether the problem is the shape of the file or the content of the records, and
the person knows what to convert, drop or keep. Do not rewrite the dataset here.
