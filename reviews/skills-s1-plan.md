# Skill milestone S1: plan

Specs: SPEC-07 2.1.0 (S1 row of 4.7) and SPEC-09 3.1.0 (R-09.21 to R-09.24, R-09.28, R-09.29).
Branch `skills-s1`. Package version 0.1.1.

## Order of work

1. **Package additions.**
   - `report.rubric`, the weights that applied to the run (R-07.14). Report schema 1.3.
   - `surveyor.report.digest` and `surveyor digest` (R-07.15).
   - `surveyor.report.diff` and `surveyor diff` (R-07.11).
   - A Python function for every command, with a parity test (R-09.21): `profile_data`, `survey`,
     `digest`, `diff`, `tasks`, `list_checks`, `explain`, `version_info`.
   - `investigate` on the 15 checks of Phases 1 and 2. Each check moves up one PATCH version.
2. **Host facts (R-09.1).** Read the current documentation of each host and record the skill folders
   in an ADR. Fill `surveyor/_hosts.toml` from it.
3. **Installer.** `surveyor.skills` with `list_skills`, `path`, `install`, `instructions`, and the
   `surveyor skills` commands (R-09.23, R-09.24, R-09.29). Skills ship in the wheel under
   `surveyor/_skills/`.
4. **Skills.** `skills/_shared/scripts/` (`check_env.py`, `digest.py`, `verify_numbers.py`),
   `surveyor-survey`, `surveyor-interpret`, `surveyor-investigate` with the ten playbooks of Phases
   1 and 2, host notes, and `scripts/sync_skills.py` (R-07.6 to R-07.10, R-09.22).
5. **Instruction file.** `surveyor skills instructions` and the committed copy
   `deploy/agent_instructions.md` (R-09.28).
6. **Tests.** Sync, playbook links, portability lint, skill lint, script tests, installer with a fake
   workspace, parity.
7. **Evaluation.** `evals/skills/scenarios.yaml` with 12 scenarios, generated fixtures, automatic
   graders for the gates of SPEC-07 4.6, and one evaluation run.
8. **Docs, packet, pull request.**

## Spec questions found while planning

- **`surveyor.tasks()` and the module `surveyor/tasks.py` share a name.** This is the clash that
  proposal 0006 fixed for `profile` and `checks`. No spec names the module, so it becomes
  `surveyor/task_setup.py` and R-09.21 stays as written.
- **Codex no longer documents `~/.codex/skills`.** SPEC-09 4.3 marks that path as unverified. The
  current documentation gives `~/.agents/skills` and `.agents/skills`. The registry follows the
  documentation, and a proposal records the change to the spec text (R-09.1).
- **The skill version.** R-07.7 asks for a package range. SPEC-07 section 0 and SPEC-09 4.2 say the
  skill's stamped version must equal the installed package version. The later text wins, so each
  skill says `Requires data-surveyor ==<version>`, and the sync script writes the stamp.
- **The evaluation needs an agent to run.** SPEC-07 4.6 asks for 3 runs of each of 12 scenarios, a
  judge, and 120 trigger prompts. That uses a real agent and costs tokens on the owner's account. The
  automatic graders are built first. The owner decides on the size of the run.
