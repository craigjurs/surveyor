"""Report tables: keep the result of every survey where it can be queried (SPEC-09 4.7).

A sink is ``uc://<catalog>.<schema>`` or a local folder. Each holds two tables, ``surveyor_runs``
with one row for each survey and ``surveyor_checks`` with one row for each check of each survey.
Writing only ever adds rows, and creates the tables when they are missing. A report holds no raw
rows, so these tables can be shared more widely than the data they describe.

A local sink is a folder with one Parquet file for each run in ``surveyor_runs/`` and in
``surveyor_checks/``. ``pandas.read_parquet`` reads either folder as one table.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel

from surveyor.core.errors import ErrorCode, InputError
from surveyor.io.sources import sampling, scheme_of
from surveyor.io.sources import unity_catalog as uc
from surveyor.report.json_io import dumps, loads
from surveyor.report.models import Report, make_run_id

RUNS, CHECKS = "surveyor_runs", "surveyor_checks"
# Column name and SQL type, in table order.
RUNS_COLUMNS = (
    ("run_id", "STRING"),
    ("generated_at", "TIMESTAMP"),
    ("source_ref", "STRING"),
    ("table_version", "BIGINT"),
    ("task_type", "STRING"),
    ("target", "STRING"),
    ("overall_score", "DOUBLE"),
    ("confidence", "DOUBLE"),
    ("grade", "STRING"),
    ("verdict", "STRING"),
    ("n_blocking", "INT"),
    ("total_rows", "BIGINT"),
    ("loaded_rows", "BIGINT"),
    ("sample_fraction", "DOUBLE"),
    ("surveyor_version", "STRING"),
    ("rubric_version", "STRING"),
    ("fingerprint", "STRING"),
    ("config_digest", "STRING"),
    ("report_json", "STRING"),
)
CHECKS_COLUMNS = (
    ("run_id", "STRING"),
    ("check_id", "STRING"),
    ("check_version", "STRING"),
    ("category", "STRING"),
    ("title", "STRING"),
    ("score", "DOUBLE"),
    ("severity", "STRING"),
    ("confidence", "DOUBLE"),
    ("blocking", "BOOLEAN"),
    ("summary", "STRING"),
    ("recommendations_json", "STRING"),
    ("evidence_json", "STRING"),
)
_PANDAS: dict[str, Any] = {
    "STRING": "object",
    "BIGINT": "Int64",
    "INT": "Int32",
    "DOUBLE": "float64",
    "BOOLEAN": "bool",
    "TIMESTAMP": "datetime64[us, UTC]",
}
_RUN_ID = re.compile(r"^[0-9a-f]{16}$")


class WriteResult(BaseModel):
    sink: str
    run_id: str
    runs_table: str
    checks_table: str
    n_checks: int
    already_stored: bool
    """True when this run was in the sink before. Nothing is written twice."""


def run_row(report: Report) -> dict[str, Any]:
    """The ``surveyor_runs`` row of a report."""
    data, overall = report.dataset, report.overall
    return {
        "run_id": report.run_id or make_run_id(report),
        "generated_at": report.generated_at,
        "source_ref": data.source_ref or data.source,
        "table_version": data.table_version,
        "task_type": report.task.type.value,
        "target": report.task.target,
        "overall_score": overall.score,
        "confidence": overall.confidence,
        "grade": overall.grade,
        "verdict": overall.verdict.value,
        "n_blocking": len(overall.blocking_failures),
        "total_rows": data.total_rows if data.total_rows is not None else data.n_rows,
        "loaded_rows": data.loaded_rows if data.loaded_rows is not None else data.n_rows,
        "sample_fraction": 1.0 if data.sample_fraction is None else data.sample_fraction,
        "surveyor_version": report.surveyor_version,
        "rubric_version": report.rubric_version,
        "fingerprint": data.fingerprint,
        "config_digest": report.config_digest,
        "report_json": dumps(report),
    }


def check_rows(report: Report) -> list[dict[str, Any]]:
    """The ``surveyor_checks`` rows of a report."""
    run_id = report.run_id or make_run_id(report)
    body = report.model_dump(mode="json")["results"]
    return [
        {
            "run_id": run_id,
            "check_id": result.check_id,
            "check_version": result.check_version,
            "category": result.category,
            "title": result.title,
            "score": result.score,
            "severity": result.severity.value,
            "confidence": result.confidence,
            "blocking": result.blocking,
            "summary": result.summary,
            "recommendations_json": json.dumps(as_json["recommendations"], ensure_ascii=False),
            "evidence_json": json.dumps(as_json["evidence"], ensure_ascii=False, allow_nan=False),
        }
        for result, as_json in zip(report.results, body, strict=True)
    ]


def frames(report: Report) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Both tables as typed DataFrames."""
    runs = _typed([run_row(report)], RUNS_COLUMNS)
    return runs, _typed(check_rows(report), CHECKS_COLUMNS)


def _typed(rows: list[dict[str, Any]], columns: Sequence[tuple[str, str]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=[name for name, _ in columns])
    for name, kind in columns:
        if kind == "TIMESTAMP":
            frame[name] = pd.to_datetime(frame[name], utc=True).astype(_PANDAS[kind])
        elif kind == "DOUBLE":
            frame[name] = pd.to_numeric(frame[name], errors="coerce").astype("float64")
        else:
            frame[name] = frame[name].astype(_PANDAS[kind])
    return frame


def write_report(report: Report, sink: str | Path) -> WriteResult:
    """Append a report to a sink and say what was written (R-09.26)."""
    return _sink(sink).write(report)


def load_run(sink: str | Path, run_id: str) -> Report:
    """The stored report of one run."""
    if not _RUN_ID.match(run_id):
        raise InputError(
            f"{run_id!r} is not a run ID.",
            code=ErrorCode.INVALID_REFERENCE,
            hint="A run ID is 16 characters, 0-9 and a-f. It is 'run_id' in a report, and "
            "'surveyor scan --write-to' prints it.",
        )
    text = _sink(sink).read(run_id)
    if text is None:
        raise InputError(
            f"Run {run_id} is not in {sink}.",
            code=ErrorCode.SCAN_NOT_FOUND,
            hint=f"Look at the run_id column of {RUNS} in that sink.",
            details={"run_id": run_id},
        )
    return loads(text)


class LocalSink:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def _file(self, table: str, run_id: str) -> Path:
        return self.folder / table / f"{run_id}.parquet"

    def write(self, report: Report) -> WriteResult:
        _need_pyarrow()
        runs, checks = frames(report)
        run_id = str(runs["run_id"].iloc[0])
        targets = (self._file(RUNS, run_id), self._file(CHECKS, run_id))
        stored = all(path.is_file() for path in targets)
        if not stored:
            try:
                for path, frame in zip(targets, (runs, checks), strict=True):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    frame.to_parquet(path, engine="pyarrow", index=False)
            except OSError as exc:
                raise InputError(
                    f"Could not write the report tables to {self.folder}: {exc.strerror}.",
                    code=ErrorCode.OUTPUT_ERROR,
                    hint="Choose a folder you can write to.",
                ) from None
        return WriteResult(
            sink=str(self.folder),
            run_id=run_id,
            runs_table=str(self.folder / RUNS),
            checks_table=str(self.folder / CHECKS),
            n_checks=len(checks),
            already_stored=stored,
        )

    def read(self, run_id: str) -> str | None:
        _need_pyarrow()
        path = self._file(RUNS, run_id)
        if not path.is_file():
            return None
        return str(pd.read_parquet(path, engine="pyarrow")["report_json"].iloc[0])


def create_statement(table: str, columns: Sequence[tuple[str, str]]) -> str:
    listed = ", ".join(f"{sampling.quote(name)} {kind}" for name, kind in columns)
    return f"CREATE TABLE IF NOT EXISTS {table} ({listed})"


def insert_statement(table: str, columns: Sequence[tuple[str, str]]) -> str:
    names = ", ".join(sampling.quote(name) for name, _ in columns)
    return f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' for _ in columns)})"


def stored_statement(table: str, run_id: str) -> str:
    """``run_id`` has passed ``_RUN_ID``, so it is safe inside quotes."""
    assert _RUN_ID.match(run_id)
    return f"SELECT `report_json` FROM {table} WHERE `run_id` = '{run_id}' LIMIT 1"


class UnityCatalogSink:
    """``session`` and ``connect`` replace the automatic choice of backend, mainly for tests."""

    def __init__(
        self,
        ref: str,
        session: Any | None = None,
        connect: Callable[[], Any] | None = None,
    ) -> None:
        self.ref = ref
        catalog, schema = uc.parse(ref, parts=2)
        self.runs = uc.quoted((catalog, schema, RUNS))
        self.checks = uc.quoted((catalog, schema, CHECKS))
        self._session, self._connect = session, connect

    def write(self, report: Report) -> WriteResult:
        runs, checks = frames(report)
        run_id = str(runs["run_id"].iloc[0])
        with uc.guarded(self.ref, "write to"):
            stored = self.read(run_id, missing_table_ok=True) is not None
            if not stored:
                # The run row goes last. It is what "stored" looks for, so a write that failed
                # halfway is tried again in full and is never taken for a finished one.
                self._append(self.checks, CHECKS_COLUMNS, checks)
                self._append(self.runs, RUNS_COLUMNS, runs)
        return WriteResult(
            sink=self.ref,
            run_id=run_id,
            runs_table=self.runs.replace("`", ""),
            checks_table=self.checks.replace("`", ""),
            n_checks=len(checks),
            already_stored=stored,
        )

    def read(self, run_id: str, missing_table_ok: bool = False) -> str | None:
        statement = stored_statement(self.runs, run_id)
        try:
            with uc.session_or_connection(self._session, self._connect) as (session, run):
                if session is not None:
                    found = session.sql(statement).toPandas()
                else:
                    assert run is not None
                    found = run(statement)
        except Exception as exc:
            error = uc.translate(exc, self.ref)
            if missing_table_ok and error.code is ErrorCode.INPUT_NOT_FOUND:
                return None
            raise error from None
        return None if found.empty else str(found.iloc[0, 0])

    def _append(self, table: str, columns: Sequence[tuple[str, str]], frame: pd.DataFrame) -> None:
        session = uc.pick_session(self._session, self._connect)
        if session is not None:
            ddl = ", ".join(f"{sampling.quote(name)} {kind}" for name, kind in columns)
            rows = [tuple(_plain(v) for v in row) for row in frame.itertuples(index=False)]
            session.createDataFrame(rows, schema=ddl).write.mode("append").saveAsTable(table)
            return
        connection = (self._connect or uc.connect)()
        try:
            with closing(connection.cursor()) as cursor:
                cursor.execute(create_statement(table, columns))
                statement = insert_statement(table, columns)
                for row in frame.itertuples(index=False):
                    cursor.execute(statement, [_plain(v) for v in row])
        finally:
            if hasattr(connection, "close"):
                connection.close()


def _plain(value: Any) -> Any:
    """A pandas or numpy value as the Python value a database driver expects."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, float) and value != value:
        return None
    return value.item() if hasattr(value, "item") else value


def _sink(sink: str | Path) -> LocalSink | UnityCatalogSink:
    scheme = scheme_of(sink)
    if scheme == uc.SCHEME:
        return UnityCatalogSink(str(sink))
    if scheme is not None:
        raise InputError(
            f"Report tables cannot be written to {scheme}://.",
            code=ErrorCode.INVALID_REFERENCE,
            hint="Use uc://catalog.schema or a local folder.",
        )
    return LocalSink(Path(sink))


def _need_pyarrow() -> None:
    if find_spec("pyarrow") is None:
        raise InputError(
            "Report tables in a local folder are Parquet files, which need the package 'pyarrow'.",
            code=ErrorCode.MISSING_EXTRA,
            hint='Install the extra "io": pip install "data-surveyor[io]"',
            details={"extra": "io", "package": "pyarrow"},
        )
