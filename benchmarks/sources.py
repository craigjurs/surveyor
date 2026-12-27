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
    """``kind:name``, where kind is ``sklearn``, ``synth``, ``gaussian``, ``reference``,
    ``statsmodels``, ``series``, ``corpus``, ``hf`` or ``openml``. ``gaussian:4x20000`` is
    20,000 rows of 4 independent standard normal columns. ``corpus:pairs-2000-10`` is 2,000
    made-up prompt and response pairs on 10 topics. ``hf:owner/name/file.jsonl`` is one JSON
    Lines file of a dataset on the Hugging Face Hub."""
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
    if kind == "statsmodels":
        return _statsmodels(name)
    if kind == "series":
        return _series(name)
    if kind == "openml":

        def fetch() -> pd.DataFrame:
            from sklearn.datasets import fetch_openml

            return fetch_openml(data_id=int(name), as_frame=True, parser="liac-arff").frame

        return cached(f"openml-{name}", fetch, sha256=sha256, cache_dir=cache_dir)
    if kind == "corpus":
        return _corpus(name)
    if kind == "hf":
        return cached(
            "hf-" + name.replace("/", "--"),
            lambda: _hugging_face(name),
            sha256=sha256,
            cache_dir=cache_dir,
        )
    kinds = (
        "sklearn:, synth:, gaussian:, reference:, statsmodels:, series:, corpus:, hf: or openml:"
    )
    raise ValueError(f"unknown source {source!r}; use {kinds}")


def _corpus(name: str) -> pd.DataFrame:
    """``pairs-N-TOPICS`` or ``documents-N-TOPICS``, with seed 1."""
    kind, n, topics = name.split("-")
    return synth.make_corpus(int(n), topics=int(topics), seed=1, kind=kind.rstrip("s"))


def _hugging_face(name: str) -> pd.DataFrame:
    """One JSON Lines file, fetched as a file. Nothing of the dataset is run."""
    import io
    import urllib.request

    owner, dataset, file = name.split("/", 2)
    address = f"https://huggingface.co/datasets/{owner}/{dataset}/resolve/main/{file}"
    with urllib.request.urlopen(address, timeout=120) as response:
        data = response.read()
    return pd.read_json(io.BytesIO(data), lines=True)


def _statsmodels(name: str) -> pd.DataFrame:
    """A dataset that ships with statsmodels, as a time column and one series."""
    from statsmodels import datasets

    if name == "co2":  # weekly, Mauna Loa 1958 to 2001, with some weeks missing
        data = datasets.co2.load_pandas().data
        return pd.DataFrame({"week": data.index, "co2": data["co2"].to_numpy()})
    if name == "sunspots":  # yearly, 1700 to 2008
        data = datasets.sunspots.load_pandas().data
        return pd.DataFrame({"year": data["YEAR"].astype(int), "sunspots": data["SUNACTIVITY"]})
    if name == "realgdp":  # quarterly, United States 1959 to 2009
        data = datasets.macrodata.load_pandas().data
        quarters = pd.PeriodIndex.from_fields(
            year=data["year"].astype(int), quarter=data["quarter"].astype(int), freq="Q"
        )
        return pd.DataFrame({"quarter": quarters.to_timestamp(), "realgdp": data["realgdp"]})
    raise ValueError(f"unknown statsmodels dataset {name!r}; use co2, sunspots or realgdp")


def _series(name: str) -> pd.DataFrame:
    """A made-up daily series: ``white_noise``, ``random_walk``, ``short``, ``weekly`` (two
    years with a season of 7) or ``weekly_spikes`` (the same with 60 unusual values)."""
    import numpy as np

    if name == "white_noise":
        return synth.make_series(1000, "D", season=1, trend=0.0, noise=1.0)
    if name == "random_walk":
        steps = np.random.default_rng(0).standard_normal(1000)
        return synth.make_series(1000, "D", season=1).assign(y=100.0 + steps.cumsum())
    if name == "short":
        return synth.make_series(40, "D", season=7, trend=0.0, noise=1.0)
    if name in ("weekly", "weekly_spikes"):
        clean = synth.make_series(730, "D", season=7, trend=0.0, noise=2.0)
        return clean if name == "weekly" else synth.with_spikes(clean, 60, size=10.0)
    raise ValueError(
        f"unknown series {name!r}; use white_noise, random_walk, short, weekly or weekly_spikes"
    )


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
