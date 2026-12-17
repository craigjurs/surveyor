# ADR-0005: Shapes and file rules of `--json` output

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-00 4.14 makes these shapes public API, and R-09.21 will need a pydantic model behind each
one.

## Decision

Every command prints an object, so lists are wrapped: `{"checks": [...]}` and `{"tasks": [...]}`.
A check's settings are under `config`. With `--json`, `scan` writes files only if `--out` or
`--format` is given. Error documents go to stdout, including those for usage errors. An overall
score of `null` counts as below any `--fail-under`.

## Consequences

The models in `surveyor/describe.py` are ready for the S1 parity work. `scan --json` leaves no
files behind by surprise.
