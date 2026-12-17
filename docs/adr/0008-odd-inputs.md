# ADR-0008: Column names, cells that cannot be hashed, and empty data

**Status:** Accepted
**Date:** 2026-12-17

## Context

DataFrames can have numeric column names or lists in cells, and the fingerprint formula in SPEC-00
4.8 fails on cells that pandas can't hash.

## Decision

Checks see a shallow copy whose column names are text. If pandas can't hash a frame, object
columns are hashed by the `repr` of their cells. Frames with no rows or no columns give a report.
Samples keep the original row order.

## Consequences

The fingerprint follows the spec formula for every frame where it works. It depends on dtypes, and
pandas 3 reads text as `str` where pandas 2 used `object`, so the same CSV has a different
fingerprint under the two versions.
