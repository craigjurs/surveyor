# ADR-0003: How configuration sources combine

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-00 5.1 lists the sources and their order, but not how tables merge or what a `SurveyConfig`
object means.

## Decision

Tables merge key by key and other values replace. `survey()` reads `pyproject.toml` and
`surveyor.toml` from the current folder, as the CLI does. A `SurveyConfig` object contributes only
the fields the caller set. Check IDs and per-check keys are validated when the survey starts,
after plugins load.

## Consequences

`survey(df, config=SurveyConfig(seed=3))` still follows `surveyor.toml` for everything except the
seed. The config digest in the report shows the effective result.
