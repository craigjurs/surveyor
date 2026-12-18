"""Unity Catalog tables: ``uc://<catalog>.<schema>.<table>`` (SPEC-09 4.5).

The loader only reads. Every statement it can send is built by one of the four ``*_statement``
functions below and starts with ``SELECT`` or ``DESCRIBE`` (R-09.5). Names are checked against a
pattern and then quoted, and nothing the caller passes is ever used as SQL text (R-09.4).

Two backends (R-09.6): the Spark session of this process if there is one, otherwise a SQL
warehouse through ``databricks-sql-connector``. Either way the read happens as the person who runs
it, so the catalog's permissions, row filters and column masks apply.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from importlib import import_module
from typing import Any

import pandas as pd

from surveyor.core.errors import ErrorCode, InputError, SurveyorError
from surveyor.core.task import TaskSpec
from surveyor.io.sources import LoadedData, TableColumn, TableInfo, sampling, spark, tables

SCHEME = "uc"
PREFIX = f"{SCHEME}://"
READ_ONLY = ("SELECT", "DESCRIBE", "SHOW")
_PART = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_HTTP_PATH = "DATABRICKS_HTTP_PATH"
_WAREHOUSE = "DATABRICKS_WAREHOUSE_ID"
EXTRA_HINT = "Install it with: pip install 'data-surveyor[databricks]'"

Run = Callable[[str], pd.DataFrame]
"""Send one statement and return its rows."""


def parse(ref: str, parts: int = 3) -> tuple[str, ...]:
    """The name parts of a reference. Each must be letters, digits and underscores (R-09.4)."""
    shape = "catalog.schema.table" if parts == 3 else "catalog.schema"
    names = ref[len(PREFIX) :].split(".") if ref.startswith(PREFIX) else []
    if len(names) != parts or not all(_PART.match(name) for name in names):
        raise InputError(
            f"{ref!r} is not a reference of the form {PREFIX}{shape}.",
            code=ErrorCode.INVALID_REFERENCE,
            hint="Each part may hold letters, digits and underscores, and must not start with a "
            "digit. Make a view with such a name if the table has another one.",
            details={"reference": ref},
        )
    return tuple(names)


def quoted(names: Sequence[str]) -> str:
    return ".".join(sampling.quote(name) for name in names)


def _as_of(version: int | None) -> str:
    return "" if version is None else f" VERSION AS OF {int(version)}"


def describe_statement(table: str) -> str:
    return f"DESCRIBE TABLE {table}"


def history_statement(table: str) -> str:
    return f"DESCRIBE HISTORY {table} LIMIT 1"


def count_statement(table: str, version: int | None = None) -> str:
    return f"SELECT COUNT(*) AS n FROM {table}{_as_of(version)}"


def select_statement(
    table: str, columns: Sequence[str], where: str | None = None, version: int | None = None
) -> str:
    """``columns`` are quoted names. ``where`` comes from ``sampling.filter_expression``."""
    chosen = ", ".join(columns) if columns else "1 AS surveyor_no_columns"
    condition = f" WHERE {where}" if where else ""
    return f"SELECT {chosen} FROM {table}{_as_of(version)}{condition}"


class SqlTable:
    """A table behind a SQL connection, with the methods ``spark.load_frame`` uses."""

    def __init__(
        self,
        run: Run,
        table: str,
        version: int | None = None,
        columns: Sequence[str] | None = None,
        where: str | None = None,
    ) -> None:
        self._run, self._table, self._version = run, table, version
        self._columns, self._where = columns, where

    @property
    def dtypes(self) -> tables.Described:
        found = self._run(describe_statement(self._table))
        out: tables.Described = []
        for name, kind in zip(found.iloc[:, 0], found.iloc[:, 1], strict=True):
            # After the columns, DESCRIBE lists partitions under a heading that starts with "#".
            if not isinstance(name, str) or not name.strip() or name.startswith("#"):
                break
            out.append((name, str(kind)))
        return out

    def count(self) -> int:
        return int(self._run(count_statement(self._table, self._version)).to_numpy()[0, 0])

    def select(self, *columns: str) -> SqlTable:
        return SqlTable(self._run, self._table, self._version, columns, self._where)

    def filter(self, condition: str) -> SqlTable:
        return SqlTable(self._run, self._table, self._version, self._columns, condition)

    def toPandas(self) -> pd.DataFrame:
        columns = self._columns
        if columns is None:
            columns = [sampling.quote(name) for name, _ in self.dtypes]
        found = self._run(select_statement(self._table, columns, self._where, self._version))
        return found if columns else found.iloc[:, :0]


def runner(connection: Any) -> Run:
    """A ``Run`` over a DB-API connection. Arrow is used when the driver has it."""

    def run(statement: str) -> pd.DataFrame:
        with closing(connection.cursor()) as cursor:
            cursor.execute(statement)
            if hasattr(cursor, "fetchall_arrow"):
                try:
                    frame: pd.DataFrame = cursor.fetchall_arrow().to_pandas()
                    return frame
                except (ImportError, NotImplementedError, AttributeError):
                    pass  # no pyarrow: read the rows one by one
            names = [column[0] for column in cursor.description]
            return pd.DataFrame.from_records([tuple(r) for r in cursor.fetchall()], columns=names)

    return run


def connect() -> Any:
    """A connection to a SQL warehouse, with the sign-in that the Databricks tools already use.

    The host and the credentials come from the environment or the CLI profile, through
    ``databricks-sdk``. Surveyor asks for no token and keeps none (R-09.16).
    """
    try:
        sql = import_module("databricks.sql")
        core = import_module("databricks.sdk.core")
    except ImportError:
        raise InputError(
            "Reading a Unity Catalog table outside Databricks needs the packages "
            "databricks-sql-connector and databricks-sdk.",
            code=ErrorCode.MISSING_EXTRA,
            hint=EXTRA_HINT,
            details={"extra": "databricks"},
        ) from None
    try:
        settings = core.Config()
        host = str(settings.host or "")
    except Exception:
        host = ""
    if not host:
        raise InputError(
            "No Databricks sign-in was found.",
            code=ErrorCode.PERMISSION_DENIED,
            hint="Sign in with 'databricks auth login', or set DATABRICKS_HOST and a credential.",
        )
    warehouse = os.environ.get(_WAREHOUSE) or getattr(settings, "warehouse_id", None)
    path = os.environ.get(_HTTP_PATH) or (f"/sql/1.0/warehouses/{warehouse}" if warehouse else "")
    if not path:
        raise InputError(
            "No SQL warehouse is set.",
            code=ErrorCode.CONFIG_ERROR,
            hint=f"Set {_WAREHOUSE} to the ID of a SQL warehouse, or {_HTTP_PATH} to its path.",
        )
    return sql.connect(
        server_hostname=host.split("://", 1)[-1].rstrip("/"),
        http_path=path,
        credentials_provider=lambda: settings.authenticate,
    )


_DENIED = ("PERMISSION_DENIED", "INSUFFICIENT_PERMISSIONS", "INSUFFICIENT_PRIVILEGES", "FORBIDDEN")
_SIGN_IN = ("UNAUTHENTICATED", "UNAUTHORIZED", "INVALID ACCESS TOKEN", "CREDENTIAL")
_MISSING = ("NOT_FOUND", "NOT FOUND", "DOES NOT EXIST", "NO_SUCH", "NOSUCH", "DOESNOTEXIST")


def translate(exc: BaseException, ref: str, action: str = "read") -> SurveyorError:
    """An error that says what to do. The original message can hold a host name or a token, so
    only its kind is used (R-09.16)."""
    text = f"{type(exc).__name__} {exc}".upper()
    if any(word in text for word in _DENIED):
        return InputError(
            f"You are not allowed to {action} {ref}.",
            code=ErrorCode.PERMISSION_DENIED,
            hint="Ask its owner for access. Reading a table needs SELECT on it, and USE CATALOG "
            "and USE SCHEMA on the catalog and schema above it.",
            details={"reference": ref},
        )
    if any(word in text for word in _SIGN_IN):
        return InputError(
            "Databricks did not accept the sign-in.",
            code=ErrorCode.PERMISSION_DENIED,
            hint="Sign in again with 'databricks auth login'.",
        )
    if any(word in text for word in _MISSING):
        return InputError(
            f"{ref} was not found.",
            code=ErrorCode.INPUT_NOT_FOUND,
            hint="Check the catalog, schema and table names. A table you may not see also "
            "counts as not found.",
            details={"reference": ref},
        )
    return InputError(
        f"Could not {action} {ref} ({type(exc).__name__}).",
        code=ErrorCode.INPUT_UNREADABLE if action == "read" else ErrorCode.OUTPUT_ERROR,
        hint="Run again with -vv. If the SQL warehouse was starting, wait and try once more.",
        details={"reference": ref},
    )


@contextmanager
def guarded(ref: str, action: str = "read") -> Iterator[None]:
    try:
        yield
    except SurveyorError:
        raise
    except Exception as exc:
        raise translate(exc, ref, action) from None


def pick_session(session: Any | None, connect_: Callable[[], Any] | None) -> Any | None:
    """The Spark session to use, or None when a warehouse connection is the way in."""
    if session is not None:
        return session
    return None if connect_ is not None else spark.active_session()


@contextmanager
def session_or_connection(
    session: Any | None = None, connect_: Callable[[], Any] | None = None
) -> Iterator[tuple[Any | None, Run | None]]:
    """``(spark session, None)`` when Spark is running here, else ``(None, run)`` over a new
    warehouse connection, which is closed at the end."""
    found = pick_session(session, connect_)
    if found is not None:
        yield found, None
        return
    connection = (connect_ or connect)()
    try:
        yield None, runner(connection)
    finally:
        if hasattr(connection, "close"):
            connection.close()


class UnityCatalogSource:
    """``session`` and ``connect`` replace the automatic choice of backend, mainly for tests."""

    scheme = SCHEME

    def __init__(
        self, session: Any | None = None, connect: Callable[[], Any] | None = None
    ) -> None:
        self._session, self._connect = session, connect

    @contextmanager
    def _table(self, ref: str, version: int | None) -> Iterator[tuple[Any, int | None, str]]:
        """The table as a frame, its version, and the name of the backend."""
        name = quoted(parse(ref))
        if version is not None and version < 0:
            raise InputError("A table version is 0 or more.", code=ErrorCode.INVALID_REFERENCE)
        with guarded(ref), session_or_connection(self._session, self._connect) as (session, run):
            if session is not None:
                reader = (
                    session.read.option("versionAsOf", version) if version is not None else session
                )
                frame = reader.table(name)
                run = lambda statement: session.sql(statement).toPandas()  # noqa: E731
            else:
                assert run is not None
                frame = SqlTable(run, name, version)
            yield (
                frame,
                version if version is not None else _latest_version(run, name),
                ("spark" if session is not None else "sql"),
            )

    def describe(self, ref: str) -> TableInfo:
        with self._table(ref, None) as (frame, version, _):
            described = [(str(n), str(t)) for n, t in frame.dtypes]
            kept, _ = tables.usable(described, None)
            names = {name for name, _ in kept}
            return TableInfo(
                source_ref=ref,
                columns=[TableColumn(name=n, type=t, loaded=n in names) for n, t in described],
                total_rows=int(frame.count()),
                table_version=version,
            )

    def load(
        self,
        ref: str,
        *,
        columns: list[str] | None,
        task: TaskSpec,
        max_rows: int,
        seed: int,
        version: int | None = None,
    ) -> LoadedData:
        with self._table(ref, version) as (frame, found_version, _):
            return spark.load_frame(
                frame,
                source_ref=ref,
                loader="unity_catalog",
                columns=columns,
                task=task,
                max_rows=max_rows,
                seed=seed,
                table_version=found_version,
            )


def _latest_version(run: Run, table: str) -> int | None:
    """The newest version of a table that keeps a history. None for a view, for a table of
    another kind, or when the person may not read the history."""
    try:
        found = run(history_statement(table))
        return int(found["version"].to_numpy()[0])
    except Exception:
        return None
