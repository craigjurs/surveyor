---
proposal: 0008
title: Install the skills into Databricks from a laptop
affects: [SPEC-09@3.0.0, R-09.1, R-09.24]
status: Accepted   # part A; part B waits
date: 2026-12-17
---
## Problem

The owner asked whether the skills can be installed into Databricks automatically, the way they
are for Claude Code.

Half of this is already in SPEC-09 4.3. The host registry has a `genie-code` entry, and inside a
Databricks notebook `surveyor.skills.install(host="genie-code")` copies the skills into the folder
that Genie Code reads. Two things are missing:

1. **It only works inside Databricks.** On a laptop, `/Workspace/...` is not a real folder, so the
   same command fails or writes to the wrong place. A laptop has to upload.
2. **Unity Catalog isn't covered.** Databricks can now store skills next to tables and share them
   with the same permissions.

## What the Databricks docs say (read on 2026-12-17)

- Genie Code reads the open `SKILL.md` format. It loads personal skills from
  `/Users/{username}/.assistant/skills/` and workspace skills from `/Workspace/.assistant/skills/`.
  New skills are picked up the next time it is used; after an edit, start a new chat. [1]
- Workspace skills are on for everyone. Admins can create them and can let others add more.
  Uploading a skill with the same name replaces it for everyone. [1]
- Genie Code can also load skills from any other workspace folder, including a Git folder. Each
  user registers that folder by hand, for themselves only. [1]
- Unity Catalog skills ("Unity Gateway Skills") are in **Beta**, and a workspace admin must turn
  them on. Publishing needs `USE CATALOG`, `USE SCHEMA` and `CREATE VOLUME`. A new skill is private
  until its owner grants `READ VOLUME`. [2][3]
- Those pages describe Unity Catalog skills being used by coding agents such as Claude Code and
  Codex, through a Databricks MCP server. **They don't say that Genie Code loads skills from Unity
  Catalog.** The folders above are the only documented way. [1][3][4]
- `databricks aitools install` installs Databricks' own skills into local coding agents. It is not
  a way to send our skills to Databricks. [5]

## Proposed change (exact new text or formula)

### Part A: upload from a laptop (recommended)

The command stays the same on both machines:

```
surveyor skills install --host genie-code [--scope user|workspace] [--profile NAME] [--dry-run]
```

Add to 4.3:

> **Uploading.** For `genie-code`, if the process runs inside Databricks, install copies files as it
> does for every host. Otherwise it uploads them with `databricks-sdk` (the `databricks` extra).
>
> - Sign-in comes from the standard Databricks CLI profile or environment variables. Surveyor asks
>   for no token and stores none (R-09.16).
> - `{user}` is the signed-in user name, read from the workspace.
> - Files are uploaded as plain files. A `.py` script must not turn into a notebook, because that
>   strips its extension and breaks the links in `SKILL.md`.
> - The default scope is `user`. `--scope workspace` changes what everyone in the workspace sees,
>   so it lists the target workspace and skills and needs `--yes` or a typed confirmation.
> - It never replaces a skill that Surveyor didn't install, or another version of one, without
>   `--force`. It compares the version stamped in each skill.
> - `--dry-run` prints the target and the file list and sends nothing.
> - Errors use the SPEC-00 4.14 codes: `MISSING_EXTRA` without the SDK, `PERMISSION_DENIED` when the
>   user can't write to the folder.

New requirement:

> **R-09.29** `surveyor skills install --host genie-code` gives the same folder contents whether it
> runs in a Databricks notebook or on a laptop. Tested with a fake workspace client: file names and
> contents, refusal to overwrite, `--dry-run`, missing sign-in, no permission.

Registry entry for `genie-code`: add `remote = "databricks"`. Hosts without `remote` don't change.
R-09.24 gets `--profile`, `--dry-run` and `--yes`. The Python function
gets the same arguments (R-09.21).

Answer to the open question in section 11 about Git folders: yes, but each user has to register
the folder by hand. `docs/databricks.md` describes it as an alternative. It doesn't replace the
install command.

### Part B: Unity Catalog (wait)

Don't build this yet. Add to section 11, open questions:

> Publishing the skills to a Unity Catalog schema (`--host unity-catalog --dest catalog.schema`).
> Look again when the feature leaves Beta and the docs say that Genie Code loads skills from there.

A team that wants it sooner can use Databricks' own GitHub Action, `publish-skills`. It publishes
every folder under `skills/` that has a `SKILL.md`, so it needs no code from Surveyor. [2]

### When

Part A belongs in milestone S1, with the installer. Nothing in Phase 1 changes. It needs one test in
a real workspace by the owner, because the build has none; add it to the Genie Code checklist in
7.3.

## Decision for the owner

1. Accept part A for S1?
2. Agree to leave Unity Catalog until it is out of Beta?

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-09 MINOR: one new requirement and new options. The existing behaviour inside Databricks stays.

## Evidence (test output, calibration numbers, references)

Nothing here has been run against a workspace. The folder paths and the behaviour of Genie Code come
from the docs alone.

1. Genie Code skills, updated 2026-12-10: https://docs.databricks.com/aws/en/genie-code/skills
   (the older `/assistant/skills` address redirects there)
2. Create and share Unity Gateway Skills, updated 2026-12-15:
   https://docs.databricks.com/aws/en/agents/uc-skills/create-share-uc-skills
3. Unity Gateway Skills, updated 2026-12-15: https://docs.databricks.com/aws/en/agents/uc-skills/
4. Use Unity Gateway Skills: https://docs.databricks.com/aws/en/agents/uc-skills/use-uc-skills
5. Agent skills for AI coding assistants, updated 2026-12-08:
   https://docs.databricks.com/aws/en/agent-skills/
6. `databricks workspace import-dir` strips notebook extensions:
   https://docs.databricks.com/aws/en/dev-tools/cli/reference/workspace-commands
