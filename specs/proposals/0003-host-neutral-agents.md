---
proposal: 0003
title: Host-neutral agent architecture (replaces the hosted MCP design)
affects: [SPEC-INDEX@1.2.0, SPEC-00@1.2.0, SPEC-07@2.0.0, SPEC-09@1.0.0]
status: Accepted
date: 2026-12-17
supersedes_parts_of: 0002
---

## Problem

Proposal 0002 connected a Databricks agent to Surveyor through an MCP server hosted as a
Databricks App. The owner cannot keep an app running because of its cost, and wants Surveyor to
be what it was first meant to be: a Python package from GitHub, installed into an environment
and used through its CLI, with skills telling an agent how to use it. The owner also wants the
same design to work with other agents later, such as Claude Code and Codex.

## Decision

1. **The package is the only tool surface.** Any agent that can run a shell command or Python
   code can use Surveyor. Every CLI command has an equal Python function, for hosts that run
   notebook cells and have no terminal.
2. **The skills are the portable manual.** They follow the open Agent Skills format and name no
   agent product and no host-specific tool. A lint test enforces this.
3. **Only the shelf differs per host.** A small registry says where each host looks for skills.
   `surveyor skills install --host <name>` copies them there. Hosts with no skill support get one
   generated instruction file.
4. **In Databricks, the agent is Genie Code in a notebook.** The agent, the package and the
   data share one session, so there is no app, no server and no catalog function.
5. **Reports can be written to tables**, for history and so SQL-only tools (such as a Genie
   Agent for business users) can read results.
6. **MCP becomes an optional stdio adapter** (milestone C2), built only on request.

## Changes per spec

| Spec | Change | New version |
|---|---|---|
| SPEC-09 | Rewritten: host contract, portability rules, skills installer, notebook use, Unity Catalog loader, report tables; app and HTTP server removed | 2.0.0 (MAJOR) |
| SPEC-07 | Skills must follow SPEC-09 4.2; S1 also delivers Python API parity, the installer and the host registry; skills ship inside the package | 2.1.0 (MINOR) |
| SPEC-00 | `mcp` extra moves to optional milestone C2 | 1.2.1 (PATCH) |
| SPEC-INDEX | Updated summary and proposal list | 1.3.0 (MINOR) |
| Build agent prompt | S1 and C1 scope updated; C2 optional | - |

## Evidence

Databricks documentation read on 2026-12-17: Genie Code in Agent mode can run notebook cells and
loads skills in the Agent Skills format from `.assistant/skills/` folders; Databricks Apps bill
while running. Not yet verified in the owner's workspace; SPEC-09 7.3 has the checklist.
