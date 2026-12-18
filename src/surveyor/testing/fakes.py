"""Stand-ins for a Databricks SQL warehouse and a Spark session (SPEC-09 7.1).

They let a test, or the author of a new data source, run the Unity Catalog loader and the report
tables with no Databricks at all. A ``FakeWarehouse`` holds pandas tables. It understands exactly
the statements that Surveyor sends, records each one, and refuses everything else.

The sampling filter is evaluated by ``reference_buckets``. It is not Spark's ``xxhash64``: the
rows it keeps differ from the rows a real warehouse keeps. It has the same properties, which is
what the tests need: the same rows every time for a seed, equal rows kept or dropped together, and
about the fraction that was asked for.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.io.sources.sampling import BUCKETS

_NAME = r"((?:`[^`]+`\.?)+)"
_DESCRIBE = re.compile(rf"^DESCRIBE TABLE {_NAME}$")
_HISTORY = re.compile(rf"^DESCRIBE HISTORY {_NAME} LIMIT 1$")
_COUNT = re.compile(rf"^SELECT COUNT\(\*\) AS n FROM {_NAME}(?: VERSION AS OF (\d+))?$")
_SELECT = re.compile(
    rf"^SELECT (.+?) FROM {_NAME}(?: VERSION AS OF (\d+))?(?: WHERE (.+))?$", re.DOTALL
)
_FILTER = re.compile(r"^pmod\(xxhash64\((\d+), (.+)\), (\d+)\) < (\d+)$")
_STORED = re.compile(rf"^SELECT `report_json` FROM {_NAME} WHERE `run_id` = '([0-9a-f]+)' LIMIT 1$")
_CREATE = re.compile(rf"^CREATE TABLE IF NOT EXISTS {_NAME} \((.+)\)$")
_INSERT = re.compile(rf"^INSERT INTO {_NAME} \((.+)\) VALUES \(([?, ]+)\)$")
_QUOTED = re.compile(r"`((?:[^`]|``)+)`")


def reference_buckets(
    frame: pd.DataFrame, columns: Sequence[str], seed: int
) -> npt.NDArray[np.uint64]:
    """The hash bucket of each row, 0 to 999,999, from the values in ``columns`` and the seed."""
    part = frame[list(columns)]
    try:
        hashes = pd.util.hash_pandas_object(part, index=False)
    except (TypeError, ValueError):
        hashes = pd.util.hash_pandas_object(part.astype(str), index=False)
    mixed = hashes.to_numpy(dtype=np.uint64) ^ np.uint64((seed * 0x9E3779B97F4A7C15) % 2**64)
    mixed = (mixed ^ (mixed >> np.uint64(33))) * np.uint64(0xFF51AFD7ED558CCD)
    return (mixed >> np.uint64(24)) % np.uint64(BUCKETS)


def apply_filter(frame: pd.DataFrame, condition: str) -> pd.DataFrame:
    """The rows of ``frame`` that pass a sampling condition from ``filter_expression``."""
    match = _FILTER.match(condition)
    if match is None:
        raise ValueError("[PARSE_SYNTAX_ERROR] the fake only knows the sampling condition")
    seed, names, buckets, threshold = match.groups()
    columns = [n.replace("``", "`") for n in _QUOTED.findall(names)]
    assert int(buckets) == BUCKETS
    keep = reference_buckets(frame, columns, int(seed)) < np.uint64(int(threshold))
    return frame.loc[keep].reset_index(drop=True)


def sql_type(dtype: Any) -> str:
    if pd.api.types.is_bool_dtype(dtype):
        return "boolean"
    if pd.api.types.is_integer_dtype(dtype):
        return "bigint"
    if pd.api.types.is_float_dtype(dtype):
        return "double"
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return "timestamp"
    return "string"


def _plain(name: str) -> str:
    return name.replace("`", "")


def _columns(listed: str) -> list[str]:
    return [n.replace("``", "`") for n in _QUOTED.findall(listed)]


class FakeWarehouse:
    """Tables by name (``catalog.schema.table``), each with one or more versions.

    ``types`` overrides the SQL type of a column: ``{"main.s.t": {"tags": "array<string>"}}``.
    ``denied`` names tables that the person may not read. ``secret`` is put into the error
    messages, to test that Surveyor never repeats them (R-09.16).
    """

    def __init__(
        self,
        tables: dict[str, pd.DataFrame] | None = None,
        types: dict[str, dict[str, str]] | None = None,
        denied: Sequence[str] = (),
        history: bool = True,
        secret: str = "dapi-not-a-real-token",
    ) -> None:
        self.versions: dict[str, list[pd.DataFrame]] = {
            name: [frame] for name, frame in (tables or {}).items()
        }
        self.types = types or {}
        self.denied = set(denied)
        self.history = history
        self.secret = secret
        self.statements: list[str] = []

    def add_version(self, name: str, frame: pd.DataFrame) -> None:
        self.versions.setdefault(name, []).append(frame)

    def table(self, name: str, version: int | None = None) -> pd.DataFrame:
        name = _plain(name)
        if name in self.denied:
            raise RuntimeError(
                f"[INSUFFICIENT_PERMISSIONS] User does not have SELECT on {name}. "
                f"token={self.secret}"
            )
        if name not in self.versions:
            raise RuntimeError(
                f"[TABLE_OR_VIEW_NOT_FOUND] {name} cannot be found. host=secret.example "
                f"token={self.secret}"
            )
        found = self.versions[name]
        return found[-1 if version is None else version]

    def described(self, name: str) -> list[tuple[str, str]]:
        frame, given = self.table(name), self.types.get(_plain(name), {})
        return [(str(c), given.get(str(c), sql_type(frame[c].dtype))) for c in frame.columns]

    def connect(self) -> FakeConnection:
        return FakeConnection(self)

    def session(self) -> FakeSpark:
        return FakeSpark(self)

    def run(self, statement: str, parameters: Sequence[Any] | None = None) -> pd.DataFrame:
        """Carry out one statement and return its rows."""
        self.statements.append(statement)
        if match := _DESCRIBE.match(statement):
            rows: list[tuple[str, str, str | None]]
            rows = [(n, t, None) for n, t in self.described(match.group(1))]
            rows += [("", "", ""), ("# Partition Information", "", "")]
            return pd.DataFrame(rows, columns=["col_name", "data_type", "comment"])
        if match := _HISTORY.match(statement):
            self.table(match.group(1))
            if not self.history:
                raise RuntimeError("[DELTA_ONLY_OPERATION] DESCRIBE HISTORY needs a Delta table")
            newest = len(self.versions[_plain(match.group(1))]) - 1
            return pd.DataFrame({"version": [newest], "operation": ["WRITE"]})
        if match := _COUNT.match(statement):
            version = None if match.group(2) is None else int(match.group(2))
            return pd.DataFrame({"n": [len(self.table(match.group(1), version))]})
        if match := _STORED.match(statement):
            frame = self.table(match.group(1))
            return frame.loc[frame["run_id"] == match.group(2), ["report_json"]].head(1)
        if match := _CREATE.match(statement):
            name = _plain(match.group(1))
            if name not in self.versions:
                self.versions[name] = [pd.DataFrame(columns=_columns(match.group(2)))]
            return pd.DataFrame()
        if match := _INSERT.match(statement):
            name, names = _plain(match.group(1)), _columns(match.group(2))
            assert parameters is not None and len(parameters) == len(names)
            row = pd.DataFrame([dict(zip(names, parameters, strict=True))], columns=names)
            old = self.table(name)
            self.versions[name][-1] = row if old.empty else pd.concat([old, row], ignore_index=True)
            return pd.DataFrame()
        if match := _SELECT.match(statement):
            listed, name, as_of, where = match.groups()
            frame = self.table(name, None if as_of is None else int(as_of))
            if where:
                frame = apply_filter(frame, where)
            return frame[_columns(listed)].reset_index(drop=True)
        raise RuntimeError("[PARSE_SYNTAX_ERROR] the fake warehouse does not know this statement")


class _ArrowTable:
    def __init__(self, frame: pd.DataFrame) -> None:
        self._frame = frame

    def to_pandas(self) -> pd.DataFrame:
        return self._frame


class FakeCursor:
    def __init__(self, warehouse: FakeWarehouse, arrow: bool) -> None:
        self._warehouse, self._arrow = warehouse, arrow
        self._result = pd.DataFrame()
        self.description: list[tuple[str, None]] = []

    def execute(self, statement: str, parameters: Sequence[Any] | None = None) -> None:
        self._result = self._warehouse.run(statement, parameters)
        self.description = [(str(name), None) for name in self._result.columns]

    def fetchall_arrow(self) -> _ArrowTable:
        if not self._arrow:
            raise ImportError("pyarrow is not installed")
        return _ArrowTable(self._result)

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._result.itertuples(index=False, name=None))

    def close(self) -> None:
        pass


class FakeConnection:
    """What ``databricks.sql.connect`` returns, as far as Surveyor uses it."""

    def __init__(self, warehouse: FakeWarehouse, arrow: bool = True) -> None:
        self._warehouse, self._arrow = warehouse, arrow
        self.closed = False

    def cursor(self) -> FakeCursor:
        return FakeCursor(self._warehouse, self._arrow)

    def close(self) -> None:
        self.closed = True


class FakeSparkFrame:
    """The five things Surveyor asks of a Spark DataFrame."""

    def __init__(self, frame: pd.DataFrame, types: dict[str, str] | None = None) -> None:
        self._frame, self._types = frame, types or {}
        self.conditions: list[str] = []

    @property
    def dtypes(self) -> list[tuple[str, str]]:
        return [
            (str(c), self._types.get(str(c), sql_type(self._frame[c].dtype)))
            for c in self._frame.columns
        ]

    def count(self) -> int:
        return len(self._frame)

    def select(self, *columns: str) -> FakeSparkFrame:
        names = [n for column in columns for n in _columns(column)]
        return self._next(self._frame[names])

    def filter(self, condition: str) -> FakeSparkFrame:
        out = self._next(apply_filter(self._frame, condition))
        out.conditions.append(condition)
        return out

    def toPandas(self) -> pd.DataFrame:
        return self._frame.reset_index(drop=True)

    def _next(self, frame: pd.DataFrame) -> FakeSparkFrame:
        out = FakeSparkFrame(frame, self._types)
        out.conditions = list(self.conditions)
        return out


class _Reader:
    def __init__(self, spark: FakeSpark, version: int | None = None) -> None:
        self._spark, self._version = spark, version

    def option(self, key: str, value: Any) -> _Reader:
        assert key == "versionAsOf"
        return _Reader(self._spark, int(value))

    def table(self, name: str) -> FakeSparkFrame:
        return self._spark.table(name, self._version)


class _Writer:
    def __init__(self, spark: FakeSpark, frame: pd.DataFrame) -> None:
        self._spark, self._frame, self._mode = spark, frame, ""

    def mode(self, mode: str) -> _Writer:
        self._mode = mode
        return self

    def saveAsTable(self, name: str) -> None:
        assert self._mode == "append", "Surveyor only ever appends"
        warehouse, name = self._spark.warehouse, _plain(name)
        if name in warehouse.denied:
            raise RuntimeError(f"[PERMISSION_DENIED] no CREATE TABLE. token={warehouse.secret}")
        old = warehouse.versions.get(name)
        new = self._frame if not old else pd.concat([old[-1], self._frame], ignore_index=True)
        warehouse.versions[name] = [new]
        self._spark.saved.append(name)


class _Created:
    def __init__(self, spark: FakeSpark, frame: pd.DataFrame) -> None:
        self.write = _Writer(spark, frame)


class FakeSpark:
    """A Spark session over a ``FakeWarehouse``."""

    def __init__(self, warehouse: FakeWarehouse) -> None:
        self.warehouse = warehouse
        self.saved: list[str] = []
        self.read = _Reader(self)

    def table(self, name: str, version: int | None = None) -> FakeSparkFrame:
        frame = self.warehouse.table(name, version)
        return FakeSparkFrame(frame, self.warehouse.types.get(_plain(name), {}))

    def sql(self, statement: str) -> FakeSparkFrame:
        return FakeSparkFrame(self.warehouse.run(statement))

    def createDataFrame(self, rows: Sequence[Sequence[Any]], schema: str) -> _Created:
        names = [part.rsplit(" ", 1)[0] for part in schema.split(", ")]
        return _Created(self, pd.DataFrame(list(rows), columns=_columns(", ".join(names))))
