---
proposal: 0052
title: A feasibility probe for text tasks
affects: [SPEC-06@1.1.0, requirement R-06.1 and a new section; SPEC-07 playbooks]
status: Proposed
date: 2026-12-27
---
## Problem

The owner, on the Phase 6 review: "I'm not sure I love the direction of the genAI part of
surveyor ... How do you judge quality without a lot of prompting ... how are we evaluating the
necessary context needed to do what we want to do? ... How do we know what kind of model needs
to be used for the complexity."

Phase 6 inspects text without running a language model. It finds secrets, copies, empty
records, lopsided topics, old pages and repeated footers. That is hygiene. It cannot say
whether the task can be done, how much context it needs, or how large a model it needs.

For a table, Surveyor does answer that kind of question. The information checks of SPEC-04
train a quick baseline model and report whether the target can be predicted at all. Text has
no equivalent. This proposal adds one.

## What cannot be known without trying

The difficulty of a text task is not a property of the files. It is a property of the task,
the context and the model together. It can only be measured by running a model on examples
whose right answers are known. So the probe needs two things that Phase 6 never asked for:

1. **An evaluation set:** 50 to 200 examples, each with an input and a trusted answer.
2. **A model endpoint** that the user already has, and their consent to spend calls on it.

## The idea in one picture

Think of a ladder. Each rung adds one kind of help, and the score is read at each rung.

| Rung | What the model gets | What the step up tells you |
|---|---|---|
| 1 | The question and a one-line instruction | The starting point |
| 2 | The same, with 2, 8 and 32 worked examples | How much steering the task needs |
| 3 | Rung 2, with the pages that retrieval finds | What the corpus adds |
| 4 | Rung 2, with the right page given by hand | The most that better retrieval could add |
| 5 | Rungs 1 to 4 again with a larger model | What a larger model adds |

How the gaps are read:

- **Rung 4 far above rung 3:** retrieval is the weak point. The model can answer when it is
  shown the right page, and the search does not find it.
- **Rung 4 still low:** the model is too small, or the task is too hard as asked.
- **Rung 2 climbs fast and flattens:** the task is focused. A little instruction is enough.
- **Rung 2 climbs slowly and stays low, however many examples are added:** the task is not
  focused, or the answers of the evaluation set disagree with each other.
- **The smallest model that clears the user's bar** is the model to use.

## Three measurements

### 1. The steering curve

Score against the amount of instruction: 0, 2, 8 and 32 examples, with one model held fixed.
The report shows the curve as a figure, the score at each point, and the point where another
doubling adds less than 0.02.

The owner's suggestion was to read difficulty from how complex an optimised prompt becomes.
The curve is that idea made measurable. The length of the prompt alone is not used, for four
reasons:

1. An optimiser searches for the best score, not the shortest prompt. How many examples it
   packs in is mostly a setting.
2. A strong model needs two lines where a weak one needs two pages. Length measures the model
   as much as the task.
3. An unfocused question, contradictory answers and missing facts all produce a long prompt
   that does not converge. The fixes differ.
4. Long is not unfocused. "Apply these 30 rules" is focused and long. "Summarise this well" is
   vague and short.

### 2. Where the failures fall

The failed examples are grouped by topic with the embedder of SPEC-06 4.3. If failures gather
in a few groups, the task is several tasks in one. The report names the groups by their
commonest words (R-06.5 holds: no text of a record is shown), with the score inside and
outside each group.

### 3. The split test

For each failure group, the steering curve is run on that group alone. If each group reaches
the bar with little instruction, the finding is: "this is N tasks, and each is easy alone".

## The check on the evaluation set itself

Everything above rests on the evaluation set, and most teams do not have a good one. So the
probe first checks it, without any model call, and stops with a clear message when it fails:

- at least 50 examples (a warning under 100);
- no example that also sits in the training or retrieval data (`text.contamination`);
- no two examples with the same input and different answers;
- the topics of the examples against the topics of the corpus (`coverage.text_queries`).

## How it would be built

- **Opt-in, never by default.** A new command, `surveyor probe`, with a Python equivalent.
  `surveyor survey` keeps making no network call.
- **R-06.1 changes** from "No network call is made by any check" to the same sentence plus:
  "The feasibility probe is not a check. It calls only the model endpoint that the user names,
  and only after it has printed the number of calls it will make."
- **A call budget, stated first.** With 100 examples the full ladder is about 100 examples
  times 6 settings times 2 models, so 1,200 calls, before any optimiser. The command prints
  the count and stops unless `--yes` or a budget is given.
- **Scoring.** Exact match or an F1 on words where the answer is short. A second model as a
  judge where the answer is free text, with the same caution the skill evaluation uses.
- **Privacy.** The examples and pages go to the user's own endpoint and nowhere else. The
  report holds scores and group names only.

## The engine: methods to compare before one is chosen

The owner asks that methods be compared with numbers before a technology is fixed. Three
candidates for producing the steering curve:

| Candidate | What it does | For | Against |
|---|---|---|---|
| A. Plain | Random examples placed in the prompt | No new dependency; cheapest; easy to explain | No tuned instruction, so the curve may sit too low |
| B. DSPy, few-shot search | Picks the examples that help most | Maintained (3.x releases through 2026); a fairer ceiling | New dependency; several times the calls |
| C. DSPy, instruction search (MIPROv2 or GEPA) | Also rewrites the instruction | The best estimate of "as good as this model gets" | The most calls; results vary from run to run |

**The experiment:** two public tasks with known difficulty, one easy and one made hard on
purpose by mixing three tasks into one. For each candidate: the curve, the calls spent, and
the spread over three seeds. The candidate is good if it tells the two tasks apart and the
split test recovers the three hidden tasks. This experiment spends model calls, so it needs
the owner's yes and a budget.

## Options

- **A. Build the probe as a new phase** after Phase 6 is merged, with the experiment first.
  Recommended. Phase 6 stays as the model-free layer.
- **B. Build only the check on the evaluation set** now (no model call), and leave the ladder
  for later.
- **C. Leave it out.** Surveyor stays a hygiene tool for text.

## Questions for the owner

1. Which use comes first: a chatbot that answers from documents, fine-tuning, or pulling
   structured facts out of documents? The ladder above is drawn for the first.
2. Which model endpoint should the probe be built against first? (In Databricks, a serving
   endpoint is the natural one.)
3. May the comparison experiment run, and with what budget?

## Sources

- DSPy releases: https://github.com/stanfordnlp/dspy/releases
- GEPA, compared with MIPROv2: https://arxiv.org/abs/2507.19457
