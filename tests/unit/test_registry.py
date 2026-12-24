from __future__ import annotations

import logging
from importlib.metadata import EntryPoint
from types import SimpleNamespace
from typing import Any

import pytest

from surveyor.core import registry as registry_module
from surveyor.core.check import Check, Explanation
from surveyor.core.errors import RegistryError
from surveyor.core.registry import Registry, get_registry, load_plugins, validate_check
from surveyor.core.task import TaskType
from tests.conftest import make_check


@pytest.mark.req("R-00.8")
@pytest.mark.parametrize(
    "attribute",
    ["id", "version", "category", "title", "applies_to", "requires", "explanation"],
)
def test_every_attribute_is_required(attribute: str) -> None:
    with pytest.raises(RegistryError, match=attribute):
        make_check(**{attribute: ...})


@pytest.mark.req("R-00.8")
@pytest.mark.parametrize(
    ("attrs", "message"),
    [
        ({"version": "1.0"}, "MAJOR.MINOR.PATCH"),
        ({"category": "speed"}, "unknown category"),
        ({"title": " "}, "title"),
        ({"applies_to": frozenset()}, "applies_to"),
        ({"applies_to": frozenset({"any-old-thing"})}, "applies_to"),
        ({"requires": frozenset({"numeric>2"})}, "unknown requirement"),
        ({"requires": ["target"]}, "frozenset"),
        ({"blocking": "yes"}, "blocking"),
        ({"explanation": "text"}, "Explanation"),
        (
            {"explanation": Explanation(what="w", why="", bad_means="b", analogy="a")},
            "missing why",
        ),
    ],
)
def test_bad_attributes_are_refused(attrs: dict[str, Any], message: str) -> None:
    with pytest.raises(RegistryError, match=message):
        make_check(**attrs)


@pytest.mark.req("R-00.8")
def test_must_be_a_concrete_check_class() -> None:
    with pytest.raises(RegistryError, match="not a subclass"):
        validate_check(object)  # type: ignore[arg-type]
    with pytest.raises(RegistryError, match=r"run\(\)"):
        make_check(run=...)  # type: ignore[arg-type]


@pytest.mark.req("R-00.11")
@pytest.mark.parametrize("check_id", ["quality", "Q.a", "quality.a-b", "quality.", "q1.a", ""])
def test_bad_ids(check_id: str) -> None:
    with pytest.raises(RegistryError, match="bad check ID"):
        make_check(id=check_id)


@pytest.mark.req("R-00.11")
def test_unknown_family_and_duplicates() -> None:
    with pytest.raises(RegistryError, match="unknown family"):
        make_check(id="speed.a")
    make_check(id="ts.gaps", category="temporal")  # family and category may differ
    with pytest.raises(RegistryError, match="already registered"):
        make_check(id="ts.gaps", category="temporal")


@pytest.mark.req("R-00.10")
def test_decorator_registers() -> None:
    cls = make_check(id="quality.mine")
    assert get_registry().get("quality.mine") is cls


@pytest.mark.req("R-00.16")
def test_order_is_category_then_id() -> None:
    registry = Registry()
    for check_id, category in [
        ("meta.z", "other"),
        ("text.a", "text"),
        ("ts.a", "temporal"),
        ("info.a", "information"),
        ("coverage.a", "coverage"),
        ("target.a", "target"),
        ("quality.b", "quality"),
        ("meta.a", "quality"),
    ]:
        registry.register(make_check(id=check_id, category=category, register=False))
    assert [c.id for c in registry] == [
        "meta.a",
        "quality.b",
        "target.a",
        "coverage.a",
        "info.a",
        "ts.a",
        "text.a",
        "meta.z",
    ]


def test_select_filters_by_task_and_config() -> None:
    registry = Registry()
    registry.register(make_check(id="quality.a", register=False))
    only_ts = frozenset({TaskType.FORECASTING})
    registry.register(make_check(id="quality.b", applies_to=only_ts, register=False))
    ids = lambda **kw: [c.id for c in registry.select(**kw)]  # noqa: E731
    assert ids(task=TaskType.ANY) == ["quality.a"]
    assert ids(task=TaskType.FORECASTING) == ["quality.a", "quality.b"]
    assert ids(task=TaskType.FORECASTING, enabled=["quality.b"]) == ["quality.b"]
    assert ids(task=TaskType.FORECASTING, disabled=["quality.b"]) == ["quality.a"]


class _FakeEntryPoint(SimpleNamespace):
    def load(self) -> Any:
        return self.loader()


@pytest.mark.req("R-00.10")
def test_plugins(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    registry = Registry()
    good: type[Check] = make_check(id="quality.plugin", register=False)

    twin = make_check(id="quality.plugin", register=False)

    def half_broken() -> Any:
        registry.register(make_check(id="quality.partial", register=False))
        raise ImportError("no module named nope")

    points = [
        _FakeEntryPoint(name="good", loader=lambda: good),
        _FakeEntryPoint(name="half", loader=half_broken),
        _FakeEntryPoint(name="twin", loader=lambda: twin),
    ]
    groups = []
    monkeypatch.setattr(
        registry_module, "entry_points", lambda group: groups.append(group) or points
    )
    with caplog.at_level(logging.WARNING, logger="surveyor"):
        load_plugins(registry)
    assert groups == ["surveyor.checks"]
    assert [c.id for c in registry] == ["quality.plugin"]
    assert registry.get("quality.plugin") is good
    assert [("half" in r.message or "twin" in r.message) for r in caplog.records] == [True, True]


@pytest.mark.req("R-00.10")
def test_a_real_entry_point_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    point = EntryPoint("rows", "surveyor.checks.quality.size:Size", "surveyor.checks")
    monkeypatch.setattr(registry_module, "entry_points", lambda group: [point])
    registry = Registry()
    load_plugins(registry)
    assert "quality.size" in registry


@pytest.mark.req("R-00.8")
def test_two_threads_that_start_together_see_every_check() -> None:
    """In a new process, surveys that start at the same moment all run the same checks."""
    code = """
import threading, warnings
warnings.simplefilter("ignore")
import surveyor
from surveyor.testing import synth
frame = synth.make_tabular(n=300, seed=1)[0]
found, gate = [], threading.Barrier(6)
def work():
    gate.wait()
    found.append(len(surveyor.survey(frame, task="classification", target="target").results))
threads = [threading.Thread(target=work) for _ in range(6)]
[t.start() for t in threads]; [t.join() for t in threads]
print(sorted(found))
"""
    import subprocess
    import sys

    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.stdout.strip() == str([29] * 6), done.stdout + done.stderr[-500:]
