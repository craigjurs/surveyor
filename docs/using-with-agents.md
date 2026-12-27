# Using Surveyor with an AI assistant

You can use Surveyor without ever typing a command. Install the skills once, then ask your
assistant a question in your own words: "Is this file good enough to predict churn?" This guide
explains what happens after you ask, how to install the skills, and what a good session looks like.

## The two layers

Surveyor has two parts, and they do different jobs.

| Layer | What it is | What it does |
|---|---|---|
| The instrument | the `data-surveyor` package | measures the data and produces every score, grade and verdict |
| The technician | four skills for an AI assistant | finds out what you want to build, runs the instrument, explains the result, looks into problems |

A calibrated scale and the nutritionist who uses it is a fair picture. The scale gives the same
weight every time. The nutritionist decides what to weigh, reads the number in context and
suggests what to do next. The nutritionist never guesses a weight by eye.

The split matters because an assistant on its own is not repeatable. Ask it twice to "rate this
dataset" and you get two ratings. The package gives the same report for the same data, so you can
compare last month with this month, or your table with a colleague's.

## The number rule

Every Surveyor score, grade, verdict and confidence in an assistant's answer comes from a report
the package wrote, quoted as the report shows it. The assistant does not estimate, recompute or
adjust one.

You can check any answer yourself. The assistant names the report file, and this prints the same
numbers:

```bash
surveyor digest surveyor-work/surveyor-report.json
```

In Python: `surveyor.digest("surveyor-work/surveyor-report.json")`.

Numbers the assistant works out during a follow-up investigation are a different kind. It labels
them **exploratory**. Treat them as leads to check, not as measurements.

Three more rules protect the value of the survey:

- **The data is surveyed as it is.** The assistant converts formats and joins the files you name.
  It does not drop rows, fill gaps or remove duplicates first, because those defects are what the
  survey measures.
- **Your files are not changed.** Everything is written to a folder named `surveyor-work`.
- **No rows in the answer.** Reports and answers hold counts, shares and column names. The one
  exception is a preview of at most 5 rows when the assistant confirms the setup with you.

## The four skills

| Skill | You say something like | The assistant |
|---|---|---|
| `surveyor-survey` | "Is customers.csv ready for a churn model?" | works out the task with you, runs the survey, hands over the report |
| `surveyor-interpret` | "What does this report mean? What do I fix first?" | explains the verdict and the top findings in plain words, and checks every number it quotes |
| `surveyor-investigate` | "Dig into the leakage finding." | follows the playbook for that finding and lays out the options to fix it |
| `surveyor-check-author` | "Add our own rule: an age is never negative." | writes a check of your own as a small plugin, with tests that prove it works |

You do not have to name a skill. The assistant picks one from what you ask.

## Install the skills

The skills ship inside the package and carry its version, so they always match it. First install
the package, then copy the skills to where your assistant looks for them.

```bash
pip install data-surveyor
```

| Assistant | Command |
|---|---|
| Claude Code, for you | `surveyor skills install --host claude-code` |
| Claude Code, for one repository | `surveyor skills install --host claude-code --scope project` |
| Codex | `surveyor skills install --host codex --scope project` |
| Genie Code in Databricks | `surveyor skills install --host genie-code` |
| Anything else | `surveyor skills install --dest some/folder` |

Add `--dry-run` to see what would be written without writing it. In a notebook, the Python form
is `surveyor.skills.install(host="genie-code")`.

After you upgrade the package, run the install command again. The skills check the version of the
package before they use it, and tell you when the two do not match.

**If your assistant does not load skills**, this prints the same guidance as one file that you can
put in its instruction file, for example `AGENTS.md`:

```bash
surveyor skills instructions --out agent_instructions.md
```

**Other ways to get the skills.** Each release on GitHub has one `.skill` archive for each skill,
for assistants that take a skill as a file. For Claude Code there is also a plugin that bundles
all four:

```bash
claude plugin marketplace add craigjurs/surveyor
```

```bash
claude plugin install surveyor@surveyor
```

The plugin holds the skills only. The package still has to be installed with `pip`.

Each assistant has a short checklist that shows the setup works:
[Claude Code](hosts/claude-code.md), [Codex](hosts/codex.md) and
[Genie Code](hosts/genie-code.md). For Databricks, read
[Surveyor in Databricks](databricks.md) first.

## Example sessions

The answers below are shortened. The numbers are examples, not results from your data.

### 1. A first survey

> **You:** Is customers.csv good enough to predict which customers will leave?
>
> **Assistant:** I can see a column named `churned` with two values. Is that the one to predict?
>
> **You:** Yes.
>
> **Assistant:** Setup: classification, target `churned`, 12,400 rows and 18 columns, file read as
> it is. Running the survey.
>
> **Verdict NO-GO, grade F, overall score 0.49, confidence 0.90.**
>
> One finding blocks the project:
>
> - `target.leakage` (score 0.00, fail). The column `cancellation_date` predicts the target
>   almost perfectly on its own. It is like an exam paper with the answers printed on the back: a
>   model would score very well in testing and fail in use, because that date does not exist yet
>   when you need the prediction. Next step: confirm when this column gets filled in.
>
> The full report is at `surveyor-work/surveyor-report.html`. Shall I look into the leakage?

What to notice: the assistant asked one question, confirmed the setup in one line, and every
number has a check ID you can look up in the report.

### 2. Understanding a report

> **You:** What does "confidence 0.62" mean in my report?
>
> **Assistant:** Confidence says how much of the picture the score rests on, not how good the
> data is. Each check says how far to trust its own score, and a whole area that could not be
> measured lowers confidence further. In your report the coverage checks could not run, because
> the table has a single numeric column. A score of 0.81 with confidence 0.62 means "good, as far
> as we could look".

### 3. Looking into a finding

> **You:** Dig into the duplicates.
>
> **Assistant:** `quality.duplicates` scored 0.55 (warn): 9.1% of the rows are exact copies.
>
> What I found (exploratory, my own counts, not Surveyor results):
>
> - The copies are not spread evenly. 94% of them carry one of two export dates.
> - The copied rows agree in every column, including the ID, so they look like a file loaded twice
>   and not like repeat customers.
>
> Options:
>
> 1. Remove the exact copies. Right if the export ran twice. Wrong if a row can truly repeat.
> 2. Keep them and split by customer when you test. Safe either way, and it costs some accuracy.
>
> If you apply one, I will scan the new file and show you what changed with `surveyor diff`.

What to notice: the assistant's own counts are marked exploratory, it proposes and does not
change your file, and a fix is confirmed by a new scan.

### 4. Adding a rule of your own

> **You:** We need a rule in the report: an age is between 0 and 120.
>
> **Assistant:** No built-in check covers limits you set yourself. At what share of bad rows is
> the data unusable for you? I propose 5%.
>
> **You:** 2%.
>
> **Assistant:** I wrote the check `quality.allowed_range` in a small package, `team_checks`, with
> five tests: it finds a planted flaw, stays quiet on clean data, scores lower as the flaw grows,
> keeps values out of the report, and gives the same score twice. All five pass.
>
> What it changes: it counts with weight 1.0 in the quality category, like a built-in check. A
> report with it and a report without it are not on the same scale. The limits are your team's
> judgement and are not calibrated like the built-in checks.

## When something looks wrong

| What you see | What it usually means | What to do |
|---|---|---|
| An answer with scores and no report file | the assistant did not use the package | ask "which report is that from?" and install the skills |
| "The package is missing or out of range" | the skills and the package differ in version | upgrade the package, then run the install command again |
| The assistant cleaned the data first | it did not follow the survey skill | ask it to survey the original file |
| Numbers differ from the report | a mistake in the answer | run `surveyor digest` on the report: that is the truth |
| Two reports that are hard to compare | the data or the version changed between them | `surveyor diff a.json b.json` says which |

## Further reading

- [Using Surveyor with an agent](concepts/using-surveyor-with-an-agent.md): the short version.
- [Reading a report](concepts/reading-a-report.md)
- [How scoring works](concepts/scoring.md)
- [The list of checks](checks/README.md)
