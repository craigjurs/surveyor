# ADR-0014: Checks see renumbered rows

**Status:** Accepted
**Date:** 2026-12-17

## Context

Several checks take a sample and then look up the same rows in a converted column. A DataFrame can
have repeated row labels, and then a lookup by label returns extra rows.

## Decision

`survey()` gives checks a shallow copy with rows numbered from 0. The caller's DataFrame doesn't
change, and the fingerprint never used row labels.

## Consequences

A named index isn't data unless the caller resets it. Files are different: a named Parquet index is
read as a column.
