---
proposal: 0018
title: Codex reads skills from .agents/skills
affects: [SPEC-09@3.1.0, section 4.3]
status: Accepted
date: 2026-12-17
---
## Problem

SPEC-09 4.3 gives starting values for the host registry and marks the two Codex folders as
unverified: `~/.codex/skills` and `.codex/skills`. R-09.1 asks the build agent to check each value
against the host's current documentation before release.

The Codex documentation for skills (developers.openai.com/codex/skills, read on 2026-12-17) lists
these folders, and neither of the two in the spec:

| Scope | Folder |
|---|---|
| User | `$HOME/.agents/skills` |
| Repository | `.agents/skills`, looked for from the current folder up to the repository root |
| Administrator | `/etc/codex/skills` |

A skill installed in `~/.codex/skills` would not be found by a current Codex.

## Proposed change (exact new text or formula)

SPEC-09 4.3, in the `_hosts.toml` block:

```toml
[codex]
user = "~/.agents/skills"
project = ".agents/skills"
instruction_file = "AGENTS.md"
```

The registry in the package already has these values, as R-09.1 requires the verified ones. This
proposal only asks to change the text of the spec to match.

The administrator folder is left out. It needs root, and no other host has such a scope.

## Version impact (MAJOR / MINOR / PATCH and why)

PATCH for SPEC-09: a starting value that the spec itself marks as unverified is corrected.

## Evidence (test output, calibration numbers, references)

- The documentation page named above. `docs/adr/0018-agent-hosts.md` records what was read for
  every host.
- Not verified on a machine: Codex is not installed here. The acceptance checklist for Codex
  (R-09.27, milestone C1) is where a person confirms it.
