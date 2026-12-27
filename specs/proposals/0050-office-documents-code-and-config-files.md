---
proposal: 0050
title: Office documents, code files and configuration files as documents of a rag corpus
affects: [SPEC-06@1.1.0, sections 2, 4.1, 4.5.1, 4.5.8, 5 and 7]
status: Accepted
date: 2026-12-27
---
## Problem

SPEC-06 4.1 reads `.txt`, `.md`, `.html` and `.pdf` from a directory and says "`.docx` is out
of scope in 1.0.0". The folders the owner wants surveyed hold mostly Office documents and
PDFs, with code and configuration files next to them. With the spec as it stands, most of
such a folder would be skipped without a word, and the verdict would describe a small part of it.

The owner said on 2026-12-23: "mostly office docs and PDF's, although Id like to add common
image files to that, as well as code (.py, sql, etc) files and yaml files", set images aside
on the same day, and said on 2026-12-27: "I want word and all other office products to be in."

## Proposed change (exact new text or formula)

> **4.1 Loading, directory of documents.** Also read:
>
> | Kind | Extensions | What becomes the text |
> |---|---|---|
> | Word | `.docx`, `.docm` | paragraphs, headings and table cells in reading order; headers, footers, footnotes and comments are left out |
> | PowerPoint | `.pptx`, `.pptm` | the text of every slide in slide order, then its speaker notes. One slide is one entry of `pages` |
> | Excel | `.xlsx`, `.xlsm` | for each sheet its name, then every row as its cells joined by a tab. One sheet is one entry of `pages`. At most `office_max_cells` (200,000) cells of a workbook are read, and the evidence says when a workbook was cut |
> | Code | `.py`, `.sql`, `.r`, `.scala`, `.java`, `.js`, `.ts`, `.sh`, `.ipynb` | the file as text. Of a notebook: the source of its cells, never their outputs |
> | Configuration and data notes | `.yaml`, `.yml`, `.json`, `.toml`, `.ini`, `.cfg`, `.xml`, `.csv`, `.tsv`, `.rst`, `.log` | the file as text |
>
> `[genai] extensions` replaces the list, and `[genai] extra_text_extensions` adds extensions
> that are read as plain text.
>
> Office files are read with the standard library: each is a zip archive of XML parts. No
> macro, formula or embedded object is run or opened, and no link is followed. A part with a
> DOCTYPE is refused. An archive that unpacks to more than `office_max_unpacked_mb` (200) is
> refused. A file with a password is not opened.
>
> The title of a document is the title of its core properties, and its date the date it was
> last modified there (`docProps/core.xml`). Both go to `metadata`, so that
> `text.rag_corpus` can judge completeness and staleness. The author is not read.
>
> **Files that are not read are counted, never dropped in silence.** `report.dataset.text_stats`
> gains `files_found`, `files_read`, and `files_not_read` by reason: `legacy_office` (`.doc`,
> `.xls`, `.ppt`: the binary formats before 2007), `protected`, `damaged`, `too_large`,
> `image` and `unknown_type`. `text.rag_corpus` adds `unread_share` = files not read / files
> found, lists the counts by reason, and recommends saving legacy files in the current format.
> Its score is multiplied by `ramp(unread_share, good=0.02, bad=0.50)`: a verdict about a
> folder that was mostly not read is not a verdict about the folder.
>
> **4.5.1 text.validity.** Markup residue is not judged on code, configuration and `.xml` files.
>
> **4.5.2 text.length.** `truncation_share` is not judged on code, configuration and Excel
> documents, which don't end in a full stop.
>
> **4.5.8 text.rag_corpus.** `empty_page_share` also counts slides and sheets without text. A
> deck of pictures is to a retrieval system what a scanned PDF is.

R-06.5 holds as written: no cell, slide or line of code appears in a report.

`.pdf` stays behind the extra `genai` (pypdf). Office, code and configuration files need no extra.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-06 MINOR, before its first release: more inputs, three settings, new evidence keys.
No new dependency.

## Evidence (test output, calibration numbers, references)

- `benchmarks/reference_series.py` already reads a workbook part by part with the standard
  library, because openpyxl refused the style part of the tourism workbook (Phase 5).
- The formats are ISO/IEC 29500 (Office Open XML): text is in `word/document.xml`,
  `ppt/slides/slideN.xml` with `ppt/notesSlides/`, and `xl/sharedStrings.xml` with
  `xl/worksheets/sheetN.xml`.
- To be measured in Phase 6: read time for 1,000 documents, and that the text of generated
  fixtures comes back complete and in order.

## Alternatives considered

- **`python-docx`, `python-pptx` and `openpyxl`.** Three packages for a job that needs only
  the text. They open more of a file than Surveyor needs, and one of them has already refused
  a valid workbook here. If the standard-library readers turn out to miss text on real
  files, this is the fallback, and I will say so with numbers in the review packet.
- **Read legacy `.doc`, `.xls`, `.ppt`.** The readers that exist are old or unmaintained
  (the owner's dependency policy rules them out), or need LibreOffice installed. Counted and
  reported instead.
- **Outlook messages, OneNote, Visio, Access.** Not in this proposal: each needs its own
  reader. They are counted under `unknown_type`, so the report shows how many there are, and
  the owner can ask for one by name.
- **Images.** Set aside by the owner for a phase after MVP1 (they need OCR or a model).
  Counted under `image`.
