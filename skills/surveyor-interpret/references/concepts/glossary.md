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

**Category.** A group of checks with a common question: quality, target, coverage, information,
and temporal for a series over time.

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

## Are there groups?

**Clustering, cluster.** Sorting rows into groups of similar rows without being told the groups.
A cluster is one such group. Elsewhere:
[scikit-learn: Clustering](https://scikit-learn.org/stable/modules/clustering.html).

**K-means.** A clustering method that places `k` centres and gives each row to the nearest one.
You choose `k`. It likes round groups of similar size. Elsewhere:
[Wikipedia: K-means clustering](https://en.wikipedia.org/wiki/K-means_clustering).

**Hopkins statistic.** A number that says whether rows bunch together (towards 1) or are spread
evenly (about 0.5). Here: [Hopkins statistic](hopkins-statistic.md).

**Gap statistic.** A way to choose the number of groups by comparing your data with evenly
spread points. It can answer "one", which means no groups. Here: [gap
statistic](gap-statistic.md).

**Distance between rows of a mixed table.** How far apart two rows are when some columns are
numbers and some are categories. There are several ways to say it, and they can give different
groups. Here: [distances in tables with numbers and categories](mixed-data-distances.md).

**Silhouette.** A number from −1 to 1 that says how cleanly groups are separated. Above 0.5 is
clear. Here: [silhouette](silhouette.md).

**BIC (Bayesian information criterion).** A score for a model that rewards fit and charges for
every extra part. The number of groups with the lowest BIC is one of Surveyor's three counts.
Elsewhere:
[Wikipedia: Bayesian information criterion](https://en.wikipedia.org/wiki/Bayesian_information_criterion).

**Adjusted Rand index (ARI), cluster stability.** How far two groupings of the same rows agree:
1 is identical, 0 is chance. Surveyor compares groupings from two parts of the data. Here:
[cluster stability](cluster-stability.md).

## Can the series be forecast?

**Time series, panel.** Values of one thing in time order. A panel is many series in one table,
told apart by an ID column.

**Forecast horizon.** How many steps ahead you need the forecast. Everything else is judged
against it.

**Frequency, season length.** The step between two observations, and the number of steps after
which the pattern repeats: 7 for daily data with a weekly rhythm. Here: [frequency and
seasonality](frequency-and-seasonality.md).

**Trend, seasonality, remainder.** The slow drift of a series, the pattern that repeats every
season, and what is left. Here: [STL decomposition](stl-decomposition.md).

**Autocorrelation (ACF), lag.** How much a series looks like itself some steps earlier. The
number of steps is the lag. Elsewhere:
[Forecasting: Principles and Practice, 2.8](https://otexts.com/fpp3/acf.html).

**White noise.** A series with no pattern at all: each value is a fresh draw. Nothing in it can
be forecast beyond its average. Elsewhere:
[Forecasting: Principles and Practice, 2.9](https://otexts.com/fpp3/wn.html).

**Variance ratio.** The spread of the change over several steps, divided by what a random walk
would give. 1 means a random walk, well below 1 means noise around a steady path. Here:
[spectral entropy](spectral-entropy.md).

**Random walk.** A series where each value is the last one plus a fresh draw. It wanders, and
its best forecast is its last value. Share prices are the usual example. Its past wander looks
like a trend and isn't one. Here: [spectral entropy](spectral-entropy.md), which holds the test.
Elsewhere:
[Wikipedia: Random walk](https://en.wikipedia.org/wiki/Random_walk).

**Spectral entropy.** How much a series looks like noise, from 0 (one clean rhythm) to 1 (pure
noise). Here: [spectral entropy](spectral-entropy.md).

**Ljung-Box test.** A test of whether a series is white noise. A small p-value says it is not.
Here: [spectral entropy](spectral-entropy.md).

**Stationary, differencing.** A stationary series keeps returning to the same level.
Differencing replaces each value by its change from the one before, which steadies a series
that wanders. Here: [stationarity, ADF and KPSS](stationarity-adf-kpss.md).

**ADF test, KPSS test.** Two tests of whether a series is stationary, which start from opposite
assumptions. Here: [stationarity, ADF and KPSS](stationarity-adf-kpss.md).

**Naive, seasonal naive, drift.** The three simplest forecasts: the last value, the value one
season ago, and the last value plus the average change. Here: [MASE and
baselines](mase-and-baselines.md).

**MASE (mean absolute scaled error).** A forecast error divided by the error of a naive forecast,
so that 1 means "no better than naive". Here: [MASE and baselines](mase-and-baselines.md).

**Backtest, rolling origin, forward chaining.** Testing a forecast on the past by standing at
earlier dates and using only what was known then. Here: [rolling-origin
backtest](rolling-origin-backtest.md).

**Good practice for a forecasting project.** The order to work in once the data is ready: fix
the test first, start with the simple forecasts, choose models from what the data is like,
combine them and give a range. Here: [good practice for a forecasting
project](forecasting-good-practice.md).

**Intermittent demand, ADI, CV².** Demand with many zero periods. ADI is the average number of
periods between demands, and CV² says how much the sizes vary. Here: [intermittent
demand](intermittent-demand.md).

**Partial autocorrelation (PACF).** What a lag still tells you once the shorter lags are
accounted for. Sales that follow last week's sales also look like the sales of two weeks ago,
only because last week did. The PACF removes that echo. A single tall bar at lag 1 says
"yesterday is enough". Elsewhere:
[Forecasting: Principles and Practice, 9.5](https://otexts.com/fpp3/non-seasonal-arima.html).

**Outlier in a series (unusual value).** A value far from its neighbours in time once season
and level are taken out. It can be an event or an error. Here:
[unusual values in a time series](time-series-outliers.md).

**Structural break, regime.** A moment after which a series runs at a different level. A regime
is the stretch between two breaks. Here: [structural breaks](structural-breaks.md).

**Exogenous column, known in advance.** A column besides the target that a forecast could use.
It helps only if you know its value for the period you forecast. Here: [time
leakage](time-leakage.md).

**Cold start.** A series too short to test a forecast on, such as a product launched last
month.

## Is the text fit for a language model?

**Corpus, record.** A corpus is a collection of texts. A record is one of them: a document, a
prompt with its response, or a chat.

**Fine-tuning.** Training an existing language model further on your own examples, so that it
answers in your way. Here: [the format of fine-tuning data](finetune-format.md).

**RAG, retrieval.** Retrieval-augmented generation: a system that looks up passages in your
documents and gives them to a language model to answer from. Here:
[chunks and documents fit for retrieval](rag-chunking.md).

**Token.** The piece of text a language model reads, about three quarters of an English word.
Limits and prices of models are counted in tokens. Here: [chunking](rag-chunking.md).

**Chunk, overlap.** A passage of a few hundred tokens that a document is cut into for
retrieval. The overlap is the part that two neighbouring chunks share. Here:
[chunking](rag-chunking.md).

**Embedding, cosine similarity.** A text written as a list of numbers so that similar texts
get similar lists. Cosine similarity says how alike two such lists are, from 0 to 1. Here:
[embeddings](embeddings.md).

**TF-IDF, LSA.** A way to weigh words (rare words count more) and a way to compress the
weights into a few hundred numbers. Together they are Surveyor's built-in embedder. Here:
[LSA](lsa.md).

**Near duplicate, shingle, Jaccard similarity, MinHash.** A near duplicate is a text that
repeats another with small changes. Shingles are its runs of five words. Jaccard similarity is
the share of shingles two texts have in common. MinHash estimates it fast. Here:
[MinHash and near copies](minhash-lsh.md).

**PII, secret.** Personally identifiable information: content that points to one person, such
as an email address or a card number. A secret is a key or password. Here:
[personal data and secrets](pii-detection.md).

**Luhn check.** The sum test that tells a card number from a random row of digits. Here:
[personal data and secrets](pii-detection.md).

**Topic, topic entropy.** A topic is a group of records with similar wording. Topic entropy
says how evenly the records spread over the topics, from 0 to 1. Here:
[topics](topic-entropy.md).

**Query coverage, reference similarity, support depth.** The share of your expected questions
that have a record close by. The reference similarity is the bar for "close", measured on the
corpus itself. Support depth is how many records are close. Here:
[query coverage](query-coverage.md).

**Contamination.** Test records that are also in the training data, so that the test flatters
the model. Here: [contamination](contamination.md).

**Mojibake, encoding.** An encoding is the table that maps stored numbers to characters.
Mojibake is the nonsense, such as "cafÃ©", that appears when the wrong table is used. Here:
[broken text](text-encoding.md).

**Boilerplate.** Lines that repeat across documents, such as footers and legal notes. Here:
[chunking](rag-chunking.md).

**OCR.** Optical character recognition: turning a picture of a page into text. A scanned PDF
has no text until this is done.

**Refusal.** A response in which a model declines, such as "I'm sorry, but I can't help with
that". Here: [the format of fine-tuning data](finetune-format.md).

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
