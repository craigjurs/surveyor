"""Configuration: keys, defaults, sources and precedence (SPEC-00 5)."""

from __future__ import annotations

import difflib
import hashlib
import json
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from surveyor.core.errors import ConfigError
from surveyor.core.evidence import JSONValue
from surveyor.core.schema import ColumnType

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

if TYPE_CHECKING:
    from surveyor.core.registry import Registry

ReportFormat = Literal["json", "html"]
# fmt: off
DEFAULT_NA_VALUES = (
    "", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN",
    "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null", "-", "?",
)
# fmt: on


def unknown_key_error(
    key: str, valid: Iterable[str], what: str = "configuration key"
) -> ConfigError:
    """An error that names the key and the closest valid one."""
    options = sorted(valid)
    close = difflib.get_close_matches(key, options, n=1, cutoff=0.0)
    hint = f"Did you mean {close[0]!r}?" if close else f"There are no valid values for a {what}."
    return ConfigError(
        f"Unknown {what} {key!r}.", hint=hint, details={"key": key, "valid": options}
    )


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="before")
    @classmethod
    def _reject_unknown_keys(cls, values: Any) -> Any:
        if isinstance(values, Mapping):
            valid = [f.alias or name for name, f in cls.model_fields.items()]
            for key in values:
                if key not in valid:
                    raise unknown_key_error(str(key), valid)
        return values


class PrivacyConfig(_Section):
    min_label_count: int = Field(default=5, ge=1)
    redact_errors: bool = True
    """Remove cell values from the messages of ERROR results (R-00.13)."""
    show_series_ids: bool = False
    """Name the weakest series of a panel by their own IDs. Without it a report shows a short
    code made from the ID (SPEC-05 4.4)."""
    show_series_values: bool = True
    """Draw a single series, its trend, its season and its unusual values in the report. Turn
    it off when the values of the series themselves must not leave the data."""


class ReportConfig(_Section):
    formats: list[ReportFormat] = ["json", "html"]


class IOConfig(_Section):
    na_values: list[str] = list(DEFAULT_NA_VALUES)
    """Text that counts as missing in delimited files and spreadsheets, with or without spaces."""
    thousands: str | None = Field(default=None, min_length=1, max_length=1)


class ProfileConfig(_Section):
    max_rows: int = Field(default=100_000, ge=1)
    """Values per column that the text tests of the profiler look at."""


class TargetConfig(_Section):
    max_model_rows: int = Field(default=50_000, ge=100)
    """Rows that the checks that fit models look at."""
    cv_folds: int = Field(default=5, ge=2)
    checked_columns: list[str] = []
    """Columns you have looked at and know to be recorded before the outcome. ``target.leakage``
    no longer counts them as suspects."""


class ConnectorsConfig(_Section):
    max_load_rows: int = Field(default=1_000_000, ge=1)
    """The most rows that are loaded from a table. A larger table is sampled (SPEC-09 4.6)."""


class InformationConfig(_Section):
    """Settings that the information checks share (SPEC-04 section 5)."""

    max_rows: int = Field(default=20_000, ge=10)
    """Rows that the matrix of the features is built on."""
    parallel_analysis_reps: int = Field(default=20, ge=5)
    """How often ``info.noise_floor`` shuffles the columns to find what noise alone gives."""
    mi_rows: int = Field(default=10_000, ge=100)
    """Rows that ``info.relevance`` estimates mutual information on."""
    mi_permutations: int = Field(default=20, ge=5)
    """How often the target is shuffled to find what a feature without any relation scores."""
    mi_bootstrap: int = Field(default=20, ge=5)
    """Resamples behind the interval of each mutual information estimate."""
    redundancy_threshold: float = Field(default=0.90, gt=0.0, lt=1.0)
    """Two features above this strength of relation are one redundant group."""
    resample: Literal["half", "bootstrap"] = "half"
    """How the interval of a mutual information estimate is found. ``half`` draws half of the
    rows without repeats. ``bootstrap`` is what SPEC-04 1.0.0 says: it repeats rows, and the
    nearest-neighbour estimate then reports information that is not there (proposal 0030)."""
    erank_from: Literal["eigenvalues", "singular_values"] = "eigenvalues"
    """What the effective rank is the entropy of. ``eigenvalues``: the shares of the variance,
    as for the other numbers of ``info.spectrum``. ``singular_values`` is what SPEC-04 1.0.0
    says. It counts weak directions for more, and gives 17 for the 30 columns of the breast
    cancer data, where the same spec expects fewer than 12 (proposal 0033)."""
    discrete_strength: Literal["share_of_entropy", "linfoot"] = "share_of_entropy"
    """How ``info.redundancy`` turns the mutual information of a pair with a category column
    into a strength from 0 to 1. ``linfoot`` is what SPEC-04 1.0.0 says, and with it a copy of a
    yes/no column never reaches the threshold (proposal 0031)."""
    calibrate_predictions: bool = True
    """Whether ``info.target_information`` first takes the excess of sureness out of the
    predicted class probabilities, with one number learned on the other folds. ``False`` is what
    SPEC-04 1.0.0 says. A quick model on few rows is too sure, and a few confident misses then
    hide most of what it knows (proposal 0034)."""


class ClusteringConfig(_Section):
    """Settings of the clustering checks (SPEC-05 section 5)."""

    k_max: int = Field(default=10, ge=3, le=30)
    """The largest number of clusters that ``cluster.structure`` tries."""
    bootstrap: int = Field(default=10, ge=2)
    """Pairs of subsamples that ``cluster.stability`` compares, and reference sets of the gap
    statistic."""
    mixed_distance: Literal["famd", "kprototypes", "gower"] = "famd"
    """How the distance between two rows is measured when the table holds categories.
    ``famd``: every column counts about the same, and a rare value of a category weighs more.
    ``kprototypes``: numbers on one scale, and every mismatch of a category costs ``gamma``.
    ``gower``: a number counts as its share of the range of its column, a category as same or
    different, over at most ``gower_max_rows`` rows. A table of numbers alone ignores this."""
    gamma: float = Field(default=0.5, gt=0)
    """``kprototypes``: the cost of one mismatch, in squared standard deviations of a number
    column. 0.5 is the default of Huang's method for standardised numbers."""
    gower_max_rows: int = Field(default=2000, ge=100, le=5000)
    """``gower``: the most rows that are compared with each other."""


class TimeseriesConfig(_Section):
    """Settings of the time series checks (SPEC-05 section 5)."""

    season_length: int = Field(default=0, ge=0)
    """Observations in one season. 0 takes it from the frequency."""
    max_series: int = Field(default=200, ge=2)
    """The most series of a panel that the checks on single series look at."""
    known_future: list[str] = []
    """Feature columns whose future values are known when the forecast is made, such as holidays
    or planned prices."""
    backtest_folds: int = Field(default=5, ge=2)
    """Forecast origins of ``ts.baseline_backtest``, and what ``ts.history`` counts as enough."""


class GenaiConfig(_Section):
    """Settings of the text checks (SPEC-06 section 5)."""

    embedder: str = "lsa"
    """``lsa`` needs nothing but scikit-learn. ``sentence-transformers:<model>`` uses a model
    that is on this machine already, or that you let it download by naming it here."""
    max_tokens: int = Field(default=4096, ge=1)
    """Fine-tuning: a record with more tokens is too long."""
    min_tokens: int = Field(default=5, ge=1)
    """Fine-tuning: a response with fewer tokens is too short."""
    chunk_tokens: int = Field(default=512, ge=16)
    chunk_overlap: int = Field(default=64, ge=0)
    near_dup_jaccard: float = Field(default=0.8, gt=0.0, le=1.0)
    """Two records that share this much of their five-word runs are near copies."""
    stale_days: int = Field(default=730, ge=1)
    extensions: list[str] = []
    """The file extensions that are read from a folder. Empty means the built-in list."""
    extra_text_extensions: list[str] = []
    """More extensions that are read as plain text."""
    office_max_cells: int = Field(default=200_000, ge=1)
    """The most cells that are read from one workbook."""
    office_max_unpacked_mb: int = Field(default=200, ge=1)
    """A file larger than this, or an Office file that unpacks to more, is not read."""

    @model_validator(mode="after")
    def _overlap_below_chunk(self) -> GenaiConfig:
        if self.chunk_overlap >= self.chunk_tokens:
            raise ConfigError(
                f"genai.chunk_overlap ({self.chunk_overlap}) is not below genai.chunk_tokens "
                f"({self.chunk_tokens}).",
                hint="Set chunk_overlap to a value below chunk_tokens.",
            )
        return self


class CoverageConfig(_Section):
    """Settings that all coverage checks share (SPEC-03 section 5)."""

    max_rows: int = Field(default=20_000, ge=10)
    """Rows that the coverage space is built on."""
    max_dims: int = Field(default=8, ge=2, le=21)
    """Above this many numeric columns the space is reduced with PCA."""
    hole_factor: float = Field(default=1.5, gt=0.0)
    """How many times the usual distance between neighbours counts as far from all data."""
    envelope_directions: int = Field(default=256, ge=8)
    envelope_quantile: float = Field(default=0.05, ge=0.0, lt=0.5)
    """The outline of the data leaves out this share of the rows on each side of every direction.
    SPEC-03 1.0.0 said 0.01 (proposal 0024)."""
    max_pairs: int = Field(default=30, ge=1)
    min_cell: int = Field(default=30, ge=1)
    """Rows that a category, or a combination of two, needs to count as covered."""
    min_group_rows: int = Field(default=200, ge=20)
    max_groups: int = Field(default=50, ge=1)
    # The six settings below came with SPEC-03 1.1.0 (proposals 0021 and 0023).
    # ``counted_levels = 0``, ``max_missing_rate = 1``, ``max_mode_share = 1``,
    # ``log_long_tails = false``, ``count_unseen_levels = false`` and ``grid_floor = false`` give
    # the method as that version says.
    counted_levels: int = Field(default=20, ge=0)
    """A numeric column with at most this many distinct values is counted like a category column
    and left out of the numeric space. 0 keeps every numeric column in the space."""
    max_missing_rate: float = Field(default=0.5, ge=0.0, le=1.0)
    """A numeric column with a higher share of missing values is left out of the numeric space."""
    max_mode_share: float = Field(default=0.5, gt=0.0, le=1.0)
    """A numeric column where one value fills a higher share of the rows is left out of the
    numeric space."""
    log_long_tails: bool = True
    """Place a long-tailed column (the rule of ``quality.outliers``) on a log scale."""
    count_unseen_levels: bool = True
    """``coverage.reference`` counts a reference row as not covered when its value in a category
    column, or in a numeric column that is counted like one, occurs in no training row."""
    grid_floor: bool = True
    """The ruler for holes is never shorter than the step between the values of a column that
    takes whole-number steps."""


class SurveyConfig(_Section):
    seed: int = Field(default=0, ge=0)
    max_rows: int = Field(default=200_000, ge=1)
    enabled: list[str] = []
    disabled: list[str] = []
    pass_at: float = Field(default=0.80, ge=0.0, le=1.0)
    warn_at: float = Field(default=0.50, ge=0.0, le=1.0)
    privacy: PrivacyConfig = PrivacyConfig()
    report: ReportConfig = ReportConfig()
    io: IOConfig = IOConfig()
    profile: ProfileConfig = ProfileConfig()
    target: TargetConfig = TargetConfig()
    connectors: ConnectorsConfig = ConnectorsConfig()
    coverage: CoverageConfig = CoverageConfig()
    information: InformationConfig = InformationConfig()
    clustering: ClusteringConfig = ClusteringConfig()
    timeseries: TimeseriesConfig = TimeseriesConfig()
    genai: GenaiConfig = GenaiConfig()
    rubric: str = ""
    """Path to a rubric file. Empty means the built-in rubric."""
    schema_overrides: dict[str, ColumnType] = Field(default={}, alias="schema")
    """Column name -> type. The key is ``schema``; pydantic already uses that attribute name."""
    checks: dict[str, dict[str, JSONValue]] = {}

    @model_validator(mode="after")
    def _bands_in_order(self) -> SurveyConfig:
        if self.warn_at > self.pass_at:
            raise ConfigError(
                f"warn_at ({self.warn_at}) is above pass_at ({self.pass_at}).",
                hint="Set warn_at to a value no higher than pass_at.",
            )
        return self

    def digest(self) -> str:
        """SHA-256 of the canonical JSON of this configuration."""
        canonical = json.dumps(
            self.model_dump(mode="json", by_alias=True),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_config(
    config: SurveyConfig | Mapping[str, Any] | str | Path | None = None,
    overrides: Mapping[str, Any] | None = None,
    directory: Path | None = None,
) -> SurveyConfig:
    """Merge every source, lowest to highest: defaults, ``pyproject.toml``, ``surveyor.toml``,
    ``config``, ``overrides``.

    Tables merge key by key; any other value replaces the lower one. Only the fields set on a
    ``SurveyConfig`` object take part, so its untouched defaults do not hide a project file.
    """
    directory = directory or Path.cwd()
    merged: dict[str, Any] = {}

    pyproject = directory / "pyproject.toml"
    if pyproject.is_file():
        table = _read_toml(pyproject).get("tool", {}).get("surveyor", {})
        merged = _merge(merged, _checked(table, str(pyproject)))
    project_file = directory / "surveyor.toml"
    if project_file.is_file():
        merged = _merge(merged, _checked(_read_toml(project_file), str(project_file)))

    if isinstance(config, SurveyConfig):
        merged = _merge(merged, config.model_dump(exclude_unset=True, by_alias=True))
    elif isinstance(config, Mapping):
        merged = _merge(merged, _checked(config, "config"))
    elif config is not None:
        path = Path(config)
        if not path.is_file():
            raise ConfigError(
                f"Configuration file not found: {path}", hint="Check the path to the TOML file."
            )
        merged = _merge(merged, _checked(_read_toml(path), str(path)))
    return _build(_merge(merged, overrides or {}), "the combined configuration")


def check_against_registry(config: SurveyConfig, registry: Registry) -> None:
    """Reject check IDs and per-check keys that do not exist."""
    ids = [c.id for c in registry]
    for check_id in [*config.enabled, *config.disabled, *config.checks]:
        if check_id not in registry:
            raise unknown_key_error(check_id, ids, "check ID in the configuration")
    for check_id, values in config.checks.items():
        cls = registry.get(check_id)
        defaults = cls.config_defaults if cls else {}
        for key, value in values.items():
            if key not in defaults:
                raise unknown_key_error(key, defaults, f"key for check {check_id}")
            if not _same_kind(value, defaults[key]):
                raise ConfigError(
                    f"{check_id}.{key} has a value of the wrong type.",
                    hint=f"Use the same type as the default, {defaults[key]!r}.",
                    details={"check": check_id, "key": key},
                )


def _same_kind(value: Any, default: Any) -> bool:
    if default is None:
        return True
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(default, bool) and isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float))
    return isinstance(value, type(default))


def _checked(values: Mapping[str, Any], source: str) -> Mapping[str, Any]:
    """Validate one source alone, so that an error names the place that has it."""
    if not isinstance(values, Mapping):
        raise ConfigError(f"The Surveyor settings in {source} are not a table.")
    _build(values, source, bands=False)
    return values


def _build(values: Mapping[str, Any], source: str, bands: bool = True) -> SurveyConfig:
    if not bands:
        # pass_at and warn_at are compared only after every source is merged.
        if "pass_at" in values and "warn_at" not in values:
            values = {**values, "warn_at": 0.0}
        elif "warn_at" in values and "pass_at" not in values:
            values = {**values, "pass_at": 1.0}
    try:
        return SurveyConfig.model_validate(values)
    except ValidationError as exc:
        first = exc.errors()[0]
        key = ".".join(str(part) for part in first["loc"])
        raise ConfigError(
            f"Bad value for {key!r} in {source}: {first['msg']}.",
            hint=f"Correct {key!r} and run again.",
            details={"key": key},
        ) from None


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(
            f"Could not read {path}: {exc}", hint="Fix the TOML syntax and run again."
        ) from None


def _merge(low: Mapping[str, Any], high: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(low)
    for key, value in high.items():
        below = out.get(key)
        if isinstance(value, Mapping) and isinstance(below, Mapping):
            out[key] = _merge(below, value)
        else:
            out[key] = value
    return out
