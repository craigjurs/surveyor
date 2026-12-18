# Schema inference

## In one sentence

Before any check runs, Surveyor works out what kind of thing each column holds, and you can overrule
it.

## Analogy

Someone hands you a box of unlabelled jars. You look, sniff and write labels: flour, sugar, salt.
You'll be right about most of them. The cook should still read the labels before baking.

## How Surveyor uses it

Every column gets one of nine types. The rules run in order and the first match wins.

| Type | Roughly, when |
|---|---|
| `empty` | There are no values |
| `constant` | There is one distinct value |
| `boolean` | There are two values, such as 0/1, yes/no or true/false |
| `datetime` | At least 95% of the values read as dates |
| `numeric_discrete` | Whole numbers with few distinct values, such as a star rating |
| `identifier` | Nearly every value is different, and it looks like a label or a running number |
| `numeric_continuous` | Other numbers |
| `text` | Five words or more on average, or 50 characters or more |
| `categorical` | Everything else |

The type decides which checks look at the column. Outliers are for continuous numbers, and rare
levels are for categories.

Two kinds of text look like numbers and are kept as text:

- **Leading zeros.** `02134` is a postcode. As a number it would become 2134.
- **Thousands separators.** `1,234` is a number to a person. Surveyor reports it and doesn't convert
  it, because in some countries it means 1.234. Set `io.thousands` if you know.

`quality.types` reports what got in the way: numbers stored as text, columns that mix numbers and
words, and one category spelled several ways (`Yes`, `yes `).

To see the types without running a check:

```bash
surveyor profile data.csv
```

In Python that is `surveyor.profile_data("data.csv")`.

To overrule one, use `--schema-override zip=categorical`, `schema={"zip": "categorical"}` in Python,
or a `[schema]` table in `surveyor.toml`.

## How to read the number

The score of `quality.types` depends on the share of columns with a problem: none scores 1, and 30%
or more scores 0. The note "low-cardinality integer: may be categorical" is a question for you. It
doesn't lower the score.

`surveyor profile` also suggests columns that could be a target, a time or a group. These are
guesses from names and values.

## Pitfalls

- **Codes look like numbers.** Store 12 and error code 404 are labels. Surveyor can't know that.
- **A short file hides IDs.** Text columns need at least 50 values before Surveyor calls them
  identifiers.
- **Types come from a sample of the values in big files.** Up to 100,000 values are read to judge
  text, and 1,000 to judge dates. Counts always use the whole column.
- **`03/04/2021` is ambiguous.** Surveyor sees that it's a date. It doesn't tell you whether it's
  March or April.

## Further reading

- SPEC-01 section 4.2 in `specs/01-profile-and-quality.md` has the exact rules.
- [Reference page for the type check](../checks/quality.types.md)
