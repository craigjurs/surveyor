# ADR-0012: Type inference where the rules are silent

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-01 4.2 lists nine ordered rules. Some real columns fall between them.

## Decision

- **Leading zeros** means a zero followed by a digit. Read literally, the rule also catches `0.53`.
- **Thousands separators** get their own profiler note, so `quality.types` can report them. They're
  kept away from date detection: pandas reads `1,234` as a date.
- **Booleans** compare `1.0` as `1`. A 0/1 column with a gap is stored as decimals.
- **pandas dtypes** the rules don't name: categorical is `categorical`, durations are
  `numeric_continuous` in seconds, periods are `datetime`.
- **Lists and dicts** in cells are compared by their text form.
- **Samples** for the text rules are random, with their own seeded stream. The top of a sorted file
  isn't typical of the rest.

## Consequences

Two spellings of one answer (`Yes`, `yes `) make a category, and `quality.types` reports the
spelling.
