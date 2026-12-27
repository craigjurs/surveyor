# From a goal to a task

Use this table to turn what the person says into a Surveyor task. Run `surveyor tasks --json`
(Python: `surveyor.tasks()`) to see which tasks the installed version supports. A task that is
listed there as "Not available in this version" cannot be scanned yet. Offer the `any` task for a
quality check in the meantime.

| The person says | Task | What you need from them |
|---|---|---|
| "predict churn", "will the customer cancel", "flag fraud", "which class", "yes or no" | `classification` | the target column |
| "predict the price", "estimate demand", "how much", "how long", a number to predict | `regression` | the target column |
| "forecast weekly sales", "next month's demand", values over time | `forecasting` | the target, the time column, how many steps ahead, and the series ID if there are several series |
| "segment our customers", "find groups", no target | `clustering` | nothing, though ask which columns the groups should be about |
| "compress these columns", "make an embedding", "reduce dimensions" | `representation` | nothing |
| "fine-tune a model on our tickets", "train on these conversations", "teach a model our style" | `finetune` | the file of examples, the names of the prompt and response fields if they are unusual, and the test set if there is one |
| "chatbot over our docs", "search our knowledge base", "question answering on these files", "RAG" | `rag` | the folder or file of documents, and example questions |
| "is this data clean?", "check the quality", no model in mind | `any` | nothing |

## Telling classification from regression

Look at the target column in the profile, not only at the words the person used.

- A target with a few distinct values (yes/no, three plan names, a 1 to 5 rating used as labels) is
  a **classification** target.
- A target that is a measured or counted number with many distinct values is a **regression** target.
- A number with few distinct values, such as a 1 to 5 rating, can be either. Ask which one the
  person means: "predict the exact rating" is regression, "predict whether it is 4 or more" is
  classification on a column they still have to make.

## Telling forecasting from regression

Both predict a number. The difference is what the rows are.

- **Forecasting:** the rows are the same thing measured again and again (sales of one shop each
  day), and the question is about the next values of that series. Needs a time column and a
  horizon.
- **Regression with a time column:** each row is a different case (one order, one patient) that
  happens to carry a date. Set `time` so that the checks test on later rows than they learn
  from, and keep the task `regression`.

The horizon is in steps of the data, not in days. "Three months ahead" on weekly data is 13.
If the person gives no horizon, ask: every forecasting check is judged against it. One season
is a fair suggestion (7 for daily data, 12 for monthly).

For many series in one table (one row for each shop and day), name the ID column as `groups`.
Without it, rows that share a day look like repeated times.

Surveyor reads the frequency and the season length from the time column and shows both in the
report. If the person knows better, set `frequency` in the task and `season_length` in the
configuration:

```
Shell:   surveyor scan sales.csv --task forecasting --target units --time day --horizon 14 --groups store
Python:  surveyor.survey("sales.csv", task={"type": "forecasting", "target": "units", "time": "day",
                                            "horizon": 14, "groups": ["store"]},
                         config={"timeseries": {"season_length": 7}})
```

Columns that are known in advance (holidays, planned prices) go in `[timeseries] known_future`,
so that the leakage check doesn't count them.

The time series checks need no extra install. If the report says that statsmodels did not
load, one check is skipped with that advice and the rest run: `pip install statsmodels`.

## Clustering

There is no target. Every column that is not an identifier takes part, so the columns decide
what the groups are about. Ask the person what the groups should describe (behaviour, size,
region) and leave out the columns that don't belong, as in "Columns the person wants left out"
of `preparation.md`.

## Text: fine-tuning and retrieval

These two tasks read text, not rows of a table. The data is a folder of documents, a file with
one record for each line (JSON Lines), a table with a text column, or a list.

- **`finetune`:** examples that a language model will learn from. Each record is a prompt with
  its response, a chat (a list of messages with roles), or one text. Surveyor finds fields
  named `prompt`, `instruction`, `input` or `question`, with `response`, `output`,
  `completion` or `answer`; a field `messages`; or `text`, `content`, `body` or `document`.
  For other names, pass them.
- **`rag`:** documents that a system will search to answer questions. Pass the folder as it
  is. Surveyor reads text, Markdown, HTML, PDF, Word, PowerPoint, Excel, notebooks, code and
  configuration files, and counts what it could not read.

```
Shell:   surveyor scan tickets.jsonl --task finetune --prompt-field request --response-field reply --eval test.jsonl
Python:  surveyor.survey("tickets.jsonl", task="finetune", prompt="request", response="reply",
                         eval_data="test.jsonl")
```

```
Shell:   surveyor scan docs/ --task rag --queries questions.txt
Python:  surveyor.survey("docs/", task="rag", queries="questions.txt")
```

Three inputs make the survey say more, and each is worth one question to the person:

| Input | What it is | What it turns on |
|---|---|---|
| `queries` | questions people will ask, one for each line of a text file | `coverage.text_queries`: which questions have nothing close in the corpus |
| `topics` | subjects the corpus should cover, one for each line | the same check |
| `eval_data` | the set the model will be tested with | `text.contamination`: test records that are also in the training data |

Ask for example questions before a `rag` survey: "Do you have a list of questions people ask,
such as a search log or the help desk's frequent questions? Ten to a few hundred is enough."
Without them the survey still runs and that check is skipped. Do not write the questions
yourself: questions you invent test your guess, not their users.

Telling the two apart: if the model's weights will change, it is `finetune`. If the model stays
as it is and looks things up, it is `rag`. A person who wants both has two datasets, or one
dataset read two ways. Run two surveys.

`surveyor profile` reads tables. Skip it for a folder. For a JSON Lines file it shows the
field names, which is what you need to find the prompt and response fields.

The PDF reader and the exact token counter are in the extra `genai`
(`pip install 'data-surveyor[genai]'`). Without it, PDFs are counted as not read with the
reason `missing_extra`, and tokens are estimated.

## When to ask

Ask one question, with your best candidates, when:

- the goal names no target and the profile shows more than one plausible target,
- the goal fits two tasks (the rating case above),
- the target the person names is not a column in the data.

Do not ask when the person named the target and the task follows from it.

## Fields beyond the target

| Field | When to set it | Shell | Python |
|---|---|---|---|
| groups | several rows for one customer, patient, device or session | `--groups customer_id` | `groups="customer_id"` |
| time | the data has a date or time column that orders the rows. The model checks then test on later rows than they learn from | `--time order_date` | `time="order_date"` |
| horizon | forecasting: how many steps ahead | `--horizon 14` | `horizon=14` |
| positive label | two classes, and the person cares about one of them | `--positive-label yes` | `task={"type": "classification", "target": "y", "positive_label": "yes"}` |

Identifier columns need no flag. The profile finds them, and the checks leave them out.
