"""Loading from a Spark DataFrame, or from anything with the same five methods (SPEC-09 4.5).

pyspark is never imported when this module is. A Spark DataFrame is known by its methods.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from typing import Any

from surveyor.core.task import TaskSpec
from surveyor.io.sources import LoadedData, SourceInfo, sampling, tables

_FRAME_METHODS = ("dtypes", "count", "select", "filter", "toPandas")
INSIDE_DATABRICKS = "DATABRICKS_RUNTIME_VERSION"


def is_spark_frame(obj: object) -> bool:
    import pandas as pd

    return not isinstance(obj, pd.DataFrame) and all(hasattr(obj, m) for m in _FRAME_METHODS)


def active_session() -> Any | None:
    """The Spark session of this process, if one is running. It never starts one."""
    module = sys.modules.get("pyspark.sql")
    if module is None and INSIDE_DATABRICKS in os.environ:
        try:
            import pyspark.sql as module  # type: ignore[import-not-found,no-redef,unused-ignore]
        except ImportError:
            return None
    if module is None:
        return None
    try:
        return module.SparkSession.getActiveSession()
    except Exception:
        return None


def load_frame(
    frame: Any,
    *,
    source_ref: str | None,
    loader: str,
    columns: Sequence[str] | None,
    task: TaskSpec,
    max_rows: int,
    seed: int,
    table_version: int | None = None,
) -> LoadedData:
    """Count, sample if the frame is too large, and convert to pandas (4.6)."""
    kept, notes = tables.usable([(str(n), str(t)) for n, t in frame.dtypes], columns)
    names = [name for name, _ in kept]
    total = int(frame.count())
    chosen = sampling.plan(total, max_rows, task, names)
    picked = frame.select(*[sampling.quote(name) for name in names])
    condition = sampling.filter_expression(chosen, seed)
    if condition is not None:
        picked = picked.filter(condition)
    loaded, more = tables.coerce(picked.toPandas(), kept)
    if chosen.sampled:
        what = "whole groups" if chosen.method == sampling.HASH_GROUPS else "rows"
        notes.append(
            f"The source has {total:,} rows. Surveyor loaded a sample of {len(loaded):,} "
            f"({what}, chosen by a hash, so the same every time)."
        )
    info = SourceInfo(
        source_ref=source_ref,
        loader=loader,
        table_version=table_version,
        total_rows=total,
        loaded_rows=len(loaded),
        sample_fraction=len(loaded) / total if chosen.sampled and total else 1.0,
        sampling_method=chosen.method,
        warnings=notes + more,
    )
    return LoadedData(loaded, info)
