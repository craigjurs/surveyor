---
spec_id: SPEC-00
title: Foundation - package, check contract, runner, report, test kit
version: 3.4.0
status: Approved
depends_on: []
last_updated: 2026-12-26
---

# SPEC-00 Foundation

## 1. Purpose

Build the frame that every later phase plugs into: the package layout, the check contract, the
runner, the scoring core, the report format, the command-line tool, the synthetic test kit and
the calibration harness. At the end of this phase one placeholder check runs end to end and
appears in JSON and HTML reports.

This phase matters most. Every later check uses the interfaces defined here, so changes to them
later are MAJOR changes.

## 2. Scope

**In scope:** repository layout, packaging, CI, the `Check` base class and registry,
`SurveyContext`, `CheckResult`, the runner, score helpers, aggregation, report models, JSON and
HTML renderers, CLI skeleton, configuration loading, deterministic randomness, synthetic data
kit skeleton, calibration harness skeleton, traceability script.

**Out of scope:** real data checks (Phase 1 onward), task rubrics (Phase 2).

## 3. Requirements

### Repository and packaging

- **R-00.1** The repository uses a `src/` layout with import package `surveyor`.
- **R-00.2** The PyPI distribution name is `data-surveyor`, because `surveyor` and
  `python-surveyor` are already taken on PyPI. The import name stays `surveyor` and the CLI
  command is `surveyor`. Before the first release, check that `data-surveyor` is still free; if
  not, raise a proposal (fallback: `surveyor-ds`).
- **R-00.3** Python 3.10, 3.11 and 3.12 are supported. Build backend: `hatchling`.
- **R-00.4** Core runtime dependencies are limited to: `numpy>=1.23`, `pandas>=1.5`,
  `scipy>=1.11`, `scikit-learn>=1.3`, `statsmodels>=0.14`, `pydantic>=2.5`, `typer>=0.20`,
  `jinja2>=3.1`, `tomli>=2.0; python_version<"3.11"`. Anything else is an optional extra
  (section 5.3). `import surveyor` does not import statsmodels: it is loaded when a time
  series check runs.
- **R-00.5** The package ships a `py.typed` marker and passes `mypy --strict` on `src/`.
- **R-00.6** `ruff check` and `ruff format --check` pass with the configuration in 4.12.
- **R-00.7** GitHub Actions CI runs lint, type check, and tests on Ubuntu and macOS for Python
  3.10 to 3.12. CI never needs network access except to install packages.

### Check contract

- **R-00.8** Every check subclasses `surveyor.core.check.Check` and defines the class
  attributes `id`, `version`, `category`, `title`, `applies_to`, `requires`, `explanation`,
  and `blocking`.
- **R-00.9** `Check.run(ctx)` returns exactly one `CheckResult`. It never mutates `ctx.data`.
- **R-00.10** Checks register with the `@register_check` decorator. Third-party checks register
  through the entry point group `surveyor.checks`.
- **R-00.11** Check IDs are unique, lowercase, dot-separated (`<family>.<name>`), and match
  the regex `^[a-z]+(\.[a-z0-9_]+)+$`. The family is a short prefix from the fixed list `meta,
  quality, target, coverage, info, cluster, ts, text`; it groups checks for humans and need not
  equal the check's `category` (for example `ts.gaps` has category `temporal`). Registering a
  duplicate ID or an unknown family raises `RegistryError`.

### Runner

- **R-00.12** `surveyor.survey(...)` runs every enabled check whose `applies_to` contains the
  declared task and whose `requires` are met. Checks that do not apply are recorded as
  `SKIPPED` with a reason.
- **R-00.13** An exception inside a check never stops the run. The runner records an `ERROR`
  result with the exception type and message (no stack trace in the report; the trace goes to
  the log at DEBUG level). Cell values in the message are replaced by `<redacted>`: first every
  text or whole-number cell value of three or more characters, then any other quoted text that is
  not a column name. The DEBUG log has the redacted message and the stack frames.
- **R-00.14** The runner times each check and stores the time in `runtime_s`.
- **R-00.15** The runner accepts `on_check_start(check_id)` and
  `on_check_end(result)` callbacks for progress display (used by the CLI now and the app in
  Phase 8).
- **R-00.16** Checks run in a stable order: sorted by `(category_order, id)` where category order
  is `quality, target, coverage, information, temporal, text, other`.

### Determinism

- **R-00.17** All randomness comes from one `numpy.random.Generator` built from `config.seed`
  (default `0`). Each check receives its own child generator from
  `SeedSequence(seed).spawn()`, keyed by a stable hash of the check ID, so adding a check never
  changes another check's random stream.
- **R-00.18** Same data + same config + same versions gives a byte-identical report after
  removing the fields `generated_at` and every `runtime_s`.

### Scores and aggregation

- **R-00.19** Every score is a float in [0, 1] where 1 is best, or `None` for SKIPPED and ERROR
  results.
- **R-00.20** Default severity bands: score ≥ 0.80 is `PASS`, 0.50 to < 0.80 is `WARN`,
  < 0.50 is `FAIL`. Checks may set `INFO` when they only describe the data (score `None`).
- **R-00.21** Aggregation follows section 4.7 exactly.

### Report

- **R-00.22** A `Report` serialises to JSON that validates against the shipped JSON Schema
  `surveyor/report/schema/report-1.0.json`, generated from the pydantic models.
- **R-00.23** Reports never contain raw data rows or raw cell values from text or identifier
  columns. Evidence holds aggregates only (counts, rates, quantiles, column names, category
  labels with counts). Category labels with fewer than `privacy.min_label_count` (default 5)
  rows are replaced by `"<rare>"` in evidence. One exception: the figures of a single time
  series show its values (SPEC-05 4.3). `privacy.show_series_values` (default `true`) turns
  them off, and they are never drawn for a table of many series.
- **R-00.24** The HTML report is one self-contained file (inline CSS, no external requests) that
  opens in a browser with no network.

### CLI

- **R-00.25** `surveyor scan PATH` runs a survey and writes `surveyor-report.json` and
  `surveyor-report.html` to `--out` (default current directory).
- **R-00.26** `surveyor checks list` prints all registered checks with ID, version, category
  and which tasks they apply to.
- **R-00.27** `surveyor explain CHECK_ID` prints the check's explanation.
- **R-00.28** Exit codes: `0` success; `1` the run finished with `--fail-under` and the overall
  score is below it, is `null`, or has the verdict `INCOMPLETE`; `2` usage or input error; `3` internal error.

### Test kit and calibration

- **R-00.29** `surveyor.testing.synth` provides seeded generators for clean data and planted
  flaws (section 4.10). It is part of the installed package so users can test their own checks.
- **R-00.30** `benchmarks/` holds a calibration harness that runs from
  `python -m benchmarks.run` (see SPEC-CAL).
- **R-00.31** `scripts/trace.py` implements the traceability rules in `specs/README.md`.

### Agent interface (added in 1.1.0, proposal 0001)

The skill suite (SPEC-07) drives the package through the CLI and reads its JSON. These
requirements make that reliable.

- **R-00.32** Every CLI command accepts `--json`. With `--json`, the command writes exactly one
  JSON document to stdout and nothing else (logs and progress go to stderr). Without it, output
  is human-readable.
- **R-00.33** `surveyor scan PATH --json` prints the full report JSON to stdout (in addition to
  any files requested with `--out`/`--format`). `--quiet` suppresses progress on stderr.
- **R-00.34** With `--json`, errors are printed as
  `{"error": {"code": "<CODE>", "message": "...", "hint": "...", "details": {...}}}` with the
  exit codes from R-00.28. Codes are a fixed, documented list in `surveyor/core/errors.py`
  (for example `INPUT_NOT_FOUND`, `UNSUPPORTED_FORMAT`, `MISSING_EXTRA`, `TARGET_NOT_FOUND`,
  `INVALID_TASK`, `CONFIG_ERROR`, `INTERNAL`). Hints say what to do next in one sentence.
- **R-00.35** `surveyor checks list --json` returns, per check: `id`, `version`, `category`,
  `title`, `applies_to`, `requires`, `blocking`, `explanation`, `investigate`, and its config keys
  with defaults. `surveyor explain ID --json` returns the same object for one check.
- **R-00.36** `surveyor tasks --json` returns every task type with its required and optional
  `TaskSpec` fields, a one-line description, and the rubric's category weights.
- **R-00.37** `surveyor schema --json` prints the current report JSON Schema;
  `surveyor version --json` prints package, rubric and report schema versions.
- **R-00.38** `Check` gains an optional class attribute `investigate: ClassVar[tuple[str, ...]]
  = ()` listing investigation playbook slugs (SPEC-07 4.4). It is copied into
  `CheckResult.investigate: list[str]`. This is additive: if Phase 0 is not yet merged, include it
  in report schema 1.0; otherwise bump the report schema minor version.

### Machine check (added in 3.2.0, proposal 0029)

- **R-00.39** At the start of a survey, Surveyor multiplies one fixed 3000 by 5 matrix with one
  fixed 5 by 256 matrix twice: with `a @ b` and with a plain sum. If the largest difference is
  above 1e-9, `report.dataset.warnings` gets: "This machine multiplies matrices wrongly (NumPy X
  with OpenBLAS on this processor). Surveyor's own numbers avoid the fault, but checks that fit
  models may be affected, and so may your own work. Use NumPy 1.26 or later, or set
  OPENBLAS_CORETYPE=SKYLAKEX before Python starts." The confidence of the checks that fit
  models (`target.signal`, `target.leakage`, `target.learning_curve`, `coverage.reference`) is
  then at most 0.5 in that survey. Surveyor's own matrix products don't use BLAS (ADR-0021).

## 4. Design and algorithms

### 4.1 Repository layout

```
surveyor/                       # repo root
├── pyproject.toml
├── README.md
├── LICENSE                     # keep the repo's existing licence; if none, Apache-2.0
├── CHANGELOG.md                # package changelog (Keep a Changelog format)
├── specs/                      # these documents (seeds)
│   ├── README.md
│   ├── CHANGELOG.md            # spec changelog
│   ├── proposals/
│   └── *.md
├── docs/
│   ├── adr/                    # architecture decision records
│   ├── concepts/               # one page per method (synced into the interpret skill, SPEC-07)
│   └── checks/                 # generated reference pages, one per check
├── reviews/                    # phase review packets (phase-N-review.md)
├── src/surveyor/
│   ├── __init__.py             # exports survey, Report, TaskSpec, SurveyConfig, __version__
│   ├── py.typed
│   ├── _version.py
│   ├── api.py                  # survey()
│   ├── config.py               # SurveyConfig and loaders
│   ├── core/
│   │   ├── check.py            # Check, Explanation, Severity, CheckResult
│   │   ├── context.py          # SurveyContext, ColumnSchema placeholder
│   │   ├── registry.py         # register_check, get_registry, entry points
│   │   ├── runner.py           # Runner
│   │   ├── scoring.py          # ramp, blend, severity_from_score, aggregate
│   │   ├── rng.py              # child generator derivation
│   │   └── errors.py
│   ├── checks/
│   │   ├── __init__.py         # imports submodules so decorators run
│   │   └── _placeholder.py     # Phase 0 only: meta.row_count
│   ├── report/
│   │   ├── models.py           # Report and friends
│   │   ├── json_io.py
│   │   ├── html.py
│   │   ├── templates/report.html.j2
│   │   └── schema/report-1.0.json
│   ├── cli/main.py             # typer app
│   └── testing/
│       ├── __init__.py
│       ├── synth.py            # generators and planted flaws
│       └── asserts.py          # assert_detects, assert_no_false_alarm
├── tests/
│   ├── conftest.py
│   ├── unit/
│   └── integration/
├── benchmarks/
│   ├── __init__.py
│   ├── run.py
│   ├── manifest.toml
│   └── results/                # gitignored except committed summary files
└── scripts/trace.py
```

### 4.2 Core types

```python
class Severity(str, Enum):
    PASS = "pass"; WARN = "warn"; FAIL = "fail"
    INFO = "info"; SKIPPED = "skipped"; ERROR = "error"

class Explanation(BaseModel, frozen=True):
    what: str          # what the check measures, 1-3 plain sentences
    why: str           # why it matters for model building
    bad_means: str     # what a low score means in practice
    analogy: str       # one everyday analogy
    learn_more: list[str] = []   # concept doc slugs, e.g. ["discrepancy", "sobol"]

class CheckResult(BaseModel):
    check_id: str
    check_version: str
    category: str
    title: str
    score: float | None            # [0,1] or None
    severity: Severity
    confidence: float              # [0,1]; how much to trust the score
    blocking: bool                 # copied from the check; True only matters on FAIL
    summary: str                   # one dynamic sentence, e.g. "12.4% of cells are missing."
    evidence: dict[str, JSONValue] # aggregates only (R-00.23)
    recommendations: list[str]
    explanation: Explanation
    investigate: list[str] = []    # playbook slugs for the skill suite (R-00.38)
    skipped_reason: str | None = None
    error: str | None = None       # "ValueError: ..." for ERROR results
    runtime_s: float = 0.0
```

`JSONValue` is a recursive alias of `None | bool | int | float | str | list | dict`. Floats in
evidence are rounded to 6 significant figures before serialisation so reports are stable across
platforms. NaN and infinity become `null` with a sibling key `<name>_note` saying why.

### 4.3 Check base class

```python
class Check(ABC):
    id: ClassVar[str]
    version: ClassVar[str]                 # semver
    category: ClassVar[str]                # one of CATEGORIES
    title: ClassVar[str]
    applies_to: ClassVar[frozenset[TaskType]]   # Phase 0: TaskType defined with ANY only
    requires: ClassVar[frozenset[Requirement]]  # e.g. {"target"}, {"time"}, {"text"}, {"numeric>=2"}
    explanation: ClassVar[Explanation]
    blocking: ClassVar[bool] = False
    config_defaults: ClassVar[Mapping[str, JSONValue]] = {}   # settings it accepts, with defaults

    @abstractmethod
    def run(self, ctx: SurveyContext) -> CheckResult: ...

    # helpers every check uses
    def result(self, *, score, summary, evidence, confidence=1.0,
               recommendations=(), severity=None) -> CheckResult: ...
    def skip(self, reason: str) -> CheckResult: ...
    def info(self, *, summary, evidence) -> CheckResult: ...
    def params(self, ctx) -> dict: ...     # defaults overlaid with the user's values
```

`result()` fills `check_id`, `version`, `category`, `title`, `explanation`, `blocking`, clamps the
score to [0,1], and sets severity with `severity_from_score` unless given. It also accepts
`blocking: bool | None = None`: a check whose class attribute is `blocking = True` may pass
`blocking=False` for a particular result (for example, a failure that is blocking for one task
but not another). A check whose class attribute is `False` can never return a blocking result.

`Requirement` strings in Phase 0: `"target"`, `"time"`, `"text"`, `"numeric>=N"`,
`"categorical>=N"`, `"rows>=N"`. `SurveyContext.meets(req)` evaluates them. Later phases may add
requirement strings (MINOR change).

`TaskType` is a string enum. Phase 0 defines `ANY = "any"` and the full list from SPEC-02 as
values so later phases do not change the enum's shape:
`any, classification, regression, clustering, representation, forecasting, finetune, rag`.
A check with `ANY` in `applies_to` runs for every task.

### 4.4 Survey context

```python
@dataclass
class SurveyContext:
    data: pd.DataFrame                 # read-only by convention; checks copy before changing
    task: TaskSpec                     # Phase 0: minimal TaskSpec(type=ANY)
    config: SurveyConfig
    schema: dict[str, ColumnSchema]    # filled by Phase 1 profiler; Phase 0 uses dtype only
    rng_for: Callable[[str], np.random.Generator]   # rng_for(check_id)
    cache: SharedCache                 # computed-once artefacts (scaled matrix, CV preds, ...)
    reference: pd.DataFrame | None = None   # optional deployment data (SPEC-03)
    sample_index: np.ndarray | None = None  # row positions of the analysis sample
    total_rows: int | None = None           # population size when the source sampled (SPEC-09)
    sample_fraction: float = 1.0            # 1.0 unless the source sampled (SPEC-09)

    def sample(self, max_rows: int, key: str) -> pd.DataFrame: ...
```

`SharedCache.get_or_compute(key, fn)` stores values for the duration of one survey. Keys are
documented constants in `surveyor/core/cache_keys.py` so phases share artefacts (for example
SPEC-04 reuses SPEC-02 cross-validated predictions).

`ctx.sample(max_rows, key)` returns the full frame if it has at most `max_rows` rows; otherwise a
simple random sample without replacement drawn with `rng_for("sample:" + key)`. The same key
always gives the same sample within a run. Checks that sample must put
`{"sampled": true, "sample_rows": k, "total_rows": n}` in evidence.

### 4.5 Registry

- `register_check(cls)` validates the class attributes (R-00.8, R-00.11) and stores the class.
- `get_registry()` loads built-in checks by importing `surveyor.checks`, then loads entry points
  in group `surveyor.checks` once. A failing plugin is logged as a warning and skipped.
- `registry.select(task, enabled, disabled)` returns check classes in the order of R-00.16.

### 4.6 Score helpers (`core/scoring.py`)

```python
def ramp(x: float, good: float, bad: float, *, higher_is_better: bool = True) -> float:
    """1.0 at `good`, 0.0 at `bad`, linear between, clamped. Works in either direction
    (good < bad or good > bad). If good == bad, returns 1.0 if x is on the good side else 0.0.
    `higher_is_better` names the good side and is used only then; each check passes its own."""

def log_ramp(x, good, bad, *, higher_is_better=True):   # ramp applied to log10 of positive x, good and bad
def blend(parts: Sequence[tuple[float, float]]) -> float:   # weighted mean of (score, weight)
def worst(*scores) -> float:  # min of non-None scores
def severity_from_score(score, pass_at=0.80, warn_at=0.50) -> Severity
```

Every check documents its raw metrics and the exact `ramp` calls that map them to a score. These
`good` and `bad` anchors are the main thing calibration tunes; each is a config key so they can
be tuned without code edits (see 5.2).

### 4.7 Aggregation

Given results for one task and a rubric (Phase 0 rubric: the six categories in SPEC-02 4.2 weigh
1.0, `other` weighs 0, and every check weighs 1.0):

1. **Check eligibility.** Only results with a non-None score count. INFO, SKIPPED and ERROR
   results do not count.
2. **Category score** = weighted mean of eligible check scores in that category, using the
   rubric's check weights. A category with no eligible checks gets `None`.
3. **Overall score** = weighted mean of non-None category scores using the rubric's category
   weights, renormalised over categories that are present. A category that the task's rubric
   does not list has weight 0: its checks still appear in the report (with category scores)
   but do not affect the overall score.
4. **Confidence** of a category = weighted mean of its checks' confidences. Overall confidence =
   weighted mean of category confidences × coverage factor, where the coverage factor is the
   sum of weights of present categories divided by the sum of all category weights in the
   rubric. So a report missing half its categories says so.
5. **Blocking rule.** If any result has `blocking=True` and severity `FAIL`, the overall score
   is capped at 0.49 and the verdict is NO-GO.
6. **Grade.** A ≥ 0.90, B ≥ 0.80, C ≥ 0.65, D ≥ 0.50, F < 0.50.
7. **Verdict.** GO if overall ≥ 0.80, no blocking failure, and no scored check below 0.30. NO-GO if
   overall < 0.50 or a blocking failure. Otherwise CAUTION. The report names the checks below 0.30
   that kept the verdict from being GO. A check that its spec caps at WARN (`Check.warns_only`)
   does not keep the verdict from GO, whatever its score, as long as its severity is not FAIL
   (proposal 0035).
8. **Errors.** If more than 25% of selected checks returned ERROR, the verdict becomes
   `INCOMPLETE` and the grade is `null`.
9. **Nothing scored.** If no category has a score, the overall score and grade are `null` and the
   verdict is `INCOMPLETE`, unless a blocking check failed.

The rubric applied is recorded in the report with its version.

### 4.8 Report model

```python
class DatasetInfo(BaseModel):
    n_rows: int; n_columns: int
    columns: list[ColumnInfo]          # name, dtype, inferred type (Phase 1), missing rate
    fingerprint: str                   # see below
    source: str | None                 # file name only, never full path
    # SPEC-01 adds: warnings: list[str], schema_overrides: dict[str, str]

class Report(BaseModel):
    schema_version: str                # "1.0" in Phase 0; additive changes bump the minor
                                       # number, breaking changes the major (see 4.8 note)
    surveyor_version: str
    rubric_version: str
    generated_at: datetime             # UTC, ISO 8601
    seed: int
    task: TaskSpec
    config_digest: str                 # sha256 of canonical JSON of the effective config
    dataset: DatasetInfo
    results: list[CheckResult]
    category_scores: dict[str, CategoryScore]   # score, confidence, n_checks, weight
    overall: OverallScore              # score, confidence, grade, verdict, blocking_failures
    environment: dict[str, str]        # python, numpy, pandas, scipy, sklearn versions, platform
```

**Fingerprint**: `sha256` over (column names and dtypes as canonical JSON) + the 64-bit value of
`pd.util.hash_pandas_object(df, index=False).sum()` modulo 2**64 written as decimal. It lets a
reviewer confirm two reports came from the same data without storing the data.

Report schema versioning: each schema version has its own committed file
`report-<version>.json`; old files are kept so old reports can still be validated. Readers accept
any report whose major version they know and ignore unknown fields.

The JSON Schema file is generated by `python -m surveyor.report.models --write-schema` and
committed. A test fails if the committed schema differs from the generated one.

### 4.9 HTML report

Jinja2 template, inline CSS only, light and dark themes via `prefers-color-scheme`. Sections:

1. Header: dataset name, task, overall score as a large number, grade, verdict badge, confidence.
2. Blocking failures (if any) in a red panel at the top.
3. Category table: score bar, confidence, number of checks.
4. Check list grouped by category: severity icon, title, score, summary. Each row expands
   (HTML `<details>`) to show the explanation (what, why, bad_means, analogy), recommendations
   and evidence as a formatted table.
5. Footer: versions, seed, fingerprint, config digest.

Charts are optional. If `matplotlib` is installed (extra `viz`), checks may attach figures
through `evidence["_figures"]`: a list of `{"title", "kind", "data"}` specs. The HTML renderer
draws them as inline SVG (matplotlib `svg` backend). The JSON keeps the spec, not the image.
Without matplotlib the renderer shows the figure data as a table. Phase 0 implements the
mechanism; later phases add figures.

Three optional keys of a figure: `data["markers"] = false` draws lines without a dot on every
point. A scatter series may carry `"size"`, one marker area for each point.
`data["annotations"]` is a list of `{"x", "y", "text"}` written into the plot. A figure may
have up to 10 series.

### 4.10 Synthetic test kit (`surveyor.testing.synth`)

All functions take `seed: int` and return a new DataFrame (they never modify inputs).

Phase 0 delivers:

```python
make_tabular(n=1000, n_numeric=5, n_categorical=2, n_classes=2, task="classification",
             signal=1.0, seed=0) -> tuple[pd.DataFrame, str]   # returns frame and target name
```

Numeric features are standard normal with a random correlation matrix (eigenvalues drawn from
Uniform(0.5, 1.5), random orthogonal rotation). Categorical features have 3 to 5 levels with
Dirichlet(α=5) proportions. Target: a linear score `s = X @ w * signal + noise` (w ~ N(0,1),
noise ~ N(0,1)); classification uses quantile cut points of `s` into `n_classes` equal classes;
regression uses `s` directly.

Planted-flaw functions (Phase 0 defines signatures and implements the ones marked ✓; the rest
are implemented in the phase that first needs them):

| Function | Flaw | Phase |
|---|---|---|
| `with_missing(df, rate, cols=None, pattern="mcar", driver=None)` | missing values, MCAR / MAR / MNAR | 0 ✓ |
| `with_duplicates(df, rate, ignore_cols=None)` | exact duplicate rows | 0 ✓ |
| `with_outliers(df, rate, cols=None, magnitude=8.0)` | extreme values | 1 |
| `with_constant(df, n_cols=1, quasi=False)` | constant or 99% constant columns | 1 |
| `with_mixed_types(df, col, rate)` | numbers stored as strings, mixed with text | 1 |
| `with_leakage(df, target, kind="copy"|"noisy_copy"|"post_event")` | target leakage | 2 |
| `with_imbalance(df, target, minority_share)` | class imbalance | 2 |
| `with_label_noise(df, target, rate)` | flipped labels | 2 |
| `with_random_labels(df, target)` | no signal at all | 2 |
| `with_hole(df, cols, center, radius)` | empty region inside the data | 3 |
| `with_cluster(df, cols, center, share)` | over-dense region | 3 |
| `with_redundant(df, n, noise=0.01)` | near-copies of existing columns | 4 |
| `with_noise_features(df, n)` | pure noise columns | 4 |
| `make_blobs_frame(...)`, `make_uniform_frame(...)` | clustered and structure-free data | 5 |
| `make_series(n, freq, season, trend, noise, seed)` and `with_ts_gaps`, `with_breaks` | time series | 5 |
| `make_corpus(...)`, `with_near_dups`, `with_pii`, `with_boilerplate` | text | 6 |

`surveyor.testing.asserts`:

```python
assert_detects(check_id, clean_df, flawed_df, task=..., max_score=0.5, **survey_kwargs)
assert_no_false_alarm(check_id, clean_df, task=..., min_score=0.8, **survey_kwargs)
assert_monotone(check_id, ladder: list[pd.DataFrame], task=..., min_spearman=0.9)
```

`assert_monotone` checks that the score falls as the flaw grows: Spearman correlation between
ladder position and score ≤ −`min_spearman`.

### 4.11 Placeholder check (Phase 0 only)

`meta.row_count` (category `quality`, applies to ANY): score = `ramp(n_rows, 1000, 30)`; evidence
`{"n_rows": n, "n_columns": p}`. Phase 1 replaces it with `quality.size` and deletes this check.

### 4.12 Tooling configuration

- ruff: line length 100, target `py310`, rules `E,F,W,I,B,UP,SIM,RUF,NPY,PD` (ignore `PD901`).
- mypy: `strict = true` for `src/`; tests are not type checked strictly.
- pytest: `--strict-markers`, register markers `req(id)`, `slow`, `network`. CI runs
  `-m "not network"`. `slow` tests run in CI on Ubuntu with Python 3.12 only.
- CI has one job on the oldest versions that R-00.4 allows: Python 3.11 with `pandas==1.5.3`,
  `numpy==1.23.5`, `scipy==1.11.1`, `scikit-learn==1.3.0` and `pyarrow==14.0.1`. It runs the tests
  that are neither slow nor need the network (proposal 0020).
- coverage: `pytest-cov`, fail under 85% for `src/surveyor` (excluding `cli/` and `app/`).
- pre-commit: ruff, ruff-format, end-of-file-fixer, trailing-whitespace.
- Dev extra: `pytest>=8, pytest-cov, hypothesis>=6, ruff, mypy, pandas-stubs, pre-commit`.

### 4.13 Public API

```python
from surveyor import survey, SurveyConfig, TaskSpec, Report

report = survey(
    data,                         # DataFrame or path (str | Path)
    task="classification",        # str or TaskSpec; Phase 0 accepts only "any"
    target=None, time=None,       # shortcuts that fill TaskSpec fields (later phases)
    config=None,                  # SurveyConfig | dict | path to TOML
    reference=None,               # optional deployment DataFrame (SPEC-03)
    on_check_start=None, on_check_end=None,
)
report.to_json(path); report.to_html(path); report.overall.score
```

### 4.14 Agent interface notes

- JSON output uses the same pydantic models as the report, serialised with
  `model_dump(mode="json")`, so the shapes the skills read are covered by the JSON Schema.
- Treat CLI JSON shapes as public API: changing them is a MAJOR change to this spec.
- Add `tests/integration/test_agent_interface.py` that runs every command with `--json` through
  `CliRunner`, parses stdout with `json.loads`, and checks that stderr content never appears in
  stdout.

### 4.15 Logging

Use the standard `logging` module, logger name `surveyor`. The library never configures
handlers. The CLI sets up a handler; `-v` gives INFO, `-vv` gives DEBUG.

## 5. Configuration

### 5.1 Sources and precedence

Lowest to highest: built-in defaults → `[tool.surveyor]` in a `pyproject.toml` in the current
directory → `surveyor.toml` in the current directory → file passed with `--config` / `config=`
→ CLI flags and keyword arguments.

### 5.2 Keys defined in Phase 0

```toml
seed = 0
max_rows = 200_000            # rows used by expensive checks (via ctx.sample)
enabled = []                  # if non-empty, only these check IDs run
disabled = []                 # check IDs never run
pass_at = 0.80
warn_at = 0.50

[privacy]
min_label_count = 5
redact_errors = true          # false only while you debug a check on data you may share
show_series_values = true     # false: no figure draws the values of a series (R-00.23)

[report]
formats = ["json", "html"]

[checks."<check_id>"]         # per-check overrides; each spec lists its keys
# e.g. [checks."quality.missing"] good_cell_rate = 0.02
```

Unknown keys raise a `ConfigError` that names the key and the closest valid key (difflib).

### 5.3 Optional extras (declared now, filled by later phases)

| Extra | Packages | Phase |
|---|---|---|
| `io` | `pyarrow>=14`, `openpyxl>=3.1` | 1 |
| `viz` | `matplotlib>=3.7` | 0 |
| `ts` | none: statsmodels is a core dependency. The name stays so that `data-surveyor[ts]` in an existing command still installs | 5 |
| `genai` | `sentence-transformers>=2.2`, `pypdf>=4` | 6 |
| `pii` | `presidio-analyzer>=2.2` | 6 |
| `databricks` | `databricks-sql-connector`, `databricks-sdk` (pins chosen under R-09.1) | C1 |
| `mcp` | MCP Python SDK (pin chosen under R-09.1) | C2 (optional) |
| `app` | `streamlit>=1.35` | 8 |
| `all` | all of the above | - |
| `dev` | see 4.12 | 0 |

Code that needs an extra imports it lazily and, if missing, returns a SKIPPED result whose reason
names the extra (`"Install data-surveyor[ts] to run this check."`).

## 6. Evidence and output schema

Defined by section 4.8 and the shipped JSON Schema.

## 7. Tests

- Unit tests for `ramp` (both directions, clamping, equal anchors), `blend`, severity bands,
  aggregation (including renormalisation, blocking cap, INCOMPLETE rule, confidence coverage
  factor).
- Registry: duplicate IDs, bad IDs, missing attributes, entry-point loading with a fake plugin.
- Runner: a check that raises gives ERROR and the run continues; SKIPPED for unmet requirements;
  callbacks fire in order; run order follows R-00.16.
- Determinism: run twice, compare reports after stripping volatile fields (R-00.18); adding a
  dummy check does not change another check's random draws (R-00.17).
- Privacy: a property test (hypothesis) builds frames with random string columns and asserts no
  cell value of a text or identifier column appears anywhere in the JSON report (R-00.23).
- Schema: committed JSON Schema equals generated schema; every report validates.
- CLI: `scan`, `checks list`, `explain`, exit codes 0/1/2 via `typer.testing.CliRunner`.
- HTML: renders with no external URLs (regex for `http://` and `https://` in `src=` or `href=`
  attributes finds nothing except the optional footer link to the project).

## 8. Calibration additions

Create the harness (SPEC-CAL section 4) with one entry: `iris` as `any` task, expecting a
non-error report. No score expectations yet.

## 9. Concept docs to write

- `docs/concepts/scoring.md`: how ramps, categories, weights, confidence, grades and verdicts
  work, with a worked example.
- `docs/concepts/reading-a-report.md`: a guided tour of a report.

## 10. Acceptance criteria

- [ ] `pip install -e ".[dev]"` works on a clean Python 3.10 and 3.12 environment.
- [ ] `surveyor scan tests/data/iris.csv` writes valid JSON and HTML reports containing
      `meta.row_count`.
- [ ] CI is green on all matrix jobs.
- [ ] `surveyor scan tests/data/iris.csv --json` prints parseable report JSON and nothing else.
- [ ] All R-00.* requirements have tests; `scripts/trace.py` reports none missing.
- [ ] `reviews/phase-0-review.md` written (see the build agent prompt for its template).

## 11. Open questions

- Licence: keep whatever the GitHub repo already has. If none, Apache-2.0 (patent grant suits
  a tool companies may adopt). The owner can change this before the first release.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-13): agent interface R-00.32 to R-00.38 and section 4.14 (proposal 0001).
- 1.2.0 (2026-12-17): extras `databricks` and `mcp`; `SurveyContext.total_rows` and
  `sample_fraction`; error codes `INVALID_REFERENCE`, `SOURCE_NOT_ALLOWED`, `PERMISSION_DENIED`,
  `TOO_LARGE_FOR_TASK`, `SCAN_NOT_FOUND`, `BUSY` reserved for SPEC-09 (proposal 0002).
- 1.2.1 (2026-12-17): `mcp` extra moved to optional milestone C2 (proposal 0003).
- 2.0.0 (2026-12-17): error messages are redacted and checks declare their settings (proposal
  0004); `ramp` direction, rule 9, `--fail-under` with INCOMPLETE, weight of `other` (proposal
  0005); `typer>=0.20` (proposal 0006).
- 3.0.0 (2026-12-17): one check below 0.30 keeps the verdict from being GO (proposal 0012).
- 3.1.0 (2026-12-22): `numpy>=1.23` and `pandas>=1.5`, the versions of a Databricks runtime with
  Python 3.11, with a CI job on them (proposal 0020).
- 3.2.0 (2026-12-23): a survey warns on a machine that multiplies matrices wrongly, R-00.39
  (proposal 0029).
- 3.3.0 (2026-12-24): a check that its spec caps at WARN does not keep a verdict from GO
  (proposal 0035).
- 3.4.0 (2026-12-26): three optional keys of a figure and up to 10 series,
  `privacy.show_series_values`, and one exception to R-00.23 for the figures of a single
  series (proposal 0047); `statsmodels>=0.14` is a core dependency and the extra `ts` is an
  empty name (proposal 0049).
