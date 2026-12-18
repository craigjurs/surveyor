"""Data references and the sources that load them (SPEC-09 R-09.2 and R-09.3).

A reference is a pandas DataFrame, a file path, a Spark DataFrame, or text with a scheme such as
``uc://catalog.schema.table``. A scheme belongs to a ``DataSource``. Other packages add sources
with the entry point group ``surveyor.sources``.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Sequence
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, NamedTuple, Protocol, runtime_checkable

import pandas as pd
from pydantic import BaseModel

from surveyor.config import SurveyConfig
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.task import TaskSpec
from surveyor.io import files
from surveyor.io.sources import sampling

ENTRY_POINT_GROUP = "surveyor.sources"
_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]+)://")

logger = logging.getLogger("surveyor")


class SourceInfo(BaseModel):
    """Where a frame came from, and how much of the source it holds (R-09.8)."""

    source_ref: str | None = None
    """The reference, or the file name. None for data passed in memory."""
    loader: str = "dataframe"
    """``dataframe``, ``spark``, a file kind such as ``csv``, or the scheme of a source."""
    encoding: str | None = None
    table_version: int | None = None
    total_rows: int
    loaded_rows: int
    sample_fraction: float = 1.0
    """``loaded_rows / total_rows``. 1 when everything was loaded."""
    sampling_method: str = sampling.NONE
    warnings: list[str] = []


class LoadedData(NamedTuple):
    frame: pd.DataFrame
    info: SourceInfo


class TableColumn(BaseModel):
    name: str
    type: str
    loaded: bool
    """False for a column of a type that Surveyor leaves out, such as an array."""


class TableInfo(BaseModel):
    source_ref: str
    columns: list[TableColumn]
    total_rows: int
    table_version: int | None = None


@runtime_checkable
class DataSource(Protocol):
    scheme: str

    def describe(self, ref: str) -> TableInfo: ...

    def load(
        self,
        ref: str,
        *,
        columns: list[str] | None,
        task: TaskSpec,
        max_rows: int,
        seed: int,
        version: int | None = None,
    ) -> LoadedData: ...


_sources: dict[str, DataSource] = {}
_plugins_loaded = False


def register_source(source: DataSource) -> None:
    """Add a source. A later one with the same scheme replaces the earlier one."""
    _sources[source.scheme] = source


def get_source(scheme: str) -> DataSource:
    """The source for a scheme, with ``INVALID_REFERENCE`` for one that nobody registered."""
    global _plugins_loaded
    if "uc" not in _sources:
        from surveyor.io.sources.unity_catalog import UnityCatalogSource

        _sources.setdefault("uc", UnityCatalogSource())
    if scheme not in _sources and not _plugins_loaded:
        _plugins_loaded = True
        for entry in entry_points(group=ENTRY_POINT_GROUP):
            try:
                found = entry.load()
                _sources.setdefault(entry.name, found() if isinstance(found, type) else found)
            except Exception as exc:
                logger.warning(
                    "The data source %r did not load (%s).", entry.name, type(exc).__name__
                )
    if scheme not in _sources:
        raise InputError(
            f"No data source reads references that start with {scheme}://.",
            code=ErrorCode.INVALID_REFERENCE,
            hint=f"Use a file path or one of: {', '.join(f'{s}://' for s in sorted(_sources))}.",
            details={"scheme": scheme, "valid": sorted(_sources)},
        )
    return _sources[scheme]


def scheme_of(ref: object) -> str | None:
    """The scheme of a text reference, or None for a file path or anything that is not text."""
    match = _SCHEME.match(ref) if isinstance(ref, str) else None
    return match.group(1).lower() if match else None


def resolve(
    ref: Any,
    *,
    task: TaskSpec | None = None,
    config: SurveyConfig | None = None,
    columns: Sequence[str] | None = None,
    version: int | None = None,
) -> LoadedData:
    """Load whatever ``ref`` points at.

    ``task`` matters only for a table that is too large to load whole: its group columns decide
    what is sampled. ``version`` reads an older version of a table that keeps a history.
    """
    from surveyor.io.sources import spark

    settings = config or SurveyConfig()
    spec = task or TaskSpec()
    limit, seed = settings.connectors.max_load_rows, settings.seed
    wanted = list(columns) if columns is not None else None
    scheme = scheme_of(ref)
    if scheme is not None:
        return get_source(scheme).load(
            ref, columns=wanted, task=spec, max_rows=limit, seed=seed, version=version
        )
    if version is not None:
        raise InputError(
            "Only a table reference, such as uc://catalog.schema.table, has versions.",
            code=ErrorCode.INVALID_REFERENCE,
            hint="Leave the table version out for a file or for data in memory.",
        )
    if isinstance(ref, pd.DataFrame):
        frame = ref if wanted is None else ref[wanted]
        return LoadedData(frame, SourceInfo(total_rows=len(frame), loaded_rows=len(frame)))
    if spark.is_spark_frame(ref):
        return spark.load_frame(
            ref,
            source_ref=None,
            loader="spark",
            columns=wanted,
            task=spec,
            max_rows=limit,
            seed=seed,
        )
    if not isinstance(ref, (str, os.PathLike)):
        raise InputError(
            f"Surveyor cannot read a {type(ref).__name__}.",
            code=ErrorCode.UNSUPPORTED_FORMAT,
            hint="Pass a pandas DataFrame, a Spark DataFrame, a file path, or a reference such "
            "as uc://catalog.schema.table.",
        )
    read = files.read(Path(ref), na_values=settings.io.na_values, thousands=settings.io.thousands)
    frame = read.frame if wanted is None else read.frame[wanted]
    info = SourceInfo(
        source_ref=Path(ref).name,
        loader=read.loader,
        encoding=read.encoding,
        total_rows=len(frame),
        loaded_rows=len(frame),
        warnings=read.warnings,
    )
    return LoadedData(frame, info)


__all__ = [
    "ENTRY_POINT_GROUP",
    "DataSource",
    "LoadedData",
    "SourceInfo",
    "TableColumn",
    "TableInfo",
    "get_source",
    "register_source",
    "resolve",
    "scheme_of",
]
