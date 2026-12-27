# Personal data and secrets in text

## In one sentence

Personal data (often called PII, personally identifiable information) is anything in a text
that points to a particular person, a secret is anything that opens a door, such as a key or a
password, and both can come back out of a product that was built on the text.

## Analogy

Before a company archive is opened as a reading room, somebody goes through the folders and
takes out the payslips and the note with the alarm code. Nobody plans to publish them. But
once the room is open, any visitor can pull any folder.

## How Surveyor uses it

`text.pii` reads every record and looks for nine kinds of content. Each is found in two steps:
a pattern that finds candidates, and a test that throws out lookalikes.

| Kind | Pattern | Test that a candidate has to pass |
|---|---|---|
| Email address | `name@host.tld` | |
| Phone number | International form (`+` and 8 to 15 digits) or North American form | |
| Card number | 13 to 19 digits | The Luhn check digit, and the first digits of a card network |
| US social security number | `123-45-6789` | Number ranges that were never issued are rejected |
| Bank account (IBAN) | 2 letters, 2 digits, up to 30 more | The two check digits (remainder 1 when divided by 97) and the length for the country |
| IP address | Four numbers with dots, or the IPv6 form | Each number at most 255. A version number such as "v1.2.3.4" is not counted |
| Secret key | The fixed prefixes of well-known services, or the header of a private key | |
| Long random token | 32 or more letters and digits | High randomness, with digits, small and capital letters. A file path is not counted |
| Address with a password | `scheme://user:password@host` | |

**The Luhn check, by hand.** Take 4539 1488 0343 6467. From the right, double every second
digit, and subtract 9 from any result above 9. Add everything up. For a real card number the
sum ends in 0. A random 16-digit number passes this test 1 time in 10, which is why the first
digits are tested too.

**Why secrets are treated differently.** An email address in training data is a privacy
question, and the answer depends on your purpose and your right to use the data. A working key
is a security hole whatever your purpose. So:

- Any secret key or address with a password makes the check FAIL.
- For fine-tuning the failure **blocks**: the verdict is NO-GO. A language model can repeat
  its training text word for word.
- For retrieval it fails without blocking. The document can be taken out of the index
  afterwards, a trained model can't unlearn.

**What the report shows.** Counts for each kind, the share of records with any finding, the
numbers of the first 50 such records, and at most 3 masked examples for each kind, such as
`j**e.d*e@e*****e.c*m`. The report never holds a value as it was found.

**The score** is 1 when at most 0.1% of the records hold a finding and 0 at 5%.

**Names, places and dates** are not patterns. With the extra `pii` and a language model for
spaCy on the machine, the Presidio library counts them. These counts are shown and are not
part of the score, because a model that reads names is wrong more often than a check digit is.

## How to read the number

- **`record_share`:** the share of records with at least one finding.
- **`findings_by_type`:** how many of each kind. Start with `secret_key` and
  `url_credentials`.
- **`high_entropy_token`:** long random strings. Some are harmless identifiers, and some are
  keys of a kind the check does not know by name. Look at a few.

## Pitfalls

- **A found key is leaked, whatever you do with the text.** Withdraw it at the service that
  issued it. Deleting the record does not make it safe.
- **No finding is not a clean bill.** Names, addresses in running text, health details and
  customer numbers in a company's own format are not found by patterns.
- **Example values are counted.** A manual that shows a sample card number has a finding. The
  masked examples usually make this clear.
- **This is not legal advice.** Whether you may use personal data for training depends on the
  law that applies to you and on what the people were told. The check tells you the data is
  there.

## Further reading

- NIST Special Publication 800-122, "Guide to Protecting the Confidentiality of Personally
  Identifiable Information": <https://csrc.nist.gov/pubs/sp/800/122/final>
- Carlini and others (2021), "Extracting Training Data from Large Language Models":
  <https://arxiv.org/abs/2012.07805>
- OWASP Top 10 for LLM Applications, "Sensitive Information Disclosure":
  <https://genai.owasp.org/>
- Presidio, the library behind the optional name counts: <https://microsoft.github.io/presidio/>
- Reference page: [personal data and secrets](../checks/text.pii.md)
