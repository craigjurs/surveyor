---
name: surveyor-survey
description: Check whether a table, DataFrame or file is ready for a model, using the Surveyor package. Use when someone asks whether data is ready, good enough, usable or fit for a model that predicts something, or for a machine learning, forecasting, clustering, fine-tuning or RAG project; wants a data readiness, data quality or feasibility check before modelling; or asks what is wrong with a dataset. Use it first, before any profiling or analysis of your own, because Surveyor gives the verdict, the grade and the scores. Use it even when they do not say "Surveyor", for example "is catalog.schema.table ready for a model that predicts churn?", "can I build a churn model on this file?" or "is this spreadsheet usable for prediction?".
---

# Survey a dataset

Skill version 0.5.0. Requires data-surveyor ==0.5.0.

Surveyor has two layers. The **package** is the instrument: it measures the data and produces every
score, grade and verdict. **You** are the technician: you find out what the person wants to build,
get the data into a form the package accepts, run it, and hand over the result. A technician reads
the scale. A technician does not guess a weight by eye.

If your environment has notes in `references/hosts/`, read the one that matches.

## Ground rules

These four rules hold for the whole job. Each one protects the value of the survey.

1. **The number rule.** Every Surveyor score, grade, verdict, confidence and check metric that you
   state comes from a report the package wrote, in the form the digest shows it. Do not estimate,
   recompute, round differently or adjust one. People compare these numbers between datasets and
   over time, and that only works when the package is their one source.
2. **Survey the data as it is.** Before the first scan, change only the *form* of the data: convert
   a format, flatten nested fields, join files the person named, select the columns or files the
   person named, parse obvious types. Do not drop rows, fill in missing values, remove duplicates,
   filter outliers or fix labels. Those defects are what the survey measures. If you clean first,
   the report describes data that does not exist.
3. **Work on copies.** Write everything to the working folder: `SURVEYOR_WORK_DIR` if it is set,
   otherwise `./surveyor-work`. Do not change the person's files.
4. **Keep the data private.** Do not put rows or cell values in your answers. The one exception is
   a preview of at most 5 rows when you confirm the setup. Do not send data to any outside service.

## 1. Check the environment

```
Shell:   python scripts/check_env.py
Python:  from check_env import check_env; check_env()
```

The result is `{"ok": ..., "version": ..., "how": ..., "action": ...}`. If `ok` is false, give the
person the text in `action` and stop. `how` says which form of the commands works here: `shell` or
`python`. Use that form for the rest of the job.

## 2. Frame the task

Find out what the person wants to build. The task decides which checks run and how they are
weighted, so a wrong task gives a wrong verdict.

First look at what you already have: their words, the file, and two calls.

```
Shell:   surveyor tasks --json
Python:  surveyor.tasks().model_dump(mode="json")
```

This lists the task types, the fields each one needs, and whether this version supports it.

```
Shell:   surveyor profile DATA --json
Python:  surveyor.profile_data(DATA).model_dump(mode="json")
```

This gives each column's type and, under `candidates`, the columns that look like a target, a time
column or an identifier. It runs no check and changes nothing.

Map the goal to a task with `references/task-mapping.md`. The short version:

| The person wants to | Task | Needs |
|---|---|---|
| predict a category, such as churn or fraud | `classification` | the target column |
| predict a number, such as price or demand | `regression` | the target column |
| forecast the next values of a series, such as sales for each day | `forecasting` | the target, the time column and the horizon (how many steps ahead) |
| find natural groups, such as customer segments | `clustering` | nothing |
| fine-tune a language model on examples | `finetune` | the file of examples, and the test set if there is one |
| let a language model answer from documents (RAG) | `rag` | the folder of documents, and example questions |
| look at data quality with no model in mind | `any` | nothing |

If something is still missing after that, ask **once**, and only for what is missing. Offer the
candidates from the profile so the person can confirm instead of typing: "I think the target is
`churned`. Is that right?" Ask too when the request could mean two different targets or tasks. A
guess that turns out wrong wastes the whole survey.

For forecasting, the horizon is part of the question: the same file can be ready for a forecast
7 days ahead and not for 90. If the person gave none, ask for it before you scan, and offer one
season as a suggestion: "How far ahead do you need the forecast? 7 days would be one weekly
cycle." Don't pick a horizon yourself and scan: the verdict would answer a question the person
did not ask.

For `finetune` and `rag` the data is text, not a table: skip the profile for a folder, and ask
for the example questions (`rag`) or the test set (`finetune`) as `references/task-mapping.md`
describes. A folder of documents goes in as it is.

Ask whether rows belong together (several rows for one customer or patient). If they do, pass that
column as `groups`. Without it, the leakage and signal checks look better than they should.

If the task type is not available in the installed version, say so and offer the `any` task, which
checks data quality only.

## 3. Prepare the data

Many files need no preparation: a CSV, TSV, Parquet, Excel sheet, JSON or JSON Lines file with one
row for each example. Use it as it is.

A folder of documents for the task `rag` needs none either: PDF, Word, PowerPoint, Excel, HTML,
Markdown, text, code and configuration files are read as they are, and the report counts the files
that could not be read. Do not convert, clean or cut the documents first. Write
`- none: the folder was read as it is` in the log.

A table in a data catalog needs none either. Pass its name as `uc://CATALOG.SCHEMA.TABLE` in place
of `DATA`. In the Python form `DATA` can also be a Spark DataFrame. Do not convert, filter or sample
a table yourself: the package counts the rows, and when there are more than it loads, it takes a
fixed sample and records that in the report. A sample you take yourself hides the real size from
the checks. Write `- none: the table was read as it is` in the log.

When the data is in another form, change the form only (rule 2). `references/preparation.md` has a
recipe for each common case: an Excel workbook with several sheets, nested JSON, a folder of CSV
files, a database export.

Write the result to the working folder, and record every step in `surveyor-work/prep_log.md`, one
line for each step, starting with the kind of operation:

```
- convert-format: orders.xlsx, sheet "2024", written as surveyor-work/orders.csv
- select-columns: kept the 12 columns the user named
```

The kinds are `convert-format`, `flatten`, `join`, `select-columns`, `select-files` and
`parse-types`. If you did nothing, write `- none: the file was used as it is`. A step that does not
fit one of these kinds is a change of content. Do not do it before the scan.

## 4. Confirm the setup

Tell the person, in one short message, what you are about to run: the task, the target (and groups
or time column if any), the number of rows and columns, and any preparation you did. Then go on.
You do not need to wait for an answer unless you asked a question in step 2.

## 5. Scan

```
Shell:   surveyor scan DATA --task classification --target TARGET --json --out surveyor-work --format json,html
Python:  report = surveyor.survey(DATA, task="classification", target="TARGET")
         report.to_json("surveyor-work/surveyor-report.json"); report.to_html("surveyor-work/surveyor-report.html")
```

Add `--groups COLUMN` (`groups="COLUMN"`) when rows belong together.

The scan can take a few minutes on a large table, because some checks fit small models.

If the table was sampled, the report says so (`dataset.sample_fraction` is below 1), and the digest
repeats it. Tell the person in one sentence, with the two row counts from the digest.

To keep the result in tables for later comparison, and only if the person asks for it:

```
Shell:   surveyor scan DATA --task classification --target TARGET --json --write-to SINK
Python:  report.write_to("SINK")
```

`SINK` is `uc://CATALOG.SCHEMA` or a folder.

If the scan fails, the shell form prints `{"error": {"code", "message", "hint", "details"}}` and the
Python form raises an error with the same `code` and `hint`. Do what the hint says, fix the *form*
of the input (never the content), and try again. Stop after two retries and show the person the
message and the hint.

Do not read scores out of the JSON yourself. The next step does that.

## 6. Hand over

Give the person the path of `surveyor-work/surveyor-report.html`. It is one file that opens in any
browser.

Then explain the result with the `surveyor-interpret` skill, which reads the digest of the report
and checks every number before you answer. If that skill is not available, run
`python scripts/digest.py surveyor-work/surveyor-report.json`, report the verdict, grade, overall
score and the priority list from its output, and quote the numbers exactly as the digest shows them.

Stop after this one scan. Do not try a fix and scan a changed copy to see what would happen, even
when the fix looks obvious, such as dropping a leaking column. The person asked about the data they
have, a second set of scores in the same answer is easy to mix up with the first, and whether a
column may go is their decision. Offer it in one line instead ("I can scan a copy without that
column to show what is left"), and do it when they say yes.
