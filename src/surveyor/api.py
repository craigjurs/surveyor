"""The public entry point, ``survey()`` (SPEC-00 4.13)."""

from __future__ import annotations

import hashlib
import json
import platform
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from surveyor import io
from surveyor._version import __version__
from surveyor.config import SurveyConfig, check_against_registry, load_config
from surveyor.core.check import CheckResult
from surveyor.core.context import ColumnSchema, SurveyContext
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.runner import Runner
from surveyor.core.scoring import DEFAULT_RUBRIC, aggregate
from surveyor.core.task import SUPPORTED_TASKS, TaskSpec, TaskType
from surveyor.report.models import SCHEMA_VERSION, ColumnInfo, DatasetInfo, Report


def survey(
    data: pd.DataFrame | str | Path,
    task: str | TaskSpec = "any",
    target: str | None = None,
    time: str | None = None,
    config: SurveyConfig | Mapping[str, Any] | str | Path | None = None,
    reference: pd.DataFrame | None = None,
    on_check_start: Callable[[str], None] | None = None,
    on_check_end: Callable[[CheckResult], None] | None = None,
) -> Report:
    """Survey a dataset and return a report.

    ``data`` is a DataFrame or a path to a CSV file. This version accepts only the task ``any``.
    """
    return run_survey(
        data,
        task=task,
        target=target,
        time=time,
        config=load_config(config),
        reference=reference,
        on_check_start=on_check_start,
        on_check_end=on_check_end,
    )


def run_survey(
    data: pd.DataFrame | str | Path,
    *,
    task: str | TaskSpec,
    target: str | None,
    time: str | None,
    config: SurveyConfig,
    reference: pd.DataFrame | None,
    on_check_start: Callable[[str], None] | None,
    on_check_end: Callable[[CheckResult], None] | None,
) -> Report:
    """``survey()`` after the configuration is settled. The CLI calls this too."""
    registry = get_registry()
    check_against_registry(config, registry)
    spec = _task_spec(task, target, time)

    source = None
    if not isinstance(data, pd.DataFrame):
        source = Path(data).name
        data = io.load(data)
    fingerprint = dataset_fingerprint(data)
    frame = _with_text_names(data)
    _check_columns(spec, frame)

    ctx = SurveyContext(
        data=frame,
        task=spec,
        config=config,
        schema={
            str(name): ColumnSchema(name=str(name), dtype=str(dtype))
            for name, dtype in zip(frame.columns, frame.dtypes, strict=True)
        },
        rng_for=make_rng_for(config.seed),
        reference=reference,
        total_rows=len(frame),
    )
    outcome = Runner(registry, on_check_start, on_check_end).run(ctx)
    rubric = DEFAULT_RUBRIC
    categories, overall = aggregate(outcome.results, rubric, outcome.n_selected)
    return Report(
        schema_version=SCHEMA_VERSION,
        surveyor_version=__version__,
        rubric_version=rubric.rubric_version,
        generated_at=datetime.now(timezone.utc),
        seed=config.seed,
        task=spec,
        config_digest=config.digest(),
        dataset=_dataset_info(frame, fingerprint, source),
        results=outcome.results,
        category_scores=categories,
        overall=overall,
        environment=_environment(),
    )


def dataset_fingerprint(df: pd.DataFrame) -> str:
    """SHA-256 over column names, dtypes and the wrapped sum of pandas row hashes (SPEC-00 4.8)."""
    columns = [[str(name), str(dtype)] for name, dtype in zip(df.columns, df.dtypes, strict=True)]
    total = 0
    if df.shape[1]:
        try:
            hashes = pd.util.hash_pandas_object(df, index=False)
        except (TypeError, ValueError):  # pandas cannot hash lists or dicts, so hash their text
            as_text = df.apply(lambda c: c.map(repr) if c.dtype == object else c)
            hashes = pd.util.hash_pandas_object(as_text, index=False)
        total = int(np.add.reduce(hashes.to_numpy(dtype=np.uint64), dtype=np.uint64)) % 2**64
    text = json.dumps(columns, separators=(",", ":"), ensure_ascii=True) + str(total)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _task_spec(task: str | TaskSpec, target: str | None, time: str | None) -> TaskSpec:
    if isinstance(task, TaskSpec):
        spec = task
    else:
        try:
            spec = TaskSpec(type=TaskType(task))
        except ValueError:
            raise InputError(
                f"Unknown task {task!r}.",
                code=ErrorCode.INVALID_TASK,
                hint=f"Use one of: {', '.join(t.value for t in TaskType)}.",
                details={"valid": [t.value for t in TaskType]},
            ) from None
    if spec.type not in SUPPORTED_TASKS:
        raise InputError(
            f"Task {spec.type.value!r} is not supported by Surveyor {__version__}.",
            code=ErrorCode.INVALID_TASK,
            hint="Use the task 'any'.",
            details={"supported": sorted(t.value for t in SUPPORTED_TASKS)},
        )
    shortcuts = {k: v for k, v in (("target", target), ("time", time)) if v is not None}
    return spec.model_copy(update=shortcuts) if shortcuts else spec


def _check_columns(spec: TaskSpec, df: pd.DataFrame) -> None:
    text = [spec.text] if isinstance(spec.text, str) else spec.text or []
    for role, name in [("target", spec.target), ("time", spec.time), *(("text", t) for t in text)]:
        if name is not None and name not in df.columns:
            raise InputError(
                f"The {role} column {name!r} is not in the data.",
                code=ErrorCode.TARGET_NOT_FOUND if role == "target" else ErrorCode.COLUMN_NOT_FOUND,
                hint="Use one of the column names in details.columns.",
                details={"columns": [str(c) for c in df.columns]},
            )


def _with_text_names(df: pd.DataFrame) -> pd.DataFrame:
    """Reports and configuration name columns as text, so every check sees text names."""
    if all(isinstance(name, str) for name in df.columns):
        return df
    renamed = df.copy(deep=False)
    renamed.columns = pd.Index([str(name) for name in df.columns])
    return renamed


def _dataset_info(df: pd.DataFrame, fingerprint: str, source: str | None) -> DatasetInfo:
    rates = df.isna().to_numpy().mean(axis=0) if len(df) else np.zeros(df.shape[1])
    return DatasetInfo(
        n_rows=len(df),
        n_columns=df.shape[1],
        columns=[
            ColumnInfo(name=str(name), dtype=str(dtype), missing_rate=float(rate))
            for name, dtype, rate in zip(df.columns, df.dtypes, rates, strict=True)
        ],
        fingerprint=fingerprint,
        source=source,
    )


def _environment() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "numpy": version("numpy"),
        "pandas": version("pandas"),
        "scipy": version("scipy"),
        "sklearn": version("scikit-learn"),
        "platform": platform.platform(),
    }
