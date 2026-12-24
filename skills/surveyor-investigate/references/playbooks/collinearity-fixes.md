# Collinearity fixes

## When to use

`info.conditioning` did not pass: numeric features nearly, or exactly, repeat each other in a
straight-line way. The evidence gives `condition_number` (null with `singular: true` when it is
infinite), `high_vif` and `dependency_sets`.

## Questions to answer

1. Will a linear model be used, or its coefficients be read? If not, this finding matters
   little.
2. Which features are exact combinations (`dependency_sets`), and why? A total with all its
   parts, shares that sum to 1, one value in two units?
3. Which features have a high VIF without an exact dependency?
4. Which of them can go without losing meaning?

## Steps

Confirm an exact dependency from the report.

```python
import numpy as np, pandas as pd
df = pd.read_csv(DATA)
cols = ["total", "part_a", "part_b"]                          # one entry of `dependency_sets`
x = df[cols].dropna().to_numpy(float)
x = (x - x.mean(0)) / x.std(0)
np.linalg.svd(x, compute_uv=False).round(6)                   # a last value of 0: exact
(df["total"] - df["part_a"] - df["part_b"]).abs().max()      # the suspected rule
```

See what a high VIF feature is made of.

```python
from sklearn.linear_model import LinearRegression
feature = "worst perimeter"                                   # top of `high_vif`
others = [c for c in NUMERIC if c != feature]
fit = LinearRegression().fit(df[others], df[feature])
pd.Series(fit.coef_ * df[others].std() / df[feature].std(), others).abs().nlargest(3)
```

See whether it harms the model that will be used.

```python
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
coefs = []
for seed in range(5):
    part = df.sample(frac=0.8, random_state=seed)
    model = make_pipeline(StandardScaler(), LogisticRegression(C=1e6, max_iter=5000))
    coefs.append(model.fit(part[NUMERIC], part[TARGET])[-1].coef_[0])
pd.DataFrame(coefs, columns=NUMERIC).std().nlargest(5)        # coefficients that swing
```

## What to report

- The dependency sets with the rule behind each, and the features with a VIF above 10.
- Whether the planned model type is affected.
- How much the coefficients of a plain linear model swing between samples (exploratory).

## Fix options

- **Use regularisation.** Ridge keeps all features and steadies the coefficients. Lasso also
  drops some. This is the usual cure for a linear model.
- **Drop one feature of each exact set.** Needed for a plain linear model, which otherwise has
  no single answer. Drop the one that the others explain, such as the total.
- **Combine features.** A ratio or a principal component in place of a group. Wrong when each
  coefficient has to be read by name.
- **Leave it.** Right for tree models. Say that feature importance is shared among the repeats.

## Stop when

Every dependency set has a rule and a decision, and you have said whether the planned model is
affected.
