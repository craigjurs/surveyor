# Getting data into a form Surveyor accepts

Surveyor reads one table: one row for each example, one column for each field. It loads CSV, TSV,
text, Parquet, Excel, JSON and JSON Lines files directly. Use a file as it is whenever you can.

When you must prepare, change the **form** and leave the **content** alone. Allowed: convert a
format, flatten nested fields, join files the person named, select the columns or files the person
named, parse obvious types. Not allowed before the scan: dropping rows, filling in missing values,
removing duplicates, filtering outliers, fixing labels, sampling.

Write the prepared file to the working folder (`SURVEYOR_WORK_DIR` or `./surveyor-work`) and add a
line to `prep_log.md` for every step. Never write into the person's own folder.

The recipes use pandas, which comes with the package.

## Contents

- An Excel workbook with several sheets
- Nested JSON
- A folder of CSV files
- A database export
- A time series with one column for each period, or for each series
- Text: a folder of documents
- Text: examples for fine-tuning in another shape
- Columns the person wants left out
- Types that did not parse
- What to do when the file will not load

## An Excel workbook with several sheets

Surveyor reads the first sheet. If the data is on another sheet, ask which sheet holds the table,
unless only one sheet has more than a few rows.

```python
import pandas as pd
sheets = pd.read_excel("orders.xlsx", sheet_name=None, header=None)   # every sheet, untouched
{name: frame.shape for name, frame in sheets.items()}                  # sizes only, no values
table = pd.read_excel("orders.xlsx", sheet_name="2024")
table.to_csv("surveyor-work/orders.csv", index=False)
```

Log: `- convert-format: orders.xlsx, sheet "2024", written as surveyor-work/orders.csv`

Titles or notes above the header row are form, not content. Skip them with `header=N` or
`skiprows=N` and log it as `convert-format`. A total row at the bottom is content: leave it in. The
survey may flag it, and that is a true finding the person should hear.

Do not combine sheets unless the person says they are parts of one table. If they do, log it as
`join`.

## Nested JSON

```python
import json, pandas as pd
records = json.load(open("events.json"))
table = pd.json_normalize(records, sep=".")       # {"user": {"age": 3}} becomes column user.age
table.to_json("surveyor-work/events.jsonl", orient="records", lines=True)
```

Log: `- flatten: events.json, nested fields became columns with dotted names`

A field that holds a list of items (several purchases for one user) does not flatten to one row.
Ask what one example is: the user or the purchase. Then use `record_path` for the list and `meta`
for the parent fields. Do not pick an aggregate such as "number of purchases" yourself, because
that is new content.

## A folder of CSV files

If the files are parts of one table (monthly exports with the same columns), stack them. Check that
the columns match first.

```python
import pandas as pd
from pathlib import Path
parts = {p.name: pd.read_csv(p) for p in sorted(Path("exports").glob("*.csv"))}
{name: list(frame.columns) for name, frame in parts.items()}           # do the columns agree?
table = pd.concat(parts.values(), ignore_index=True)
table.to_csv("surveyor-work/exports.csv", index=False)
```

Log: `- select-files: the 12 files in exports/` and `- join: stacked them into one table`

If the files are different tables (customers and orders), join them only on the key the person
names. A join can multiply rows. Compare the row count before and after, and tell the person when
it changed.

## A database export

Ask for an export as CSV or Parquet, or for a query result the person saved. Do not connect to a
database yourself unless the person gives you the query and asks you to run it.

Exports often use a marker for a missing value, such as `NULL` or `\N`. That is form. Surveyor
treats the common markers as missing. For an unusual one, set it in the configuration and leave the
file alone:

```
Shell:   surveyor scan DATA --config surveyor-work/surveyor.toml --json
Python:  surveyor.survey(DATA, config={"io": {"na_values": ["-999"]}})
```

with `surveyor-work/surveyor.toml` holding `[io]` and `na_values = ["-999"]`. Log it as
`parse-types`.

## A time series with one column for each period, or for each series

Surveyor reads a series in long form: one row for each time, or one row for each series and
time, with the value in one column.

A table with one column for each month (`2024-01`, `2024-02`, ...) and one row for each product
is wide. Turn the month columns into rows.

```python
import pandas as pd
wide = pd.read_csv("sales_by_month.csv")
long = wide.melt(id_vars=["product"], var_name="month", value_name="units")
long["month"] = pd.to_datetime(long["month"])
long.to_csv("surveyor-work/sales_long.csv", index=False)
```

Log: `- flatten: one row for each product and month, from the 36 month columns`

Then scan with `--time month --target units --groups product`.

A table with one row for each day and one column for each shop is wide the other way. If the
person wants one shop, name that column as the target and scan as it is. If they want all of
them, melt in the same way with `id_vars=["day"]`.

Do not fill in missing periods, add up rows that share a time, or change the step (days to
weeks) before the scan. Those change the content, and `ts.gaps` and `ts.index_integrity` exist
to measure exactly that.

## Text: a folder of documents

For the task `rag`, pass the folder. No preparation.

```
Shell:   surveyor scan docs/ --task rag
Python:  surveyor.survey("docs/", task="rag")
```

The report says how many files were found and read, and why the others were not. Those reasons
are findings, not errors to work around: do not convert a protected or damaged file to make the
count look better. Tell the person, and let them decide.

If the person wants only part of the folder, copy nothing. Limit the file types in the
configuration and record the step:

```
Shell:   surveyor scan docs/ --task rag --config surveyor-work/rag.toml
Python:  surveyor.survey("docs/", task="rag", config={"genai": {"extensions": [".pdf", ".docx"]}})
```

with `surveyor-work/rag.toml` holding

```toml
[genai]
extensions = [".pdf", ".docx"]
```

```
- select-files: only .pdf and .docx files of docs/, as the user asked
```

If the documents are rows of a table (a column with the text, others with title, source and
date), pass the table and name the text column: `--text-field body`, or `text="body"`.

## Text: examples for fine-tuning in another shape

Surveyor reads prompt and response pairs, chats and plain texts from JSON Lines, JSON, CSV
and Parquet. Name the fields when they have names Surveyor does not know (see `task-mapping.md`):

```
Shell:   surveyor scan examples.csv --task finetune --prompt-field request --response-field reply
Python:  surveyor.survey("examples.csv", task="finetune", prompt="request", response="reply")
```

A chat export with other field names is a change of form. Map the names and nothing else:

```python
import json, pathlib
out = pathlib.Path(WORK) / "chats.jsonl"
with open(SOURCE) as source, out.open("w") as target:
    for line in source:
        turns = json.loads(line)["conversations"]          # the field of this export
        messages = [{"role": t["from"], "content": t["value"]} for t in turns]
        target.write(json.dumps({"messages": messages}) + "\n")
```

```
- convert-format: export.jsonl, field "conversations" written as "messages" in surveyor-work/chats.jsonl
```

Keep the role names as they are. If the export says `human` and `gpt`, the format check will
report unknown roles, and that is a true finding about the file. Do not drop empty records,
remove copies or strip signatures before the scan: the checks count exactly those.

## Columns the person wants left out

If the person says "ignore the notes column", write a copy without it and log
`- select-columns: left out notes, as the user asked`. Do not drop a column on your own judgement,
even one that looks useless. Constant columns, identifiers and leaky columns are findings.

## Types that did not parse

The profile shows the type Surveyor inferred for each column. When a column is clearly a different
kind (a ZIP code read as a number), set the type and leave the values alone:

```
Shell:   surveyor profile DATA --schema-override zip=categorical --json
Python:  surveyor.profile_data(DATA, schema={"zip": "categorical"})
```

`surveyor.survey` takes the same `schema=` argument. For the shell form of a scan, put the override
in a configuration file under `[schema]`. Log it as `parse-types`.

Numbers stored as text with a currency sign or a thousands separator are a finding
(`quality.types`). Leave them as they are.

## What to do when the file will not load

The scan and the profile return an error with a `hint`. Follow the hint. The usual causes:

| Code | Meaning | What to do |
|---|---|---|
| `INPUT_NOT_FOUND` | the path is wrong | check the path |
| `UNSUPPORTED_FORMAT` | no loader for this kind of file | convert it to CSV or Parquet |
| `MISSING_EXTRA` | a reader is not installed | install what the hint names |
| `INPUT_UNREADABLE` | the file is damaged or has an odd encoding | save a copy as UTF-8 CSV (`convert-format`), or ask for a new export |
| `TARGET_NOT_FOUND`, `COLUMN_NOT_FOUND` | a column name is wrong | use a name from `details.columns` |

Retry at most twice. Then show the person the message and the hint.
