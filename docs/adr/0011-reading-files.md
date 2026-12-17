# ADR-0011: Reading files

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-01 4.1 fixes the formats and the order of encodings. It doesn't cover a `.csv` that uses
semicolons, lines longer than the header, or where "the encoding used is recorded" goes.

## Decision

- A `.csv` is split on commas. If that gives one column and the header has another common delimiter,
  the delimiter is detected. `.txt` files are always detected.
- Extra fields at the start of each line are kept as a column, and empty ones at the end are dropped.
  Both give a warning.
- `latin-1` can decode any bytes, so it's a guess. The report gets a warning when it was used.
  `profile_data()` returns the encoding for every file.
- A file with NUL bytes is refused, because it isn't text.
- JSON values keep their types. pandas would turn `"02134"` into a number.

## Consequences

A one-column CSV whose header contains a semicolon is split on it. The report schema has no encoding
field, so a UTF-8 report doesn't name its encoding.
