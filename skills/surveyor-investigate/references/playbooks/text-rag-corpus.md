# Text for retrieval

## When to use

`text.rag_corpus` did not pass. The evidence holds `metadata_completeness`, `staleness`,
`n_dated`, `newest`, `oldest`, `stale_days`, `boilerplate_share`, `n_boilerplate_lines`,
`boilerplate_lines`, `empty_page_share`, `n_pages`, `possible_versions`,
`documents_in_version_groups` and, for a folder, `files_found`, `files_read`,
`files_not_read` and `unread_share`.

Repeated lines are templates and may be shown as the report shows them. Other text of a
document is not: put only counts, file names and record indexes in what you write.

## Questions to answer

1. Were files left unread, and why? This comes first: with many unread files the rest of the
   report describes another corpus.
2. Which of the four parts costs the score: details, age, boilerplate or empty pages?
3. Are the empty pages scans?
4. Are the old documents still valid?
5. Are the near-copy groups versions of one document, and which version is current?

## Steps

Read the parts. Set `CHECK = "text.rag_corpus"`.

```python
import json
from surveyor.text import read_corpus

report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}[CHECK]
corpus = read_corpus(DATA, report["task"]["type"])  # add text=, prompt=, response= as in the survey
records = corpus.records  # records[i].index is the record index of the report
```

```python
keys = ["unread_share", "files_not_read", "metadata_completeness", "staleness", "n_dated",
        "boilerplate_share", "empty_page_share", "possible_versions"]
{k: ev.get(k) for k in keys}
```

List the kinds of files that were not read. The survey counts them by reason. This counts them
by type.

```python
import pathlib, pandas as pd
folder = pathlib.Path(DATA)
read = {r.source for r in records}
left = [p for p in folder.rglob("*") if p.is_file() and not p.name.startswith(".")
        and p.relative_to(folder).as_posix() not in read]
pd.Series([p.suffix.lower() or "no extension" for p in left]).value_counts().head(10)
```

Find the documents with empty pages. Mostly PDFs with nearly all pages empty are scans.

```python
rows = [(r.source, len(r.pages), sum(len(p.strip()) < 50 for p in r.pages)) for r in records if r.pages]
pages = pd.DataFrame(rows, columns=["source", "pages", "empty"])
pages[pages.empty > 0].sort_values("empty", ascending=False).head(15)
```

See which details are missing and where.

```python
meta = pd.DataFrame([{"type": (r.source or "").rsplit(".", 1)[-1], "title": bool(r.metadata.get("title")),
                      "source": bool(r.source), "dated": any("date" in k or "modified" in k for k in r.metadata)}
                     for r in records])
meta.groupby("type").mean().round(2)
```

Measure how much of each document is boilerplate.

```python
lines = set(ev["boilerplate_lines"])
share = [sum(len(l) for l in r.text.splitlines() if l.strip()[:80] in lines) / max(len(r.text), 1) for r in records]
pd.Series(share).describe().round(3)
```

## What to report

- Files found, read and not read, by reason and by type.
- The four parts with their numbers, and which one costs the score.
- The documents that are scans, as a count and a list of file names.
- How many documents have a date, how many are older than `stale_days`, and the oldest.
- The repeated lines, as the report shows them, and their share of the text.
- Groups of possible versions, as counts.
- Your reading (exploratory) of what to do first.

## Fix options

- **Convert old Office files** (`.doc`, `.xls`, `.ppt`) to the current formats, or to PDF.
  Remove the password from protected files if the content may be indexed.
- **Run text recognition (OCR)** on scans, then survey again. Without it those documents
  don't exist for retrieval.
- **Strip boilerplate** before indexing: headers, footers, legal notes, navigation. The
  repeated lines of the report are the list to start from.
- **Fill in titles and dates** from file names or from the document system. Right when
  answers should name their source.
- **Retire or mark old documents.** Ask the owner which are still valid. Old is not wrong.
- **Keep one version** of each group, the current one, or mark the others as superseded.
  Several versions give several answers.
- **Read more file types as text** with `[genai] extra_text_extensions`, when unknown types
  are plain text.

## Stop when

The person knows which files are not in the survey and why, and which of scans, boilerplate,
age and missing details to handle first. Do not convert or delete files here.
