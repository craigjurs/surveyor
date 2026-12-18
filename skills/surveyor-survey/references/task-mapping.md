# From a goal to a task

Use this table to turn what the person says into a Surveyor task. Run `surveyor tasks --json`
(Python: `surveyor.tasks()`) to see which tasks the installed version supports. A task that is
listed there as "Not available in this version" cannot be scanned yet. Offer the `any` task for a
quality check in the meantime.

| The person says | Task | What you need from them |
|---|---|---|
| "predict churn", "will the customer cancel", "flag fraud", "which class", "yes or no" | `classification` | the target column |
| "predict the price", "estimate demand", "how much", "how long", a number to predict | `regression` | the target column |
| "forecast weekly sales", "next month's demand", values over time | `forecasting` | the time column, the target, how far ahead |
| "segment our customers", "find groups", no target | `clustering` | nothing |
| "fine-tune a model on our tickets", "train on these conversations" | `finetune` | the text fields |
| "chatbot over our docs", "search our knowledge base", "question answering on these files" | `rag` | the documents, example questions |
| "is this data clean?", "check the quality", no model in mind | `any` | nothing |

## Telling classification from regression

Look at the target column in the profile, not only at the words the person used.

- A target with a few distinct values (yes/no, three plan names, a 1 to 5 rating used as labels) is
  a **classification** target.
- A target that is a measured or counted number with many distinct values is a **regression** target.
- A number with few distinct values, such as a 1 to 5 rating, can be either. Ask which one the
  person means: "predict the exact rating" is regression, "predict whether it is 4 or more" is
  classification on a column they still have to make.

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
| time | the data has a date or time column that orders the rows | `--time order_date` | `time="order_date"` |
| positive label | two classes, and the person cares about one of them | `--positive-label yes` | `task={"type": "classification", "target": "y", "positive_label": "yes"}` |

Identifier columns need no flag. The profile finds them, and the checks leave them out.
