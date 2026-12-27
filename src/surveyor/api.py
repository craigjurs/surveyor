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
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.linalg import blas_is_sound
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.runner import Runner
from surveyor.core.scoring import aggregate
from surveyor.core.task import TEXT_TASKS, TaskSpec
from surveyor.profile import infer_schema, named_frame
from surveyor.report.models import (
    SCHEMA_VERSION,
    ColumnInfo,
    DatasetInfo,
    Report,
    ReportRubric,
    TextStats,
    make_run_id,
)
from surveyor.scoring import load_rubric
from surveyor.task_setup import build_task, check_checked_columns, check_columns, check_task


def survey(
    data: Any,
    task: str | TaskSpec | Mapping[str, Any] = "any",
    target: str | None = None,
    time: str | None = None,
    config: SurveyConfig | Mapping[str, Any] | str | Path | None = None,
    reference: Any = None,
    on_check_start: Callable[[str], None] | None = None,
    on_check_end: Callable[[CheckResult], None] | None = None,
    schema: Mapping[str, str] | None = None,
    groups: str | Sequence[str] | None = None,
    horizon: int | None = None,
    text: str | Sequence[str] | None = None,
    rubric: str | Path | None = None,
    checked_columns: str | Sequence[str] | None = None,
    table_version: int | None = None,
    prompt: str | None = None,
    response: str | None = None,
    queries: str | Path | Sequence[str] | None = None,
    topics: str | Path | Sequence[str] | None = None,
    eval_data: Any = None,
) -> Report:
    """Survey a dataset and return a report.

    ``data`` is a pandas DataFrame, a Spark DataFrame, the path of a file that ``surveyor.io.load``
    can read, or a table reference such as ``uc://catalog.schema.table``. A table with more rows
    than ``connectors.max_load_rows`` is sampled, and the report says so. ``table_version`` reads
    an older version of a table that keeps a history. ``task`` is a
    name such as ``"classification"``, a ``TaskSpec`` or a dict with its fields. ``target``,
    ``time``, ``groups``, ``horizon`` and ``text`` fill in, or replace, fields of the task.
    ``schema`` overrides inferred column types, for example ``{"zip": "categorical"}``. ``rubric``
    is the path of a file with your own weights. ``checked_columns`` names strong features that you
    have checked for leakage, so that they stop counting as suspects. ``reference`` is a second
    dataset that shows where the model will be used, in any form that ``data`` can have. With it,
    ``coverage.reference`` tells you how much of it the data covers.

    For the tasks ``"finetune"`` and ``"rag"`` the data is text: a folder of documents, a file or
    table of records, or a list of texts or of records. ``text`` names the field with the text,
    or ``prompt`` and ``response`` the two fields of a pair. ``queries`` and ``topics`` are what
    you expect users to ask: a list, or a file with one on each line. ``eval_data`` is the set
    you will test the model on, in any form that ``data`` can have.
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
        task=build_task(
            task,
            target=target,
            time=time,
            groups=groups,
            horizon=horizon,
            text=text,
            prompt=prompt,
            response=response,
        ),
        config=load_config(config, overrides),
        reference=reference,
        on_check_start=on_check_start,
        on_check_end=on_check_end,
        table_version=table_version,
        queries=queries,
        topics=topics,
        eval_data=eval_data,
    )


def run_survey(
    data: Any,
    *,
    task: TaskSpec,
    config: SurveyConfig,
    reference: Any = None,
    on_check_start: Callable[[str], None] | None = None,
    on_check_end: Callable[[CheckResult], None] | None = None,
    table_version: int | None = None,
    queries: Any = None,
    topics: Any = None,
    eval_data: Any = None,
) -> Report:
    """``survey()`` after the task and configuration are settled. The CLI calls this too."""
    registry = get_registry()
    check_against_registry(config, registry)
    rubric = load_rubric(config.rubric, (c.id for c in registry)).for_task(task.type)

    corpus = None
    reference_frame = None
    if task.type in TEXT_TASKS:
        from surveyor.text.embed import make_embedder
        from surveyor.text.loaders import load_corpus

        if table_version is not None or reference is not None:
            raise _text_only("A table version and a reference", "are for tasks on tables")
        make_embedder(config.genai.embedder, config.seed)  # a misspelt name stops here
        text = load_corpus(data, task, config, queries=queries, topics=topics, eval_data=eval_data)
        corpus, loaded, info = text.corpus, text.hashes, text.info
        frame, renamed = named_frame(text.frame)
        schema = infer_schema(frame, config=config)
        spec = task
        task_notes: list[str] = []
    else:
        if queries is not None or topics is not None or eval_data is not None:
            raise _text_only("Queries, topics and an evaluation set", "are for text tasks")
        loaded, info = io.resolve(data, task=task, config=config, version=table_version)
        frame, renamed = named_frame(loaded)
        check_columns(task, frame)
        check_checked_columns(config.target.checked_columns, frame)
        schema = infer_schema(frame, config=config)
        spec, task_notes = check_task(task, frame, schema, config)
        if reference is not None:
            reference_frame, _ = named_frame(io.resolve(reference, config=config)[0])

    ctx = SurveyContext(
        data=frame,
        task=spec,
        config=config,
        schema=schema,
        rng_for=make_rng_for(config.seed),
        reference=reference_frame,
        total_rows=info.total_rows,
        sample_fraction=info.sample_fraction,
        text_corpus=corpus,
    )
    outcome = Runner(registry, on_check_start, on_check_end).run(ctx)
    results, machine_notes = outcome.results, []
    if not blas_is_sound():
        results, machine_notes = [_less_sure(r) for r in results], [faulty_blas_warning()]
    warns_only = {cls.id for cls in registry if cls.warns_only}
    categories, overall = aggregate(results, rubric, outcome.n_selected, warns_only)
    report = Report(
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
            fingerprint=dataset_fingerprint(loaded),
            source=info.source_ref,
            warnings=info.warnings + renamed + task_notes + machine_notes,
            schema_overrides={n: t.value for n, t in config.schema_overrides.items()},
            source_ref=info.source_ref,
            table_version=info.table_version,
            total_rows=info.total_rows,
            loaded_rows=info.loaded_rows,
            sample_fraction=info.sample_fraction,
            sampling_method=info.sampling_method,
            text_stats=None if corpus is None else _text_stats(corpus, config),
        ),
        results=results,
        category_scores=categories,
        overall=overall,
        environment=_environment(),
        rubric=ReportRubric(
            categories=dict(rubric.categories),
            checks={r.check_id: rubric.checks.get(r.check_id, 1.0) for r in results},
        ),
    )
    return report.model_copy(update={"run_id": make_run_id(report)})


def _text_only(what: str, where: str) -> InputError:
    return InputError(
        f"{what} {where}.",
        code=ErrorCode.INVALID_TASK,
        hint="Leave them out, or change the task.",
    )


def _text_stats(corpus: Any, config: SurveyConfig) -> TextStats:
    tokens = corpus.tokens()
    points = (1, 5, 25, 50, 75, 95, 99)
    quantiles = np.percentile(tokens, points) if len(tokens) else np.zeros(len(points))
    counts = corpus.files
    return TextStats(
        n_records=len(corpus),
        kinds=corpus.kind_counts(),
        token_method=corpus.token_method,
        token_quantiles={f"p{p}": float(q) for p, q in zip(points, quantiles, strict=True)},
        embedder=config.genai.embedder,
        files_found=None if counts is None else counts.found,
        files_read=None if counts is None else counts.read,
        files_not_read={} if counts is None else dict(counts.not_read),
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


MODEL_CHECKS = frozenset(
    {
        "target.signal",
        "target.leakage",
        "target.learning_curve",
        "coverage.reference",
        "cluster.structure",
        "cluster.stability",
        "ts.exogenous_leakage",
        "coverage.text_diversity",
        "coverage.text_queries",
    }
)
"""Checks that fit models through scikit-learn, which calls the BLAS library of the machine."""
FAULTY_BLAS_CONFIDENCE = 0.5


def faulty_blas_warning() -> str:
    """What a report says on a machine where ``a @ b`` is wrong (SPEC-00 R-00.39)."""
    return (
        f"This machine multiplies matrices wrongly (NumPy {version('numpy')} with OpenBLAS on "
        "this processor). Surveyor's own numbers avoid the fault, but checks that fit models "
        "may be affected, and so may your own work. Use NumPy 1.26 or later, or set "
        "OPENBLAS_CORETYPE=SKYLAKEX before Python starts."
    )


def _less_sure(result: CheckResult) -> CheckResult:
    """A model check on a machine with a faulty BLAS: its confidence is at most 0.5."""
    if result.check_id not in MODEL_CHECKS or result.score is None:
        return result
    capped = min(result.confidence, FAULTY_BLAS_CONFIDENCE)
    return result.model_copy(update={"confidence": capped})


def _environment() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "numpy": version("numpy"),
        "pandas": version("pandas"),
        "scipy": version("scipy"),
        "sklearn": version("scikit-learn"),
        "platform": platform.platform(),
    }
