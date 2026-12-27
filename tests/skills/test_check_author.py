"""The skill for writing a check, and its template plugin (SPEC-07 4.2)."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from types import ModuleType

import pytest

import surveyor
from surveyor.core import registry as registry_module
from surveyor.core.registry import get_registry, validate_check
from surveyor.testing import synth
from tests.conftest import ROOT

SKILL = ROOT / "skills" / "surveyor-check-author"
TEMPLATE = SKILL / "references" / "template"
CHECK = "quality.allowed_range"


@pytest.fixture
def plugin(monkeypatch: pytest.MonkeyPatch) -> Iterator[ModuleType]:
    """The template imported as a person would have it installed, and taken out again after."""
    registry = get_registry()
    before = registry.snapshot()
    monkeypatch.syspath_prepend(str(TEMPLATE / "src"))
    monkeypatch.syspath_prepend(str(TEMPLATE / "tests"))
    try:
        yield importlib.import_module("team_checks")
    finally:
        registry.restore(before)
        for name in [
            n for n in sys.modules if n.split(".")[0] in {"team_checks", "test_allowed_range"}
        ]:
            del sys.modules[name]


@pytest.mark.req("R-07.6", "R-00.10")
def test_the_template_registers_a_valid_check(plugin: ModuleType) -> None:
    cls = get_registry().get(CHECK)
    assert cls is plugin.allowed_range.AllowedRange
    validate_check(cls)
    assert surveyor.explain(CHECK).id == CHECK


@pytest.mark.req("R-07.6", "R-00.29")
def test_the_tests_of_the_template_pass(plugin: ModuleType) -> None:
    tests = importlib.import_module("test_allowed_range")
    names = [name for name in dir(tests) if name.startswith("test_")]
    assert len(names) == 5
    for name in names:
        getattr(tests, name)()


@pytest.mark.req("R-07.6")
def test_the_custom_check_counts_as_the_skill_says(plugin: ModuleType) -> None:
    """Weight 1.0 in its category, skipped without settings, and listed as added by a diff."""
    table, target = synth.make_tabular(n=400, seed=3)
    table.loc[table.index[:12], "x0"] = 1000.0
    settings = {"checks": {CHECK: {"limits": {"x0": [-10, 10]}}}}
    with_rule = surveyor.survey(table, task="classification", target=target, config=settings)
    found = next(r for r in with_rule.results if r.check_id == CHECK)
    assert with_rule.rubric.checks[CHECK] == 1.0
    assert found.score == pytest.approx(0.4) and found.severity.value == "fail"
    assert not found.blocking and with_rule.overall.verdict.value != "NO-GO"

    plain = surveyor.survey(table, task="classification", target=target)
    assert next(r for r in plain.results if r.check_id == CHECK).severity.value == "skipped"
    assert plain.overall.score > with_rule.overall.score


@pytest.mark.req("R-07.6")
def test_a_setting_the_check_does_not_know_is_refused(plugin: ModuleType) -> None:
    table, _ = synth.make_tabular(n=100, seed=3)
    with pytest.raises(surveyor.core.errors.ConfigError, match="Unknown key"):
        surveyor.survey(table, task="any", config={"checks": {CHECK: {"limit": {}}}})


@pytest.mark.req("R-07.6")
def test_the_entry_point_names_the_module_that_registers() -> None:
    text = (TEMPLATE / "pyproject.toml").read_text(encoding="utf-8")
    assert f'[project.entry-points."{registry_module.ENTRY_POINT_GROUP}"]' in text
    assert 'team_checks = "team_checks"' in text


@pytest.mark.req("R-07.6")
def test_the_skill_states_the_rules_of_a_check() -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    for phrase in (
        "Aggregates only",
        "Same data, same score",
        "assert_detects",
        "assert_no_false_alarm",
        "assert_monotone",
        "Never move a limit to make a test pass",
        "references/contract.md",
        "references/template/",
    ):
        assert phrase in text, phrase
    contract = (SKILL / "references" / "contract.md").read_text(encoding="utf-8")
    for attribute in registry_module._REQUIRED:
        assert f"`{attribute}`" in contract, attribute
