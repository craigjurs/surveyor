# Using Surveyor with an agent

## In one sentence

Surveyor measures and the agent explains, so every number an agent tells you comes from a report
you can open.

## Analogy

A doctor doesn't guess your blood pressure. A cuff measures it, and the doctor tells you what the
reading means for you. Surveyor is the cuff. The skills are the training that tells the agent when
to use it, and how to read it.

## How Surveyor uses it

An agent can use Surveyor if it can do two things: run a shell command or Python code, and read
instruction files. Nothing else is assumed. There are three layers:

| Layer | What it is | The same for every agent? |
|---|---|---|
| Instrument | The `data-surveyor` package: commands and Python functions | Yes |
| Manual | Three skills, with the concept pages and playbooks | Yes |
| Shelf | The folder where the agent looks for skills | No, one entry for each host |

The skills name no agent product, and each step shows a shell form and a Python form. An agent in
a terminal uses the first. An agent in a notebook uses the second.

Install the skills once, then ask in your own words.

**Claude Code**, in a terminal:

```bash
pip install data-surveyor
surveyor skills install --host claude-code
```

> You: Is customers.csv good enough to predict churn?
> Agent: (asks what the target column is, runs `surveyor scan`, then explains the verdict and the
> three findings that matter most, each with its score from the report)

**Codex**, in a terminal:

```bash
pip install data-surveyor
surveyor skills install --host codex --scope project
```

The conversation is the same. The skills land in `.agents/skills` of the repository.

**Genie Code**, in a Databricks notebook:

```python
%pip install data-surveyor
import surveyor
surveyor.skills.install(host="genie-code")
```

> You: Is main.sales.orders ready for a churn model?
> Agent: (runs `surveyor.survey("uc://main.sales.orders", ...)` in a cell, shows the report in the
> notebook, and explains it)

**Any other agent:** `surveyor skills install --dest FOLDER` copies the skills to a folder you
name. If the agent doesn't load skills, `surveyor skills instructions` prints the same guidance as
one file.

## How to read the number

Every score, grade and verdict in an agent's answer should match the report. You can check it
yourself:

```bash
surveyor digest surveyor-work/surveyor-report.json
```

In Python, `surveyor.digest("surveyor-work/surveyor-report.json")` returns the same content.

Numbers from a follow-up investigation are different. The agent works them out itself while it
follows a playbook, and it labels them "exploratory". Treat those as leads to check, not as
measurements.

## Pitfalls

- **An agent without the skills may improvise.** It may compute its own statistics and present
  them with the same confidence. If an answer names no report file, ask for one.
- **The agent doesn't clean your data before the survey.** The skills tell it to survey the data
  as it is. A cleaned copy would hide the problems you asked about.
- **Skills and package must match.** The skills ship inside the package and carry its version.
  After an upgrade, run the install command again.
- **A report holds no rows, and a conversation can.** Surveyor never puts cell values in a report.
  What you paste into a chat is up to you.

## Further reading

- [Using Surveyor with an AI assistant](../using-with-agents.md): the full guide, with example
  sessions.
- [Reading a report](reading-a-report.md)
- [Surveyor in Databricks](../databricks.md)
- [Host checklists](../hosts/claude-code.md)
- The Agent Skills format: agentskills.io
