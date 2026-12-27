# Time leakage

## In one sentence

Time leakage is a column that holds information from the moment you are forecasting, or from
after it, so that a model looks excellent in testing and has nothing to work with in use.

## Analogy

A betting slip filled in after the race. Every tip is right, and none of it helps you on
Saturday. A column such as "units shipped" in a table for forecasting "units ordered" is such a
slip: it is only known once the thing you want to forecast has happened.

## How Surveyor uses it

`ts.exogenous_leakage` looks at every numeric column besides the time, the series ID and the
target, and asks two questions.

**Does it give away the target of the same moment?** It measures how well the column alone
tells the target of the same row, on rows later than those it learned from (see [rolling-origin
backtest](rolling-origin-backtest.md)).

**Which of the two moves first?** It compares the step-to-step changes of the column with those
of the target, shifted against each other by up to one season, and finds the shift where they
match best.

| Flag | What was found | Result |
|---|---|---|
| `leak` | tells the same-moment target almost exactly (R² ≥ 0.98), and moves with it | blocking FAIL |
| `ahead_of_target` | its changes show what the target does later | counted |
| `tracks_level` | follows the level of the target closely, without matching its changes | counted |
| `lag_of_target` | repeats what the target did earlier | allowed |
| `known_future` | you named it in `[timeseries] known_future` | exempt |

A lag of the target is a fair feature: yesterday's sales are known today. The score is 0 with a
leak. Otherwise it falls with the number of counted columns and reaches 0 at three.

## How to read the number

- **`leak`:** remove the column, or find out which system writes it and when. Do not model
  until this is settled.
- **`ahead_of_target`:** too good to be true. Usually the column is written after the fact and
  stamped with the earlier time. Sometimes it is a real leading signal: check when it is known.
- **`tracks_level`:** often a running total or a second measure of the same thing.
- **`n_not_declared_known`:** columns that a model would need at forecast time. For each, ask:
  will I have this value for next month when I forecast next month?

## Pitfalls

- **Surveyor can't know when a value becomes known.** It sees shapes, not systems. A planned
  price is known in advance, and a realised price isn't, and both look the same in a table.
- **Calendar columns are fine.** Day of week and holidays are known for ever. Name them in
  `known_future` and they stop counting.
- **Time stamps of revised data hide leaks.** A figure first published in March and corrected in
  June, stored under March, tells a March forecast what was only known in June.
- **Rolling averages centred on the day** include tomorrow. Use windows that end today.
- **Only numeric columns are tested, and only one at a time.**

## Further reading

- Kaufman, Rosset, Perlich and Stitelman (2012), "Leakage in data mining: formulation,
  detection, and avoidance", *ACM Transactions on Knowledge Discovery from Data*.
- See also [leakage](leakage.md) for tables without a time order.
- Reference page: [exogenous leakage](../checks/ts.exogenous_leakage.md)
