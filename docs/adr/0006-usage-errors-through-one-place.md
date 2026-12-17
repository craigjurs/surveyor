# ADR-0006: One place turns failures into exit codes

**Status:** Accepted
**Date:** 2026-12-17

## Context

typer handles usage errors before any command runs, so a command can't turn them into JSON. Recent
typer versions also bundle their own copy of click, so `import click` may find a different class
or nothing.

## Decision

`SurveyorGroup.main` runs typer in non-standalone mode and maps every failure to an exit code and
a message or error document. It finds the click exception class through `typer.BadParameter`.

## Consequences

All commands, including later ones, get R-00.28 and R-00.34 without extra code. Internal errors
show the exception type only, because the message could hold data. `-vv` adds the stack frames.
