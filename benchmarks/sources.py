"""Loads benchmark datasets. Network data is cached with its SHA-256 (SPEC-CAL R-CAL.5)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from surveyor.testing import synth

CACHE_DIR = Path("~/.cache/surveyor/benchmarks").expanduser()


class HashMismatchError(RuntimeError):
    """Cached data is not the data the benchmark was recorded with."""


def load_source(
    source: str, *, sha256: str | None = None, cache_dir: Path = CACHE_DIR
) -> pd.DataFrame:
    """``kind:name``, where kind is ``sklearn``, ``synth``, ``gaussian``, ``reference`` or
    ``openml``. ``gaussian:4x20000`` is 20,000 rows of 4 independent standard normal columns."""
    kind, _, name = source.partition(":")
    if kind == "sklearn":
        from sklearn import datasets

        return getattr(datasets, name)(as_frame=True).frame
    if kind == "synth":
        made = getattr(synth, name)()
        return made[0] if isinstance(made, tuple) else made
    if kind == "gaussian":
        import numpy as np

        d, n = (int(part) for part in name.split("x"))
        values = np.random.default_rng(0).standard_normal((n, d))
        return pd.DataFrame(values, columns=[f"x{i}" for i in range(d)])
    if kind == "reference":
        from benchmarks.reference import reference_file
        from surveyor.io import read

        return read(reference_file(name)).frame
    if kind == "openml":

        def fetch() -> pd.DataFrame:
            from sklearn.datasets import fetch_openml

            return fetch_openml(data_id=int(name), as_frame=True, parser="liac-arff").frame

        return cached(f"openml-{name}", fetch, sha256=sha256, cache_dir=cache_dir)
    kinds = "sklearn:, synth:, gaussian:, reference: or openml:"
    raise ValueError(f"unknown source {source!r}; use {kinds}")


def cached(
    name: str,
    fetch: Callable[[], pd.DataFrame],
    *,
    sha256: str | None = None,
    cache_dir: Path = CACHE_DIR,
) -> pd.DataFrame:
    """Fetch once, then read from disk.

    The hash is recorded next to the file on first download. ``sha256`` from the manifest, when
    given, wins over the recorded one. Any mismatch raises.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{name}.csv"
    record = cache_dir / f"{name}.sha256"
    if not path.exists():
        path.write_text(fetch().to_csv(index=False), encoding="utf-8", newline="\n")
        record.write_text(_sha256(path) + "\n", encoding="utf-8")
    expected = sha256 or (record.read_text(encoding="utf-8").strip() if record.exists() else None)
    actual = _sha256(path)
    if expected is None:
        raise HashMismatchError(f"{path} has no recorded SHA-256; delete it and run again")
    if actual != expected:
        raise HashMismatchError(f"{path} has SHA-256 {actual}, expected {expected}")
    return pd.read_csv(path, low_memory=False)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
