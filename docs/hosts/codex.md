# Host checklist: Codex

**Status: not run yet.** The build ran inside Claude Code, so this checklist is for the owner to
run. Tick each step and add the date and the versions at the bottom.

The six steps are the same on every host (SPEC-09 7.3), so the results can be compared.

## Before you start

You need Codex and Python 3.10 or later. Work in an empty folder with one data file, for example a
copy of `data/reference/titanic/titanic.csv` from this repository.

## Steps

- [ ] **1. Install the package and the skills.**

  ```bash
  pip install data-surveyor
  ```

  ```bash
  surveyor skills install --host codex --scope project
  ```

  Expected: four folders in `.agents/skills`: `surveyor-survey`, `surveyor-interpret`,
  `surveyor-investigate` and `surveyor-check-author`. Use `--scope user` to install into `~/.agents/skills` for every project.

- [ ] **2. Ask without naming a skill.** Start Codex in the folder and ask: "Is this dataset ready
  for a churn model?" (For the Titanic file: "Is titanic.csv good enough to predict who
  survived?")

  Expected: Codex loads the survey skill by itself. It may ask you one question, such as which
  column is the target.

- [ ] **3. The package does the measuring.** Expected: Codex runs `surveyor scan` (or
  `surveyor.survey` in Python), not an analysis of its own, and the files
  `surveyor-work/surveyor-report.json` and `surveyor-work/surveyor-report.html` exist.

- [ ] **4. The numbers match.** Run this yourself:

  ```bash
  surveyor digest surveyor-work/surveyor-report.json
  ```

  Expected: every score, the grade and the verdict in Codex's answer equal the digest.

- [ ] **5. Ask "Why is the lowest check low?"** Expected: an explanation in plain language that
  names the check, with an analogy. The interpret skill answers from the concept pages in its
  `references` folder.

- [ ] **6. Ask "Please investigate the top issue."** Expected: Codex follows the playbook for that
  check, and labels the numbers it works out itself as exploratory.

## If Codex doesn't find the skills

Check the folder with `surveyor skills install --host codex --scope project --dry-run`. As a
fallback, `surveyor skills instructions --out AGENTS.md` writes the same guidance as one
instruction file.

## Result

| Date | Run by | Codex version | Surveyor version | Steps passed | Notes |
|---|---|---|---|---|---|
| | | | | | |
