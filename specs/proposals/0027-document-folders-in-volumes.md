---
proposal: 0027
title: Document folders in Unity Catalog volumes, with Office documents, code and YAML
affects: [SPEC-06@1.1.0, section 4.1, SPEC-09@3.2.0, section 11]
status: Proposed
date: 2026-12-23
---
## Problem

The owner expects Surveyor to be used for GenAI projects in Databricks, where the documents lie
in Unity Catalog volumes (`/Volumes/<catalog>/<schema>/<volume>/...`). Phase 6 builds the text
checks from SPEC-06. Three things are missing there for that use.

1. **Volumes.** SPEC-06 4.1 reads "a directory of documents" and doesn't name volumes. SPEC-09
   section 11 says: "Text corpora for `finetune` and `rag` in Unity Catalog Volumes: add in
   Phase 6." Nothing says how.
2. **File types.** SPEC-06 reads `.txt`, `.md`, `.html` and `.pdf`, and puts `.docx` out of
   scope. The owner's documents are mostly Office documents and PDFs, with code files (`.py`,
   `.sql` and others) and YAML files.
3. **Very large folders.** A volume can hold hundreds of thousands of files. SPEC-06 has no rule
   for a folder that is too large to read whole, as SPEC-09 4.6 has for tables.

## Proposed change (exact new text or formula)

SPEC-06 4.1, document directories:

> - A directory may be a local folder or a path in a Unity Catalog volume
>   (`/Volumes/<catalog>/<schema>/<volume>/<folder>`). In a notebook or job the path is read as a
>   file path. From another computer it is read through the Files API of `databricks-sdk`, with
>   the same sign-in as tables (SPEC-09 4.4). The address form `uc-volume://catalog.schema.volume/folder`
>   is accepted in both places.
> - File types: `.txt`, `.md`, `.html`/`.htm`, `.pdf`; Office documents `.docx`, `.pptx` and
>   `.xlsx` (extra `genai`; text of paragraphs, slides and cells, no pictures); code and
>   configuration files `.py`, `.sql`, `.r`, `.scala`, `.java`, `.js`, `.ts`, `.sh`, `.ipynb`
>   (cell sources only), `.yaml`/`.yml`, `.json`, `.toml` (read as text, `kind` = `document`,
>   metadata field `format` = `code` or `config`).
> - A file of another type, an unreadable file and an empty file are counted by type in
>   `dataset.warnings`. Their names are not listed.
> - Image files (`.png`, `.jpg`, `.gif`, `.tiff` and others) and pictures inside documents are
>   out of scope. They need OCR or a model that describes pictures, which the package doesn't
>   have. The report counts them, so the person knows what was not read.
> - If the folder holds more than `genai.max_files` (default 20,000) readable files or more than
>   `genai.max_bytes` (default 2 GB), the loader lists all file paths and sizes, keeps the files
>   whose `xxhash64(seed, path)` is lowest until both limits are met, and records
>   `total_files`, `loaded_files` and `sample_fraction` in the dataset information, as SPEC-09 4.6
>   does for rows. Checks that count (size, duplicates) scale their numbers the same way.

SPEC-09 section 11: replace the open question with a pointer to SPEC-06 4.1.

**What the code does now:** nothing of this. Phase 6 is not built. A single data file in a
volume (CSV, Parquet, Excel) can be read by its path today, because it is an ordinary file path in
a notebook. That is in `docs/databricks.md` and has not been tried in a workspace yet.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-06 (more inputs, nothing removed) and PATCH for SPEC-09 (an open question closed).

## Evidence (test output, calibration numbers, references)

- The owner's wishes of 2026-12-23: Office documents and PDFs first, then code files and YAML.
  Images are set aside for a phase after the first complete release.
- Databricks documentation, "Work with files in Unity Catalog volumes": volume paths behave as
  POSIX paths on a cluster, and the Files API reads them from outside. To be read again when
  Phase 6 starts, as R-09.1 asks for every connector.
- Libraries to be chosen in Phase 6 by an ADR: `python-docx`, `python-pptx` and `openpyxl` are
  the usual ones, and `openpyxl` is already in the extra `io`.
