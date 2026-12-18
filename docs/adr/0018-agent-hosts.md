# ADR-0018: Agent hosts and the skill installer

**Status:** Accepted
**Date:** 2026-12-17

## Context

R-09.1 asks for a check of each host's current documentation before the host registry is written,
and for a record of what was found. Milestone S1 also left a few choices to the build.

## What the documentation says

Read on 2026-12-17.

| Host | Source | Skill folders | Front matter |
|---|---|---|---|
| Claude Code | code.claude.com/docs/en/skills | `~/.claude/skills`, `.claude/skills` | `name`, `description`, and optional fields |
| Codex | developers.openai.com/codex/skills | `$HOME/.agents/skills`, `.agents/skills` up to the repository root, `/etc/codex/skills` | `name`, `description` |
| Genie Code | docs.databricks.com/aws/en/genie-code/skills | `/Workspace/.assistant/skills`, `/Users/{user}/.assistant/skills`, and folders added in settings | `name`, `description` |

All three follow the Agent Skills format: a folder with a `SKILL.md`, and `scripts/` and
`references/` beside it. A skill that uses only `name` and `description` loads on all three.

The Databricks SDK uploads with `WorkspaceClient().workspace.upload(path, content, format=...,
overwrite=...)`. The default format, `SOURCE`, turns a `.py` file into a notebook. `AUTO` decides by
the file's extension and header.

## Decisions

- **The registry follows the documentation.** Codex gets `~/.agents/skills` and `.agents/skills`,
  not the folders in SPEC-09 4.3, which the spec marks as unverified. Proposal 0018 asks to change
  the spec's text.
- **Upload with `ImportFormat.AUTO`, then check.** After each upload the installer reads the
  object's type. If the workspace made a notebook of a script, the install stops with an error,
  because a notebook can't be run as `python scripts/check_env.py`.
- **An existing skill with another version is an `OUTPUT_ERROR`.** The error says which version is
  there and names `--force`. A skill folder without Surveyor's version line is treated the same
  way: the installer did not write it, so it does not replace it unasked.
- **The same version is repaired without `--force`.** If a file of an installed skill was changed
  or is missing, the install writes the skill again and reports "replaced".
- **The shared workspace folder needs a yes.** `--scope workspace` on Genie Code installs for
  everyone, so it asks first, and `--yes` answers in advance. With `--json` it never asks.
- **Inside Databricks the files are copied.** When `DATABRICKS_RUNTIME_VERSION` is set, the
  workspace is a folder, and the installer writes there without the SDK's upload call. This gives
  the same files either way (R-09.29).
- **No message from Databricks is repeated.** A failed sign-in or a refused write becomes
  `PERMISSION_DENIED` with a hint. The text of the original error can hold a host name or a token,
  so it is left out.
- **`surveyor.tasks()` is a function, so the module moved.** R-09.21 names `surveyor.tasks()`. The
  module `surveyor.tasks`, which checks a task against the data, is now `surveyor.task_setup`. It
  was not part of the public interface.
- **The skill version is the package version.** `scripts/sync_skills.py` writes it into each
  `SKILL.md`, and `check_env.py` compares it with the installed package (R-07.7).
- **The check pages ship with `surveyor-interpret`.** The concept docs link to them, and a skill's
  links have to resolve inside the skill.
- **No version pin for `databricks-sdk`.** The installer uses `workspace.upload`, `download`,
  `mkdirs`, `get_status`, `delete` and `current_user.me`, which have been stable for years. The
  test with the oldest allowed packages does not install the SDK, so a pin would be a guess.

## Not verified on a real host

- The upload to a Databricks workspace. The tests use a stand-in for the workspace client. Whether
  `AUTO` keeps a `.py` file a plain file is checked by the code at install time, not by a test.
- That Codex and Genie Code find the skills in the folders above. Neither is installed here.
- Claude Code is the one host where the skills were run.

The acceptance checklists of R-09.27 (milestone C1) are where a person confirms these.

## Consequences

Adding a host is one entry in `_hosts.toml`. A host that stores skills somewhere other than a
folder or a Databricks workspace needs a new kind of place in `surveyor/skills.py`.
