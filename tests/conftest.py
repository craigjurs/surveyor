from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from typer.testing import CliRunner

from surveyor.core.check import Check, Explanation
from surveyor.core.registry import get_registry, register_check
from surveyor.core.task import TaskType

ROOT = Path(__file__).resolve().parent.parent
IRIS = ROOT / "tests" / "data" / "iris.csv"

EXPLANATION = Explanation(what="w", why="y", bad_means="b", analogy="a")


@pytest.fixture(autouse=True)
def a_sound_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reports in tests don't depend on the processor: some CI machines have the faulty BLAS
    of ADR-0021, and a survey warns there. The tests of the warning set this themselves."""
    monkeypatch.setattr("surveyor.api.blas_is_sound", lambda: True)


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Run each test in an empty folder, with the registry put back afterwards."""
    registry = get_registry()
    before = registry.snapshot()
    monkeypatch.chdir(tmp_path)
    yield
    registry.restore(before)


def cli_runner() -> CliRunner:
    """A runner that keeps stdout and stderr apart on every supported click version."""
    try:
        return CliRunner(mix_stderr=False)
    except TypeError:  # click 8.2 and later always keep them apart
        return CliRunner()


def make_check(
    run: Callable[[Check, Any], Any] | None = None, *, register: bool = True, **attrs: Any
) -> type[Check]:
    """Build a check class. Pass an attribute as ``...`` to leave it undefined."""
    body: dict[str, Any] = {
        "id": "quality.fake",
        "version": "1.0.0",
        "category": "quality",
        "title": "Fake",
        "applies_to": frozenset({TaskType.ANY}),
        "requires": frozenset(),
        "explanation": EXPLANATION,
        "run": run or (lambda self, ctx: self.result(score=1.0, summary="ok", evidence={})),
        **attrs,
    }
    cls = type("FakeCheck", (Check,), {k: v for k, v in body.items() if v is not ...})
    return register_check(cls) if register else cls


@pytest.fixture
def small() -> pd.DataFrame:
    return pd.DataFrame({"x": [1.0, 2.0, None, 4.0], "n": [1, 2, 3, 4], "c": list("abab")})


@pytest.fixture
def iris_path() -> Path:
    return IRIS
