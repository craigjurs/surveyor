# Events per variable

## In one sentence

Events per variable is the number of rows in the smallest class divided by the number of features.

## Analogy

With three dots you can draw any picture you like. With three hundred, the picture is in the dots.

## How Surveyor uses it

`target.sample_sufficiency` counts features the way a linear model would see them. A number is 1. A
category is its number of levels minus 1, up to 20. Text, dates and IDs don't count.

- **Classes:** rows of the smallest class for each feature. 20 or more scores 1, and 2 or fewer
  scores 0.
- **Numbers:** rows for each feature. 50 or more scores 1, and 5 or fewer scores 0.

The scale between them is logarithmic, so going from 2 to 4 counts as much as going from 10 to 20.

## How to read the number

`epv: 3.7` means that the smallest class has under 4 rows for each feature. You can raise it in two
ways: more rows of that class, or fewer features. Removing features that say little is usually
cheaper.

## Pitfalls

- **It's a rule of thumb.** The old advice was 10 events per variable. Later work shows that the
  number you need depends on how strong the signal is and how common the outcome is.
- **Tree models cope better than linear ones,** because they can ignore features.
- **A category with many levels counts for a lot.** The cabin and home town columns in the Titanic
  file use up 20 each.

## Further reading

- Peduzzi and others (1996), "A simulation study of the number of events per variable in logistic
  regression analysis", *Journal of Clinical Epidemiology* 49(12).
- Riley and others (2020), "Calculating the sample size required for developing a clinical prediction
  model", *BMJ* 368.
- Reference page: [rows for each feature](../checks/target.sample_sufficiency.md)
