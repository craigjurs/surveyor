---
proposal: 0002
title: MCP server and Unity Catalog data access
affects: [SPEC-INDEX@1.1.0, SPEC-00@1.1.0, new SPEC-09]
status: Superseded   # largely replaced by proposal 0003 the same day; the Unity Catalog loader survives
date: 2026-12-17
---

## Problem

The owner will build an agent in Databricks that uses Surveyor on tables governed by Unity
Catalog. Surveyor 1.1.0 specs give agents a CLI with JSON output, which suits coding agents that
have a shell, but not a hosted agent that calls tools over a connection. The package also loads
files only, not catalog tables.

## Decision

1. **No agent inside the package.** The AI stays at the user level. The package stays a
   deterministic instrument with three front doors that share one code path: Python API, CLI and
   an MCP server.
2. **Add an MCP server** (`surveyor mcp serve`) as a thin wrapper over the public API, runnable
   over stdio (local agents) and streamable HTTP (hosted, for example as a Databricks App).
3. **Pass a pointer, not the data.** Tools accept data references such as
   `uc://catalog.schema.table`. The server reads the data itself, under the caller's Unity
   Catalog permissions where the host supports it. Only reports (which never hold raw rows) go
   back to the agent.
4. **Add a Unity Catalog loader** with deterministic sampling for large tables.
5. **Ship a Databricks deployment kit** and generated agent instructions that carry the number
   rule and the skill workflow into any agent's system prompt.

All of this is specified in the new SPEC-09 and built as milestone **C1**, after skill milestone
S1.

## Changes per spec

| Spec | Change | New version |
|---|---|---|
| SPEC-INDEX | Add SPEC-09, milestone C1, the three front doors | 1.2.0 (MINOR) |
| SPEC-00 | Extras `databricks` and `mcp`; `SurveyContext.total_rows` and `sample_fraction`; new error codes | 1.2.0 (MINOR) |
| SPEC-09 | New: data references, Unity Catalog loader, MCP server, Databricks kit | 1.0.0 |
| Build agent prompt | Milestone C1 added | - |

## Version impact

Additive. Results for file inputs do not change.

## Evidence

Design discussion with the owner on 2026-12-17. Databricks documentation (read 2026-12-17)
describes hosting a custom MCP server as a Databricks App over streamable HTTP, and user
authorization that forwards the caller's token so Unity Catalog permissions apply. These
platform details change often, so SPEC-09 requires the build agent to re-check them before
implementing.
