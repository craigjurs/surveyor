# What went wrong when the rules met corpora with known answers

Each of these looked right on paper. Read them before you change a method.

## K-means cells are not topics

K-means delivers the number of cells it was asked for, of similar size, whatever the corpus
holds. One topic and ten topics both gave 32 cells with an entropy of 0.98 and a largest cell
of 6%. **Counting cells calls every corpus diverse.** What tells them apart is whether the
centres of the cells point the same way: median cosine 0.75 for one topic, 0.19 for ten. So
cells are joined when their centres agree (0.5 or more), and entropy is taken over the joined
topics.

The effective rank of the embedding goes the wrong way too (204 for one topic, 103 for ten):
a single topic spreads its small differences over many directions.

## Common words make topics of grammar

With every word counted, Dolly 15k grouped into "what is", "list of", "give me": the form of
the question. Without the common English words the topics are sports, film and geography. Top
terms that are all function words are the warning sign.

## A record's nearest neighbour is not a yardstick for a question

"A question is uncovered when it is further from the corpus than records are from each other"
compares a ten-word question with records of hundreds of words. The reference came out at
0.66 and 7 of 8 questions on covered topics fell below it. Compare like with like: cut pieces
of the length of a question out of the records and see how close those come to another
record.

## An embedder that ignores unknown words can't see an off-topic question

LSA drops words it has never seen. "How do I bake sourdough bread at home" becomes "home".
Multiply the similarity by the share of the question's words (by rarity, without function
words) that the corpus uses at all. Before this, 0 of 12 off-topic questions were caught.

A made-up corpus with a tiny vocabulary punishes natural questions for filler verbs. Test
query coverage on real text too.

## A test corpus that quotes the test questions

The concept pages were the real corpus for query coverage, and the new concept pages quoted
the off-topic test questions as examples. The questions then scored 0.74. When a corpus is
also documentation, check that it does not contain the probes.

## Scattered edits are not near copies

Changing every 20th word breaks a quarter of all five-word runs: Jaccard about 0.63, below the
limit of 0.8. A near copy as people make them has one passage changed. The helper
`with_near_dups` edits one run of neighbouring words.

For short records even one passage is too much: at 20 to 50 words, the limit of 0.8 finds 26%
of planted near copies, at 0.6 it finds 94% (proposal 0051).

## The table checks read the list of records as a table

Kind, source and metadata of the records looked like a table with a constant column and 99.5%
duplicate rows. In a text survey, checks that don't require text are skipped by the runner.

## A shortcut skipped a key

To save time, a text without a digit, `@` or `://` was not scanned. A key of capitals only,
in a text without digits, was missed (2 of 20). A shortcut before a security check needs the
check's own markers in it.

## Fields that belong to the prompt

Dolly showed 150 "prompts with answers that disagree". Some were one instruction ("Summarise
the passage") over different passages in a field `context`. A prompt is everything the model
is given. The 131 that remain are open requests ("give me a list of") with many good answers:
the measure can't tell a creative task from a contradiction, and the playbook says to look.

## Punctuation is a weak sign of truncation

"Does not end on a full stop" marks slides, cells, code, lists and one-word answers. Code,
configuration, workbooks and slides are left out. For short answers the share is still high
(15% in Dolly) and the concept page says so.
