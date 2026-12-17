# ADR-0007: Shape of a figure spec

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-00 4.9 says a figure is `{title, kind, data}` and leaves `data` open.

## Decision

`kind` is `line`, `bar` or `scatter`. `data` is `{x_label, y_label, series: [{name, x, y}]}` with
at most 8 series. A figure with another shape, or one that can't be drawn, is shown as a table.
The drawn figure also has its numbers in a table below it.

## Consequences

Reports read the same with and without matplotlib. Later phases can add kinds, such as a heatmap,
without breaking old reports.
