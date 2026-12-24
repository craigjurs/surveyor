# Glossary

The statistical words that a Surveyor report uses, each in one or two plain sentences. "Here"
links go to the longer page in this folder. "Elsewhere" links go to a free outside source for
readers who want the full story.

If a word in a report is not on this page, look at the "Concepts" line of the check that used
it, or ask the agent that ran the survey to explain it.

## The report itself

**Check.** One measurement of the dataset with one question, such as "are there duplicate
rows?". Each check gives a score, a severity and a sentence. Here: [reading a
report](reading-a-report.md).

**Score.** A number from 0 to 1 that a check gives. 1 is as good as it gets and 0 as bad. Here:
[scoring](scoring.md).

**Severity.** The word next to a score: PASS, WARN, FAIL, INFO (measured, not judged), SKIPPED
or ERROR.

**Category.** A group of checks with a common question: quality, target, coverage, information.

**Rubric.** The table of weights that turns check scores into category scores and one overall
score. Each task has its own. Here: [scoring](scoring.md).

**Verdict.** GO, CAUTION or NO-GO for the dataset as a whole. A verdict is advice on whether to
start modelling, not a promise about the model.

**Confidence.** How much of the planned measurement stands behind a score. It falls when checks
were skipped or ran on a small sample.

**Blocking check.** A check whose failure makes the verdict NO-GO whatever the other scores
say. Target leakage is one.

**Anchor.** The two values at which a score reaches 1 and 0. Between them the score moves in a
straight line (a "ramp").

**Exploratory.** A number that an agent computed during an investigation, outside the package.
It was not tested or calibrated like a check, so read it as a hint.

## Data and columns

**Feature.** A column that a model may use to predict. Every column but the target, identifiers
and columns you left out.

**Target.** The column a model is to predict. Also called label or outcome.

**Task.** What kind of model is planned: classification (predict a class), regression (predict
a number), and others in later versions.

**Numeric, categorical, boolean.** The kinds of column. Numeric holds measurements. Categorical
holds names of groups, such as a colour or a country. Boolean holds yes or no. Here: [schema
inference](schema-inference.md).

**Cardinality.** The number of different values in a column. A column with as many values as
rows, such as an ID, has high cardinality. Here: [cardinality](cardinality.md).

**Missing value.** A cell without content. Here: [missing data](missing-data.md). Elsewhere:
[Wikipedia: Missing data](https://en.wikipedia.org/wiki/Missing_data).

**Outlier.** A value far from the rest of its column. It can be an error or a rare true case.
Here: [robust outliers](robust-outliers.md). Elsewhere:
[Wikipedia: Outlier](https://en.wikipedia.org/wiki/Outlier).

**Median and MAD.** The median is the middle value of a sorted column. The MAD (median absolute
deviation) is the typical distance from it. Both stay steady when a few values are extreme.
Elsewhere:
[Wikipedia: Median absolute deviation](https://en.wikipedia.org/wiki/Median_absolute_deviation).

**Standard deviation and variance.** Two measures of how widely the values of a column spread
around their mean. The variance is the standard deviation squared. Elsewhere:
[Wikipedia: Standard deviation](https://en.wikipedia.org/wiki/Standard_deviation).

**Sample.** A random part of the rows. Surveyor measures large tables on a sample and says so.
Here: [sampling large tables](sampling-large-tables.md).

**Seed.** A number that fixes the random choices, so that the same data gives the same report.

**Class imbalance.** One class of the target is much rarer than the others, such as 1% fraud.
Here: [class imbalance](class-imbalance.md).

## Can the target be learned?

**Model.** A rule that a computer learns from rows with a known target, to predict the target
of new rows.

**Baseline.** The simplest possible prediction: always the most frequent class, or always the
mean. A model is worth something only when it beats the baseline.

**Cross-validation, fold, out-of-fold.** The rows are cut into parts called folds, usually
five. A model learns on four and predicts the fifth, in turn. Each row is then predicted by a
model that never saw it. Those are the out-of-fold predictions. Here:
[cross-validation](cross-validation.md). Elsewhere:
[scikit-learn: Cross-validation](https://scikit-learn.org/stable/modules/cross_validation.html).

**Overfitting.** A model that learned the rows by heart. It is right on rows it has seen and
wrong on new ones. Elsewhere:
[Wikipedia: Overfitting](https://en.wikipedia.org/wiki/Overfitting).

**Leakage.** A feature that holds the answer, or was written after the answer was known. The
model looks excellent in testing and fails in use. Here: [leakage](leakage.md). Elsewhere:
[Wikipedia: Leakage (machine learning)](https://en.wikipedia.org/wiki/Leakage_(machine_learning)).

**ROC AUC.** A number from 0.5 to 1 for a model that tells two classes apart. It is the chance
that the model ranks a random positive row above a random negative one. 0.5 is guessing. Here:
[ROC AUC](roc-auc.md). Elsewhere:
[Wikipedia: Receiver operating characteristic](https://en.wikipedia.org/wiki/Receiver_operating_characteristic).

**R² (R squared).** For a model that predicts a number: the share of the target's variation
that the model explains. 0 is no better than the mean, 1 is perfect. Here:
[R squared](r-squared.md). Elsewhere:
[Wikipedia: Coefficient of determination](https://en.wikipedia.org/wiki/Coefficient_of_determination).

**Log loss (cross-entropy).** A penalty for predicted probabilities. Being sure and wrong costs
a lot, being unsure costs a little. Lower is better. Elsewhere:
[Wikipedia: Cross-entropy](https://en.wikipedia.org/wiki/Cross-entropy).

**Calibration.** Whether predicted probabilities can be taken at their word: of the rows that
get "80%", about 80% should be positive. Here: [calibration](calibration.md). Elsewhere:
[scikit-learn: Probability calibration](https://scikit-learn.org/stable/modules/calibration.html).

**Learning curve.** The quality of a model drawn against the number of rows it learned from. A
curve that still rises says more rows would help. Here: [learning curves](learning-curves.md).

**Events per variable.** The number of rows of the rarer class for each feature. A rule of
thumb for whether there are enough rows. Here:
[events per variable](events-per-variable.md).

**Label noise.** Wrong values in the target column. Rows that look the same and have different
labels are a sign of it.

**Adversarial validation.** A test of whether two tables differ: train a model to tell which
table a row came from. If it can, they differ. Here:
[adversarial validation](adversarial-validation.md).

## Does the data cover the cases?

**Coverage.** Whether the rows fill the range of situations that the model will meet, or leave
regions empty. Here: [coverage holes](coverage-holes.md).

**Hole.** A region inside the range of the data with no rows in it. A model has nothing to
learn from there and will guess.

**Dimension.** One direction in which rows can differ. A table with 10 numeric features has 10
dimensions. Here: [curse of dimensionality](curse-of-dimensionality.md). Elsewhere:
[Wikipedia: Curse of dimensionality](https://en.wikipedia.org/wiki/Curse_of_dimensionality).

**Sobol sequence, probe.** A way to place test points evenly in a space. Surveyor puts such
points (probes) into the range of the data and looks at how far each is from the nearest row.
Here: [Sobol sequences](sobol-sequences.md). Elsewhere:
[Wikipedia: Sobol sequence](https://en.wikipedia.org/wiki/Sobol_sequence).

**Discrepancy.** How unevenly points fill a space. Low means even. Here:
[discrepancy](discrepancy.md).

**Density.** How many rows lie near a point. Dense regions are well known to a model, thin ones
are not.

**Nearest neighbour.** The row that is closest to a given row or point, with all features taken
together.

**Category combination (cell).** One combination of values of two or more categorical columns,
such as "region North, product B". An empty cell is a case with no example. Here:
[category combinations](category-combinations.md).

## How much do the columns say?

**Correlation.** A number from -1 to 1 for how closely two numeric columns rise and fall
together along a straight line. 0 means no straight-line relation. Elsewhere:
[Wikipedia: Correlation](https://en.wikipedia.org/wiki/Correlation).

**Redundancy.** Two or more columns that say the same thing, such as a price in dollars and in
cents.

**Collinearity (multicollinearity).** Numeric features that can be computed from each other, or
nearly. It makes the coefficients of a linear model unstable and leaves tree models alone. Here:
[condition number and VIF](condition-number-and-vif.md). Elsewhere:
[Wikipedia: Multicollinearity](https://en.wikipedia.org/wiki/Multicollinearity).

**Condition number.** One number for how close the numeric features are to repeating each
other. Under 30 is fine, over 1,000 is severe. Here:
[condition number and VIF](condition-number-and-vif.md).

**VIF (variance inflation factor).** For one feature: how well the other features predict it.
Above 10, the feature adds little of its own. Elsewhere:
[Wikipedia: Variance inflation factor](https://en.wikipedia.org/wiki/Variance_inflation_factor).

**PCA (principal component analysis), direction.** A method that finds the directions along
which the rows differ most. A "direction" in a report is one such combined axis, not one
column. Here: [PCA and SVD](pca-and-svd.md). Elsewhere:
[Wikipedia: Principal component analysis](https://en.wikipedia.org/wiki/Principal_component_analysis).

**SVD (singular value decomposition).** The calculation behind PCA. Elsewhere:
[Wikipedia: Singular value decomposition](https://en.wikipedia.org/wiki/Singular_value_decomposition).

**Eigenvalue, explained variance.** The amount of the data's variation that lies along one
direction. "Explained variance" is that amount as a share of the total.

**Scree plot.** A chart of the share of variation in each direction, largest first. A steep
drop followed by a flat tail says that a few directions hold most of the data. Elsewhere:
[Wikipedia: Scree plot](https://en.wikipedia.org/wiki/Scree_plot).

**FAMD (factor analysis of mixed data).** PCA made to work for numeric and categorical columns
together. Here: [FAMD](famd.md). Elsewhere:
[Wikipedia: Factor analysis of mixed data](https://en.wikipedia.org/wiki/Factor_analysis_of_mixed_data).

**Effective rank.** The number of independent directions a table behaves as if it had. 30
columns with an effective rank of 7 say about 7 different things. Here:
[effective rank](effective-rank.md).

**Parallel analysis, noise floor.** A test of how many directions are real. The columns are
shuffled so that only chance is left, and a direction counts when it is stronger than the
shuffled ones. The level that chance reaches is the noise floor. Here:
[parallel analysis](parallel-analysis.md). Elsewhere:
[Wikipedia: Parallel analysis](https://en.wikipedia.org/wiki/Parallel_analysis).

**Marchenko-Pastur.** A formula for how large a direction can get by chance alone in a table of
pure noise. Surveyor uses it as a second opinion. Here: [Marchenko-Pastur](marchenko-pastur.md).
Elsewhere:
[Wikipedia: Marchenko-Pastur distribution](https://en.wikipedia.org/wiki/Marchenko%E2%80%93Pastur_distribution).

**Entropy.** A measure of uncertainty. A coin flip has 1 bit of it. A column that always holds
the same value has none. Elsewhere:
[Wikipedia: Entropy (information theory)](https://en.wikipedia.org/wiki/Entropy_(information_theory)).

**Bit, nat.** Two units of information, like metres and feet. One bit is the answer to one
yes-or-no question with even odds. One nat is about 1.44 bits.

**Mutual information.** How much knowing one column lowers the uncertainty about another. 0
means they have nothing to do with each other. Unlike correlation it also sees relations that
are not straight lines. Here: [mutual information](mutual-information.md). Elsewhere:
[Wikipedia: Mutual information](https://en.wikipedia.org/wiki/Mutual_information).

**Information coefficient.** Mutual information put on a scale from 0 to 1, so that it reads
like the size of a correlation.

**Relevant.** In `info.relevance`: the feature said more about the target than it did about
every one of 20 shuffled copies of the target. It means "more than chance", not "useful". Pure
noise passes about 1 time in 20.

**Permutation test (shuffle test).** A way to ask "could this be chance?". Shuffle one column
so that any real relation is destroyed, measure again, and repeat. If the real value is larger
than nearly all shuffled ones, it is unlikely to be chance. Elsewhere:
[Wikipedia: Permutation test](https://en.wikipedia.org/wiki/Permutation_test).

**Interval (90% interval).** A range around an estimate that shows how much it would move with
other rows. A wide interval means the number is not known well. Elsewhere:
[Wikipedia: Confidence interval](https://en.wikipedia.org/wiki/Confidence_interval).

**Bootstrap, half sample.** Two ways to get an interval: measure again on many random redraws
of the rows (bootstrap) or on many random halves. Elsewhere:
[Wikipedia: Bootstrapping (statistics)](https://en.wikipedia.org/wiki/Bootstrapping_(statistics)).

**mRMR (minimum redundancy, maximum relevance).** A ranking of features that prefers ones that
say much about the target and little that an earlier pick already said. Here: [mRMR](mrmr.md).

**Target information, cross-entropy bound.** The share of the target's uncertainty that a quick
model removes on rows it has not seen. The features carry at least that much. Here:
[cross-entropy bound](cross-entropy-bound.md).

## Kinds of model named in the advice

**Linear model.** A model that adds up the features, each times a weight. Simple to read, and
troubled by features that repeat each other. Elsewhere:
[scikit-learn: Linear models](https://scikit-learn.org/stable/modules/linear_model.html).

**Tree model, gradient boosting.** Models built from many yes-or-no questions on the features.
They cope with repeated features, mixed scales and relations that are not straight lines.
Elsewhere:
[scikit-learn: Ensembles](https://scikit-learn.org/stable/modules/ensemble.html).

**Regularisation (ridge, lasso).** A brake on the weights of a linear model that keeps them
steady when features repeat each other. Elsewhere:
[Wikipedia: Regularization (mathematics)](https://en.wikipedia.org/wiki/Regularization_(mathematics)).
