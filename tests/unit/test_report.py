from __future__ import annotations

import json
import re
import string
from pathlib import Path
from typing import Any

import jsonschema
import pandas as pd
import pydantic
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from surveyor import Report, survey
from surveyor.core.errors import InputError
from surveyor.core.registry import get_registry
from surveyor.report import figures
from surveyor.report.html import render
from surveyor.report.json_io import dumps, load_report, loads
from surveyor.report.models import main as models_main
from surveyor.report.models import report_schema, schema_path, schema_text
from tests.conftest import make_check


def strip_volatile(text: str) -> str:
    body = json.loads(text)
    body.pop("generated_at")
    body.pop("run_id")  # made from generated_at (SPEC-09 6)
    for result in body["results"]:
        result.pop("runtime_s")
    return json.dumps(body)


def add_variety() -> None:
    """One result of every severity, with figures and nested evidence."""
    make_check(
        lambda self, ctx: self.result(
            score=0.1,
            summary="<b>bad</b>",
            evidence={
                "rate": 0.5,
                "flag": True,
                "gap": float("nan"),
                "rows": [{"name": "x", "n": 1}, {"name": "y", "n": 2}],
                "levels": ["a", "b"],
                "empty": [],
                "_figures": [FIGURE, {"title": "Odd", "kind": "pie", "data": {"k": 1}}],
            },
            recommendations=["Do this."],
        ),
        id="quality.bad",
        blocking=True,
    )
    make_check(
        lambda self, ctx: self.info(summary="i", evidence={}), id="info.i", category="information"
    )
    make_check(id="ts.s", category="temporal", requires=frozenset({"time"}))
    make_check(lambda self, ctx: 1 / 0, id="text.e", category="text")


FIGURE = {
    "title": "Growth",
    "kind": "line",
    "data": {
        "x_label": "rows",
        "y_label": "score",
        "series": [{"name": "auc", "x": [1, 2, 3], "y": [0.5, None, 0.7]}],
    },
}


@pytest.mark.req("R-00.22")
@pytest.mark.skipif(
    tuple(map(int, pydantic.VERSION.split(".")[:2])) < (2, 10),
    reason="older pydantic writes the same schema in another form",
)
def test_committed_schema_is_current(capsys: pytest.CaptureFixture[str]) -> None:
    assert schema_path().read_text(encoding="utf-8") == schema_text(), (
        "run: python -m surveyor.report.models --write-schema"
    )
    models_main([])
    assert json.loads(capsys.readouterr().out) == report_schema()


@pytest.mark.req("R-00.22")
def test_reports_validate(small: pd.DataFrame, iris_path: Path) -> None:
    add_variety()
    schema = json.loads(schema_path().read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    for data in (small, iris_path, pd.DataFrame()):
        jsonschema.validate(json.loads(dumps(survey(data))), schema)


@pytest.mark.req("R-00.22")
def test_json_round_trip(small: pd.DataFrame, tmp_path: Path) -> None:
    add_variety()
    report = survey(small)
    path = report.to_json(tmp_path / "r.json")
    assert load_report(path) == report


def test_reader_accepts_newer_minor_versions_only(small: pd.DataFrame, tmp_path: Path) -> None:
    body = json.loads(dumps(survey(small)))
    newer = loads(json.dumps({**body, "schema_version": "1.9", "extra": 1}))
    assert newer.schema_version == "1.9"
    with pytest.raises(InputError, match="not supported"):
        loads(json.dumps({**body, "schema_version": "2.0"}))
    with pytest.raises(InputError, match="damaged"):
        loads('{"schema_version": "1.0"}')
    for text in ("nonsense", "[]", "{}"):
        with pytest.raises(InputError, match="not a Surveyor report"):
            loads(text)
    with pytest.raises(InputError, match="not found"):
        load_report(tmp_path / "gone.json")


@pytest.mark.req("R-00.18")
def test_two_runs_are_byte_identical(iris_path: Path) -> None:
    make_check(
        lambda self, ctx: self.result(
            score=ctx.rng_for(self.id).random(),
            summary="",
            evidence={"d": ctx.rng_for("x").random()},
        )
    )
    first, second = (strip_volatile(dumps(survey(iris_path))) for _ in range(2))
    assert first == second


@pytest.mark.req("R-00.17")
def test_adding_a_check_does_not_move_another_stream(small: pd.DataFrame) -> None:
    def run(self: Any, ctx: Any) -> Any:
        return self.result(score=ctx.rng_for(self.id).random(), summary="", evidence={})

    def score(report: Report) -> float | None:
        return next(r.score for r in report.results if r.check_id == "quality.m")

    make_check(run, id="quality.m")
    alone = score(survey(small))
    make_check(run, id="quality.a")
    make_check(run, id="quality.z")
    assert score(survey(small)) == alone


@pytest.mark.req("R-01.6")
def test_reports_from_schema_1_0_still_load(small: pd.DataFrame) -> None:
    body = json.loads(dumps(survey(small)))
    old = json.loads(schema_path().with_name("report-1.0.json").read_text(encoding="utf-8"))
    body["schema_version"] = "1.0"
    for name in ("warnings", "schema_overrides"):
        del body["dataset"][name]
    for column in body["dataset"]["columns"]:
        for name in set(column) - {"name", "dtype", "inferred", "missing_rate"}:
            del column[name]
    jsonschema.validate(body, old)
    loaded = loads(json.dumps(body))
    assert loaded.dataset.warnings == []
    assert "Show all" in render(loaded)


# Values carry a marker so that a match in the report can only be a leak.
cell = st.text(string.ascii_letters + string.digits + " '\"<>,.\\é", min_size=1, max_size=20).map(
    lambda s: f"cell~{s}~"
)


@pytest.mark.req("R-00.23")
@settings(
    max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(rows=st.lists(st.tuples(cell, cell), min_size=1, max_size=15))
def test_no_cell_value_reaches_the_report(rows: list[tuple[str, str]]) -> None:
    df = pd.DataFrame(rows, columns=["note", "customer_id"])
    quoted = "quality.leaky"

    if quoted not in get_registry():

        def run(self: Any, ctx: Any) -> Any:
            raise ValueError(
                f"cannot parse {ctx.data.iloc[0, 0]} or '{ctx.data.iloc[0, 1]}' "
                f"or {ctx.data.iloc[-1, 0]!r}"
            )

        make_check(run, id=quoted)
    # A short sample can look categorical, and SPEC-00 lets common category labels through.
    report = survey(df, schema={"note": "text", "customer_id": "identifier"})
    for text in (dumps(report), render(report)):
        assert "cell~" not in text


@pytest.mark.req("R-00.24")
def test_html_is_self_contained(small: pd.DataFrame, tmp_path: Path) -> None:
    add_variety()
    html = survey(small).to_html(tmp_path / "r.html").read_text(encoding="utf-8")
    assert not re.findall(r"""(?:src|href)\s*=\s*["']?\s*(?:https?:)?//""", html)
    assert not re.search(r"@import|url\((?!#)|<script|<link", html)
    assert "prefers-color-scheme" in html


@pytest.mark.req("R-00.24")
def test_html_content(small: pd.DataFrame) -> None:
    add_variety()
    report = survey(small)
    html = render(report)
    assert "&lt;b&gt;bad&lt;/b&gt;" in html
    assert html.index("2 blocking failures<") < html.index("Overall score")
    for text in ("NO-GO", "Do this.", "needs a time column", "ZeroDivisionError", "Growth"):
        assert text in html
    assert report.dataset.fingerprint in html
    assert report.config_digest in html


@pytest.mark.parametrize("kind", ["line", "bar", "scatter"])
def test_figures_are_drawn(kind: str) -> None:
    pytest.importorskip("matplotlib")
    two = [{"name": n, "x": ["a", "b"], "y": [1, 2]} for n in ("p", "q<")]
    spec = {"title": "t", "kind": kind, "data": {"series": two}}
    svg = figures.to_svg(spec)
    assert svg is not None
    assert svg.startswith("<svg")
    assert "<metadata>" not in svg
    assert "q<" not in svg
    assert svg == figures.to_svg(spec)


def test_figures_take_sizes_labels_and_lines_without_dots() -> None:
    pytest.importorskip("matplotlib")
    dots = {"name": "g", "x": [0.0, 1.0], "y": [1.0, 2.0], "size": [10, 40]}
    notes = [{"x": 0.5, "y": 1.5, "text": "7"}]
    labelled = {"kind": "scatter", "data": {"series": [dots], "annotations": notes}}
    svg = figures.to_svg(labelled)
    assert svg is not None
    assert ">7<" in svg
    assert figures.to_svg({"kind": "scatter", "data": {"series": [dots]}}) != svg
    line = {"name": "y", "x": [0, 1, 2], "y": [1.0, 3.0, 2.0]}
    with_dots = figures.to_svg({"kind": "line", "data": {"series": [line]}})
    without = figures.to_svg({"kind": "line", "data": {"series": [line], "markers": False}})
    assert with_dots is not None
    assert without is not None
    assert len(without) < len(with_dots)
    ten = [{"name": str(i), "x": [0], "y": [i]} for i in range(10)]
    assert figures.to_svg({"kind": "scatter", "data": {"series": ten}}) is not None
    uneven = {**dots, "size": [10]}
    assert figures.to_svg({"kind": "scatter", "data": {"series": [uneven]}}) is None


def test_figures_without_matplotlib_show_a_table(
    small: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(figures, "has_matplotlib", lambda: False)
    add_variety()
    html = render(survey(small))
    assert "<svg" not in html
    assert re.search(r'<th scope="col">rows</th>\s*<th scope="col">score</th>', html)


@pytest.mark.parametrize(
    "data", [None, {}, {"series": []}, {"series": [1]}, {"series": [{"x": [1], "y": []}]}]
)
def test_odd_figures_do_not_fail(data: Any) -> None:
    spec = {"title": "t", "kind": "line", "data": data}
    assert figures.to_svg(spec) is None
    assert figures.to_table(spec) is None


def test_a_figure_that_cannot_be_drawn_is_skipped() -> None:
    spec = {"kind": "line", "data": {"series": [{"x": [1], "y": ["not a number"]}]}}
    assert figures.to_svg({**spec, "data": {"series": [{"x": [{}], "y": [1]}]}}) is None
