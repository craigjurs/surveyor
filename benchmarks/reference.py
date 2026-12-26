"""Reference datasets with known flaws, in ``data/reference/``.

    python -m benchmarks.reference            download the ones that git doesn't hold
    python -m benchmarks.reference hospital   compare Surveyor's findings with the answer key

Every file is checked against the SHA-256 in ``data/reference/datasets.toml``.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import urllib.request
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from benchmarks.sources import HashMismatchError
from surveyor import Report, survey

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

REFERENCE_DIR = Path(__file__).parents[1] / "data" / "reference"


def registry(folder: Path = REFERENCE_DIR) -> dict[str, dict[str, Any]]:
    return tomllib.loads((folder / "datasets.toml").read_text(encoding="utf-8"))


def download(url: str) -> bytes:
    """``requests`` is used when present, because some Python builds lack root certificates."""
    try:
        import requests
    except ImportError:
        with urllib.request.urlopen(url, timeout=120) as reply:
            return bytes(reply.read())
    reply = requests.get(url, timeout=120)
    reply.raise_for_status()
    return bytes(reply.content)


def reference_file(
    name: str, folder: Path = REFERENCE_DIR, fetch: Callable[[str], bytes] = download
) -> Path:
    """Path of ``dataset/file.csv``. Downloads it when it isn't there, and checks its hash."""
    dataset, _, file = name.partition("/")
    entry = registry(folder).get(dataset, {})
    expected = entry.get("sha256", {}).get(file)
    if expected is None:
        raise ValueError(f"unknown reference file {name!r}; see data/reference/datasets.toml")
    path = folder / dataset / file
    if not path.exists() and entry.get("built"):
        raise FileNotFoundError(
            f"{path} is built from its source: "
            f"run `python -m benchmarks.reference_series {dataset}`"
        )
    if not path.exists():
        body = fetch(entry["url"].format(file=file))
        if member := entry.get("member"):
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                body = archive.read(member)
        if header := entry.get("header"):
            body = header.encode() + b"\n" + body
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise HashMismatchError(f"{path} has SHA-256 {actual}, expected {expected}")
    return path


def findings(report: Report) -> dict[str, list[str]]:
    """Column name to the problems that the quality checks name for it."""
    found: dict[str, list[str]] = {}
    for result in report.results:
        if result.category != "quality":
            continue
        for column in result.evidence.get("columns", []):
            if result.check_id == "quality.types":
                notes = [flag.replace("_", " ") for flag in column["flags"]]
            elif result.check_id == "quality.cardinality":
                rare = column["n_rare_levels"]
                notes = [f"{rare} rare levels"] if rare else []
                notes += ["too many levels"] if column["high_cardinality"] else []
            elif result.check_id == "quality.outliers":
                notes = [f"{column['rate']:.1%} outliers"] if column["rate"] else []
            elif result.check_id == "quality.missing":
                notes = [f"{column['missing_rate']:.1%} missing"]
            else:
                notes = ["one value"] if result.check_id == "quality.constant" else []
            found.setdefault(column["name"], []).extend(notes)
    return found


def answer_key(dataset: str, folder: Path = REFERENCE_DIR) -> pd.DataFrame:
    """One row per column: cells that differ from the clean file, and what Surveyor says.

    Holds counts and column names only, never values.
    """
    paths = [reference_file(f"{dataset}/{version}.csv", folder) for version in ("dirty", "clean")]
    dirty, clean = (
        pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8") for p in paths
    )
    notes = [findings(survey(path)) for path in paths]
    wrong = dirty.to_numpy() != clean.to_numpy()
    return pd.DataFrame(
        {
            "column": dirty.columns,
            "wrong cells": wrong.sum(axis=0),
            "findings in dirty.csv": [", ".join(notes[0].get(c, [])) for c in dirty],
            "findings in clean.csv": [", ".join(notes[1].get(c, [])) for c in clean],
        }
    )


def main(argv: Sequence[str] | None = None) -> int:
    pairs = [name for name, entry in registry().items() if "dirty.csv" in entry["sha256"]]
    parser = argparse.ArgumentParser(prog="python -m benchmarks.reference", description=__doc__)
    parser.add_argument("dataset", nargs="?", choices=pairs, help="compare with the answer key")
    args = parser.parse_args(argv)
    if args.dataset:
        print(answer_key(args.dataset).to_string(index=False))
        return 0
    for name, entry in registry().items():
        for file in entry["sha256"]:
            print(reference_file(f"{name}/{file}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
