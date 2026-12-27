# Broken text: encoding, mojibake and leftovers

## In one sentence

Text is stored as numbers, an encoding is the table that says which number is which
character, and when a file is written with one table and read with another, the letters
outside plain English turn into nonsense that a model will learn or retrieve as if it were
language.

## Analogy

A letter dictated over a bad phone line. The typist writes down what they hear: "crÃ¨me
brÃ»lÃ©e". Every word arrived, nothing is missing, and no one who reads it later can be sure
what was said.

## How Surveyor uses it

`text.validity` reads every record and marks five kinds of damage.

| Mark | What it is | Example |
|---|---|---|
| `empty` | Nothing, or only spaces | |
| `mojibake` | The typical pairs that appear when UTF-8 text is read as Windows-1252 | `cafÃ©` for `café`, `â€™` for `’` |
| `replacement_character` | The sign � that a program inserts for a byte it could not read | `na�ve` |
| `control_characters` | Invisible codes that don't belong in text | A bell or null byte in the middle of a sentence |
| `markup_residue` | More than 5% of the characters are tags, in a record that should be plain text | `<div><span>…` left from a web export |

Markup is expected in HTML, XML and code files, so those are not marked for it.

**Why it happens.** UTF-8, the encoding of nearly all text today, writes `é` as two bytes.
Windows-1252, an older table, reads the same two bytes as `Ã` and `©`. Each time a file is
opened with the wrong table and saved again, the damage is baked in. Twice gives `ÃƒÂ©`.

**The score** is 1 when at most 0.5% of the records are marked and 0 at 10%.

The check also counts records that mix writing systems, such as a sentence that is half Latin
and half Cyrillic letters (each at least 20% of the letters). This is reported and not scored:
it is normal in a multilingual corpus, and a sign of a faulty join in one that should be in a
single language.

## How to read the number

- **`bad_share`:** the share of records with at least one mark.
- **`by_problem`:** which kind. One kind in most marked records points to one cause.
- **`example_indexes`:** the numbers of the first marked records, to open in your own files.
  The report does not show their text.
- **Mojibake in a round share**, such as a quarter of the records: one of several sources was
  exported with the wrong encoding. Fix the export of that source.

## Pitfalls

- **Repair at the source.** Replacing `Ã©` with `é` by hand works for the pairs you thought
  of. Export again with UTF-8, or use a repair library such as `ftfy` on the damaged source,
  and survey again.
- **A replacement character is a loss.** The original byte is gone. Only the source can bring
  it back.
- **Not every odd character is damage.** Emoji, mathematical signs and other languages are
  valid text and are not marked.
- **Clean encoding is not clean content.** A record can be well encoded and be a cookie
  banner. `text.rag_corpus` looks for that kind of thing.

## Further reading

- Spolsky (2003), "The Absolute Minimum Every Software Developer Absolutely, Positively Must
  Know About Unicode and Character Sets":
  <https://www.joelonsoftware.com/2003/10/08/the-absolute-minimum-every-software-developer-absolutely-positively-must-know-about-unicode-and-character-sets-no-excuses/>
- The Unicode Consortium, "UTF-8, UTF-16, UTF-32 and BOM":
  <https://www.unicode.org/faq/utf_bom.html>
- ftfy, a library that repairs mojibake: <https://ftfy.readthedocs.io/>
- Reference page: [empty and broken text](../checks/text.validity.md)
