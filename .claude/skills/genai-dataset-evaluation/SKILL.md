---
name: genai-dataset-evaluation
description: How to judge a text dataset for fine-tuning a language model or for retrieval (RAG), and how each judgment maps to a Surveyor text check. Use this whenever the work touches text corpora for language models, such as building, changing, testing, calibrating or explaining the checks of SPEC-06 (text.validity, text.length, text.duplicates, text.pii, text.finetune_format, text.rag_corpus, text.contamination, coverage.text_diversity, coverage.text_queries), setting or questioning one of their thresholds, writing a playbook or concept page about them, or answering "is this corpus good enough to fine-tune on / to put behind a chatbot?". Use it even when the request only says "documents", "chat logs", "tickets", "knowledge base", "prompts and responses", "PII", "near duplicates", "leakage into the test set" or "chunking".
---

# Evaluating text datasets for fine-tuning and retrieval

A table for a classifier and a corpus for a language model fail in different ways. A table is
bad when it can't predict the target. A corpus is bad when the model **repeats** what is in it
(a password, a refusal, a broken template), when it **can't find** what is not in it, or when
the test that should catch this was **in the training data** all along. This skill is the
reasoning behind SPEC-06, so that a change to a check keeps serving the question the check
exists for.

Read `references/checks.md` when you need the exact measure, anchors and evidence fields of a
check. Read `references/pitfalls.md` before you change a method or a threshold: it lists what
was tried on corpora with known answers and what went wrong.

## Two tasks, two readers

Decide first who reads the text, because the same flaw costs differently.

| | Fine-tuning (`finetune`) | Retrieval (`rag`) |
|---|---|---|
| Who reads it | A model, during training. It keeps what it read. | A search step, at question time. It hands over passages. |
| A record is | A prompt with its response, a chat, or one text | A document, a page, or a chunk |
| A copy | Adds weight to one example, not knowledge | Fills the top results with the same passage |
| A secret | Can come back out of the model, for good. **Blocks.** | Can be handed to a user. Removable from the index. Fails, without block. |
| Narrow topics | The model answers everything in that voice | Questions outside get no passage |
| Old text | Rarely a problem in itself | A wrong answer with a source |
| What "enough" means | Hundreds to thousands of consistent examples | Every expected question has a passage, better two |

If the model's weights change, it is fine-tuning. If the model stays and looks things up, it
is retrieval. A project that does both has two corpora or one corpus read two ways. Survey
twice.

## The six questions, in the order to ask them

Ask them in this order, because each one can make the later ones meaningless.

### 1. Did we read the corpus at all?

A folder of 4,000 files of which 1,500 were scans, old Office formats or protected is a corpus
of 2,500. Every share in the report is a share of what was read. So the count of files found,
read and not read (by reason) comes first, and `text.rag_corpus` multiplies its score by a
factor for unread files (1 at 2% unread, 0 at 50%).

Then the text itself: empty records, the wrong encoding (mojibake such as "cafÃ©"), the
replacement character, control codes, leftover markup. A model learns nonsense as readily as
language. This is `text.validity`.

### 2. Is each record the right size and whole?

Too short teaches nothing (a one-word response) or matches a question and answers nothing (a
title page). Too long is cut by the model's limit, and the model sees only the start. A record
that stops mid-sentence was cut somewhere upstream. For retrieval the unit that matters is the
chunk, so the check reports how many chunks the splitter will make. This is `text.length`.

### 3. How much of it is the same thing again?

Exact copies are easy. Near copies (a template with a name changed, a ticket pasted and
edited) need a measure of shared wording: runs of five words, compared with MinHash. For
fine-tuning there is a worse case: **one prompt with answers that disagree**. The model then
learns to answer at random. This is `text.duplicates`. Whatever is kept, members of one group
of copies must stay on the same side of a training and test split.

### 4. Is there anything in it that must not come out?

Two kinds, treated differently on purpose:

- **Secrets** (keys, passwords in addresses). A security hole whatever the purpose. One is
  enough to fail the check, and for fine-tuning it blocks the verdict, because a trained
  model can't unlearn. A found key is leaked: it has to be withdrawn at its service, and
  deleting the record is not enough.
- **Personal data** (email, phone, card, national number, bank account, IP address). A privacy
  question that depends on the right to use the data. It lowers the score by its share.

Patterns with a validation step (the Luhn check for cards, mod-97 for IBANs) keep false alarms
low. Names and addresses in running text are not patterns: say so every time. This is
`text.pii`.

**The report itself must not leak.** No raw text of a record in any report, log, test output
or answer: counts, record indexes and masked examples only (R-06.5). When you debug a
detector, print shapes ("xxxx-99-9999"), not values.

### 5. Does it cover what it will be asked?

Two measures, one without the user's help and one with.

- **Spread over topics** (`coverage.text_diversity`): group the records into topics and
  measure how evenly they spread. It answers "how broad is this?", not "is this broad
  enough?". Narrow is right for a narrow product.
- **Coverage of expected questions** (`coverage.text_queries`): the user gives example
  questions or topics, and the check reports those with no record close enough. This is the
  direct test of fit, and it is only as good as the list. Ask for real questions (a search
  log, a help desk's frequent questions). Never invent them: invented questions test the
  inventor's guess.

"Close enough" has no universal number. It is measured on the corpus itself.

### 6. Is the test honest?

If test records, or near copies of them, are in the training data, the test measures memory.
`text.contamination` compares the two sets by wording. It can't see paraphrases, and it can't
see what the base model read before anyone started. For retrieval the meaning flips: a test
question whose answer document is in the corpus is the goal, and only test *text* filed among
the documents is a problem.

## Format, for fine-tuning only

`text.finetune_format` looks at the shape: a missing prompt or response, a chat whose roles
are out of order or that ends on the user, an unfilled template field, a model's control
tokens inside the text, and the share of refusals. The model copies every one of these. One
problem in nearly every record means the export has the wrong shape, not that the data is
bad.

## How the checks become a verdict

| Category | Fine-tuning | Retrieval | Checks |
|---|---|---|---|
| quality | 0.10 | 0.10 | none for text (the table checks are skipped) |
| text | 0.70 | 0.60 | validity, length, duplicates, pii, finetune_format, rag_corpus, contamination |
| coverage | 0.20 | 0.30 | text_diversity, text_queries |

Retrieval gives coverage more weight because a retrieval system is exactly as good as what it
can find. A blocking failure (a secret in fine-tuning data) makes the verdict NO-GO whatever
the scores are.

## Rules for working on the text checks

1. **Local only.** No check opens a network connection or downloads a model (R-06.1). The
   neural embedder runs only when the user named it. A test with a socket guard enforces this.
2. **No raw text out.** See question 4. Top terms of a topic are vocabulary: shown only if
   they are in 5 records or more and hold no digit. Boilerplate lines that 30% of the
   documents share are templates and may be shown, cut at 80 characters.
3. **Measure on a known answer before you trust a rule.** Build a corpus where you know the
   number of topics, the share of copies, which questions are covered. The helpers are in
   `surveyor.testing.synth`: `make_corpus`, `with_near_dups`, `with_pii`, `with_boilerplate`.
   Then try a real corpus, because made-up text has a tiny vocabulary and hides faults.
   Three rules of the spec failed this test (`references/pitfalls.md`).
4. **A threshold is not changed to make a test pass.** If a measured number disagrees with an
   anchor, write a proposal with the numbers and let the owner decide.
5. **Say what the check can't see.** Every text check has a blind spot that a reader will
   assume is covered: paraphrases, names, meaning, correctness. The concept page and the
   advice of the check name it.
6. **Fixed seeds, fixed hashes.** MinHash uses BLAKE2b, never Python's own `hash`, so that
   two runs and two machines agree. A test runs it in two processes.

## How this connects to governance frameworks

A text survey is evidence for data governance duties, not a substitute for them. As of
November 2026 (verify before quoting, these move):

| Finding | Where it counts as evidence |
|---|---|
| Personal data and secrets | OWASP LLM Top 10: Sensitive Information Disclosure. EU AI Act Article 10 (data governance) for high-risk systems. ISO/IEC 42001 Annex A, data for AI systems. |
| Copies, broken text, format | NIST AI RMF MEASURE (validity and reliability). ISO/IEC 5259 data quality. |
| Contamination | NIST AI RMF MEASURE: an evaluation has to be independent of the training data. |
| Topic spread, query coverage | NIST AI RMF MAP (context of use) and the Generative AI Profile's risk of confabulation: a model asked outside its corpus makes things up. |
| Unread files, stale documents, missing sources | Retrieval: OWASP Vector and Embedding Weaknesses, and transparency duties that need a source for an answer. |

A report can show that a control was applied on a date to a version of the data (the
fingerprint in the report). It can't show that the data may be used. That is a legal question
for a person.
