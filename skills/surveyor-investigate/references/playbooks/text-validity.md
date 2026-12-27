# Text validity

## When to use

`text.validity` did not pass. The evidence holds `bad_share`, `n_bad`, `by_problem` (counts
for `empty`, `mojibake`, `replacement_character`, `control_characters`, `markup_residue`),
`mixed_script_records` and `example_indexes`.

Records hold other people's words. Read them on this machine to judge them, and put only
counts, record indexes and source names in what you write for the person. Never quote a record.

## Questions to answer

1. Which kind of damage makes up most of the marked records?
2. Do the damaged records share a source, a file type or a date of export?
3. Is the damage in the source, or did it happen on the way (an export, a copy, a conversion)?
4. For empty records: is the text missing, or is it in a field the survey did not read?

## Steps

Load the report and the records. Set `CHECK = "text.validity"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

Count the damage by source. One source with most of the damage points to one export.

```python
import collections
by_source = collections.Counter()
for i in ev["example_indexes"]:
    r = records[i]
    by_source[(r.source or "no source").rsplit("/", 1)[0], (r.source or "").rsplit(".", 1)[-1]] += 1
by_source.most_common(10)
```

For mojibake, test whether the usual repair turns the text back. This tells you which wrong
table was used.

```python
def repairs(text):
    try:
        return text.encode("cp1252").decode("utf-8") != text
    except (UnicodeEncodeError, UnicodeDecodeError):
        return False

sum(repairs(records[i].text) for i in ev["example_indexes"]), len(ev["example_indexes"])
```

For empty records in a table, look at which fields the file has. The text may sit in a field
with another name.

```python
import pandas as pd
frame = pd.read_json(DATA, lines=True) if str(DATA).endswith(".jsonl") else None
None if frame is None else frame.notna().mean().round(3)  # the share of rows filled, by field
```

## What to report

- The count of each kind of damage and its share of the records.
- The sources or file types that hold most of it, with counts.
- Your reading of the cause (exploratory): a wrong encoding at export, a web export with tags
  left in, a field that was not read, or unknown.
- Whether the cp1252 repair works on the mojibake, as a count.
- Record indexes for the person to open. No text of a record.

## Fix options

- **Export again with UTF-8.** Right when one source is damaged. It is the only fix that
  brings every character back.
- **Repair with a library** such as ftfy, on a copy, and survey again. Right when the source
  can't be exported again. A replacement character can't be repaired: that byte is gone.
- **Strip the markup** with an HTML parser before the survey, or give the files an `.html`
  name so that the loader strips it. Right for web exports.
- **Drop the empty records.** Right when they are truly empty. If the text is in another
  field, name the field with `--text-field`, `--prompt-field` or `--response-field`.
- **Leave mixed scripts.** They are reported, not scored. Act only if the corpus should be in
  one language.

## Stop when

You can name the kind of damage, where it sits and how it got there, or you have said that
the cause is unknown and which sources to ask about. Do not repair the data here.
