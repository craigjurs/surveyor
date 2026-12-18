"""The public entry point, ``survey()`` (SPEC-00 4.13)."""

from __future__ import annotations

import hashlib
import json
import platform
from collections.abc import Callable, Mapping, Sequence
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
from surveyor.core.context import SurveyContext
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.runner import Runner
from surveyor.core.scoring import aggregate
from surveyor.core.task import TaskSpec
from surveyor.profile import infer_schema, named_frame
from surveyor.report.models import (
    SCHEMA_VERSION,
    ColumnInfo,
    DatasetInfo,
    Report,
    ReportRubric,
)
from surveyor.scoring import load_rubric
from surveyor.task_setup import build_task, check_checked_columns, check_columns, check_task


def survey(
    data: pd.DataFrame | str | Path,
    task: str | TaskSpec | Mapping[str, Any] = "any",
    target: str | None = None,
    time: str | None = None,
    config: SurveyConfig | Mapping[str, Any] | str | Path | None = None,
    reference: pd.DataFrame | None = None,
    on_check_start: Callable[[str], None] | None = None,
    on_check_end: Callable[[CheckResult], None] | None = None,
    schema: Mapping[str, str] | None = None,
    groups: str | Sequence[str] | None = None,
    horizon: int | None = None,
    text: str | Sequence[str] | None = None,
    rubric: str | Path | None = None,
    checked_columns: str | Sequence[str] | None = None,
) -> Report:
    """Survey a dataset and return a report.

    ``data`` is a DataFrame or a path to a file that ``surveyor.io.load`` can read. ``task`` is a
    name such as ``"classification"``, a ``TaskSpec`` or a dict with its fields. ``target``,
    ``time``, ``groups``, ``horizon`` and ``text`` fill in, or replace, fields of the task.
    ``schema`` overrides inferred column types, for example ``{"zip": "categorical"}``. ``rubric``
    is the path of a file with your own weights. ``checked_columns`` names strong features that you
    have checked for leakage, so that they stop counting as suspects.
    """
    overrides: dict[str, Any] = {}
    if schema:
        overrides["schema"] = dict(schema)
    if rubric is not None:
        overrides["rubric"] = str(rubric)
    if checked_columns is not None:
        names = [checked_columns] if isinstance(checked_columns, str) else list(checked_columns)
        overrides["target"] = {"checked_columns": names}
    return run_survey(
        data,
        task=build_task(task, target=target, time=time, groups=groups, horizon=horizon, text=text),
        config=load_config(config, overrides),
        reference=reference,
        on_check_start=on_check_start,
        on_check_end=on_check_end,
    )


def run_survey(
    data: pd.DataFrame | str | Path,
    *,
    task: TaskSpec,
    config: SurveyConfig,
    reference: pd.DataFrame | None = None,
    on_check_start: Callable[[str], None] | None = None,
    on_check_end: Callable[[CheckResult], None] | None = None,
) -> Report:
    """``survey()`` after the task and configuration are settled. The CLI calls this too."""
    registry = get_registry()
    check_against_registry(config, registry)
    rubric = load_rubric(config.rubric, (c.id for c in registry)).for_task(task.type)

    source = None if isinstance(data, pd.DataFrame) else Path(data).name
    loaded = io.read(data, na_values=config.io.na_values, thousands=config.io.thousands)
    frame, renamed = named_frame(loaded.frame)
    check_columns(task, frame)
    check_checked_columns(config.target.checked_columns, frame)
    schema = infer_schema(frame, config=config)
    spec, task_notes = check_task(task, frame, schema, config)

    ctx = SurveyContext(
        data=frame,
        task=spec,
        config=config,
        schema=schema,
        rng_for=make_rng_for(config.seed),
        reference=reference,
        total_rows=len(frame),
    )
    outcome = Runner(registry, on_check_start, on_check_end).run(ctx)
    categories, overall = aggregate(outcome.results, rubric, outcome.n_selected)
    return Report(
        schema_version=SCHEMA_VERSION,
        surveyor_version=__version__,
        rubric_version=rubric.rubric_version,
        generated_at=datetime.now(timezone.utc),
        seed=config.seed,
        task=spec,
        config_digest=config.digest(),
        dataset=DatasetInfo(
            n_rows=len(frame),
            n_columns=frame.shape[1],
            columns=[ColumnInfo(**vars(column)) for column in schema.values()],
            fingerprint=dataset_fingerprint(loaded.frame),
            source=source,
            warnings=loaded.warnings + renamed + task_notes,
            schema_overrides={n: t.value for n, t in config.schema_overrides.items()},
        ),
        results=outcome.results,
        category_scores=categories,
        overall=overall,
        environment=_environment(),
        rubric=ReportRubric(
            categories=dict(rubric.categories),
            checks={r.check_id: rubric.checks.get(r.check_id, 1.0) for r in outcome.results},
        ),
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


def _environment() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "numpy": version("numpy"),
        "pandas": version("pandas"),
        "scipy": version("scipy"),
        "sklearn": version("scikit-learn"),
        "platform": platform.platform(),
    }
