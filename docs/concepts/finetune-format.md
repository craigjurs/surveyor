# The format of fine-tuning data

## In one sentence

Fine-tuning shows a language model thousands of examples of "given this, answer that", and the
model copies everything about them, including a missing answer, a leftover template field or
a habit of saying "I can't help with that".

## Analogy

Training a new colleague by giving them the folder of past replies to customers. If a tenth of
the letters in the folder still say "Dear {{ name }}", and another tenth end mid-sentence, the
colleague concludes that this is how letters are written here.

## How Surveyor uses it

Fine-tuning data comes in two shapes, and Surveyor reads both.

**Pairs.** A prompt and a response:

```json
{"prompt": "How do I reset the device?", "response": "Hold the button for five seconds."}
```

**Chats.** A list of messages, each with a role and a content:

```json
{"messages": [
  {"role": "system", "content": "You are a support assistant."},
  {"role": "user", "content": "How do I reset the device?"},
  {"role": "assistant", "content": "Hold the button for five seconds."}
]}
```

`text.finetune_format` marks these problems:

| Mark | Meaning |
|---|---|
| `missing_prompt`, `missing_response` | One half of a pair is empty |
| `invalid_roles` | A chat that does not follow the order: an optional system message first, then user and assistant in turn, ending with the assistant |
| `unknown_roles` | A role other than system, user or assistant |
| `empty_messages` | A message with no content |
| `placeholders` | A template field that was never filled, such as `{{ name }}` or `<PLACEHOLDER>` |
| `special_tokens` | Control marks of a model that got into the text, such as `<\|endoftext\|>` or `[INST]` |

**Why the order of roles matters.** The model learns to produce the assistant's turn. A chat
that ends on a user message has nothing to learn from at the end. Two user messages in a row
teach a pattern the model will not meet in use, and many training services refuse such a file.

**Why special tokens matter.** `<|endoftext|>` means "stop here" to a model. Written inside a
response, it teaches the model to stop in the middle, or it is cut by the training tool, which
may take the rest of the record with it.

**Refusals** are counted apart: responses that contain phrases such as "I'm sorry, but I
can't" or "As an AI language model". A few are fine if you want the model to decline some requests. Many
teach it to decline.

**The score** is 70% from the share of records with a format problem (1 at 0.5% or less, 0 at
10%) and 30% from the share of refusals (1 at 2% or less, 0 at 20%).

The check also reports the ratio of response length to prompt length. It is not scored. A
median near 0 means one-word answers. A very wide range means the examples don't agree on how
long an answer should be.

## How to read the number

- **`bad_share`:** records with at least one format problem. Most training tools reject or
  skip them, so this is also the share of data you would lose.
- **`by_problem`:** which kind. `invalid_roles` in every record means the whole export has the
  wrong shape, not that the data is bad.
- **`refusal_share`:** compare with how often you want the model to refuse.
- **`example_indexes`, `refusal_indexes`:** record numbers to open in your own file.

## Pitfalls

- **Formats differ between services.** Surveyor checks the common chat shape. Some services
  allow tool messages or several answers. Read the rules of the service you will use.
- **A placeholder may be meant.** Data that teaches a model to write templates has `{{ name }}`
  on purpose. Then the count is right and the conclusion is yours.
- **Refusals are found by a handful of English phrases.** A polite refusal in other words, or
  in another language, is not counted.
- **Good format is not good content.** A file can pass this check and teach wrong answers.
  Read a sample.

## Further reading

- Hugging Face, "Chat templates":
  <https://huggingface.co/docs/transformers/chat_templating>
- Zhou and others (2023), "LIMA: Less Is More for Alignment":
  <https://arxiv.org/abs/2305.11206>
- Reference page: [form of the training examples](../checks/text.finetune_format.md)
