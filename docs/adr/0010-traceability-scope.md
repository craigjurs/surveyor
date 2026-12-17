# ADR-0010: Which requirements trace.py enforces

**Status:** Accepted
**Date:** 2026-12-17

## Context

The rule covers phases that are "marked complete", and the specs don't say where that mark lives.

## Decision

`[tool.surveyor-trace] complete` in `pyproject.toml` lists specs by ID. SPEC-CAL is listed with
SPEC-00 because it starts in Phase 0. A requirement is a bullet that begins with its ID in bold,
unless the line says "withdrawn". The script also fails when a test names an ID that doesn't
exist.

## Consequences

Each phase adds its spec to the list in its last commit. A new requirement must keep the bullet
format to be seen; a test checks the counts for SPEC-00 and SPEC-CAL.
