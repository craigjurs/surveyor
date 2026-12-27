"""Task declaration, rubric files, model preparation and folds (SPEC-02 4.1, 4.3, R-02.6)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import balanced_accuracy_score, log_loss, r2_score, roc_auc_score

from surveyor import TaskSpec, survey
from surveyor.config import SurveyConfig
from surveyor.core.context import SurveyContext
from surveyor.core.errors import ConfigError, InputError
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.task import TaskType
from surveyor.models import cv, prep
from surveyor.profile import infer_schema
from surveyor.scoring import load_rubric
from surveyor.task_setup import build_task, class_codes
from surveyor.testing import synth

FAST: dict[str, Any] = {"config": {"enabled": ["target.validity"]}}


def context(df: pd.DataFrame, config: dict[str, Any] | None = None, **task: Any) -> SurveyContext:
    settings = SurveyConfig.model_validate(config or {})
    return SurveyContext(
        data=df,
        task=build_task(task),
        config=settings,
        schema=infer_schema(df),
        rng_for=make_rng_for(0),
    )


@pytest.fixture
def frame() -> pd.DataFrame:
    df = synth.make_tabular(n=200)[0]
    return df.assign(
        when=pd.date_range("2026-01-01", periods=200).astype(str),
        shop=np.repeat([f"s{i}" for i in range(20)], 10),
        number=np.arange(200) * 1.5,
        word=np.resize(["a", "b", "c"], 200),
    )


# ---------------------------------------------------------------- declaration


@pytest.mark.req("R-02.2")
def test_three_ways_to_declare_a_task(frame: pd.DataFrame) -> None:
    fields = {"type": "classification", "target": "target", "time": "when", "groups": ["shop"]}
    shortcuts = {"target": "target", "time": "when", "groups": "shop"}
    found = [
        survey(frame, task=fields, **FAST).task,
        survey(frame, task=TaskSpec.model_validate(fields), **FAST).task,
        survey(frame, task="classification", **shortcuts, **FAST).task,
        survey(frame, task={"type": "classification", "target": "word"}, **shortcuts, **FAST).task,
    ]
    assert all(task == found[0] for task in found)
    assert found[0].groups == ["shop"]


@pytest.mark.req("R-02.2")
def test_horizon_and_text_shortcuts() -> None:
    spec = build_task("any", horizon=3, text=["a", "b"])
    assert (spec.horizon, spec.text) == (3, ["a", "b"])


@pytest.mark.req("R-02.3")
def test_subtype_comes_from_the_target(frame: pd.DataFrame) -> None:
    def subtype(target: str, task: str = "classification") -> str | None:
        return survey(frame, task=task, target=target, **FAST).task.subtype

    assert subtype("target") == "binary"
    assert subtype("word") == "multiclass"
    assert subtype("number", "regression") is None
    claimed = {"type": "classification", "target": "target", "subtype": "multiclass"}
    assert survey(frame, task=claimed, **FAST).task.subtype == "binary"


@pytest.mark.req("R-02.1")
@pytest.mark.parametrize(
    ("task", "code", "words"),
    [
        ({"type": "classification"}, "INVALID_TASK", "needs a target"),
        ({"type": "regression", "target": "word"}, "INVALID_TASK", "not a number"),
        ({"type": "regression", "target": "when"}, "INVALID_TASK", "not a number"),
        ({"type": "classification", "target": "one"}, "INVALID_TASK", "at least 2"),
        ({"type": "classification", "target": "gone"}, "TARGET_NOT_FOUND", "gone"),
        ({"type": "any", "groups": ["gone"]}, "COLUMN_NOT_FOUND", "group"),
        ({"type": "any", "time": "word"}, "INVALID_TASK", "time column"),
        ({"type": "any", "horizon": 0}, "INVALID_TASK", "horizon"),
        ({"type": "any", "target": "word", "time": "word"}, "INVALID_TASK", "both"),
        ({"type": "any", "tarjet": "word"}, "INVALID_TASK", "tarjet"),
        ({"type": "rag", "text": "word"}, "INVALID_TASK", "not supported"),
        ({"type": "forecasting", "target": "number"}, "INVALID_TASK", "needs a time"),
        (
            {"type": "forecasting", "target": "number", "time": "day"},
            "INVALID_TASK",
            "needs a horizon",
        ),
        (
            {"type": "classification", "target": "target", "positive_label": "2"},
            "INVALID_TASK",
            "positive label",
        ),
    ],
)
def test_bad_tasks(frame: pd.DataFrame, task: dict[str, Any], code: str, words: str) -> None:
    with pytest.raises(InputError, match=words) as caught:
        survey(frame.assign(one=1), task=task)
    assert caught.value.code.value == code
    assert caught.value.hint


@pytest.mark.req("R-02.1")
def test_too_many_classes_suggests_regression() -> None:
    df = pd.DataFrame({"y": np.arange(2000) * 0.5, "x": range(2000)})
    with pytest.raises(InputError, match="at most 1,000") as caught:
        survey(df, task="classification", target="y")
    assert "regression" in caught.value.hint


@pytest.mark.req("R-02.1")
def test_odd_targets_are_explained(frame: pd.DataFrame) -> None:
    text = frame.assign(price=[f"{i}.5" for i in range(199)] + ["unknown"])
    report = survey(text, task="regression", target="price", **FAST)
    assert any("stored as text" in w and "1 that" in w for w in report.dataset.warnings)
    assert report.results[0].evidence["rows_with_target"] == 199
    report = survey(frame, task="classification", target="number", **FAST)
    assert any("may fit better" in w for w in report.dataset.warnings)


def test_times_can_be_dates_or_steps(frame: pd.DataFrame) -> None:
    df = frame.assign(step=range(200), stamp=pd.Timestamp("2026-01-01"), flag=True)
    for name in ("when", "step", "stamp"):
        assert survey(df, time=name, **FAST).task.time == name
    with pytest.raises(InputError, match="time column"):
        survey(df, time="flag")


def test_labels_that_read_the_same_are_one_class() -> None:
    codes, labels = class_codes(pd.Series([2.0, 1, "1", None, "b"], dtype=object))
    assert labels == ["1", "2", "b"]
    assert codes.tolist() == [1, 0, 0, -1, 2]
    assert class_codes(pd.Series([10.0, 2.0, 10.0]))[1] == ["10", "2"]


def test_declared_columns_are_not_features(frame: pd.DataFrame) -> None:
    ctx = context(frame, type="classification", target="target", time="when", groups="shop")
    assert not {"target", "when", "shop"} & set(ctx.feature_columns())


# ---------------------------------------------------------------- rubric


@pytest.mark.req("R-02.4")
def test_the_built_in_rubric() -> None:
    rubric = load_rubric(check_ids=[c.id for c in get_registry()])
    assert rubric.rubric_version == "1.4.0"
    assert set(rubric.tasks) == set(TaskType)
    for weights in rubric.tasks.values():
        assert sum(weights.categories.values()) == pytest.approx(1.0)
        assert set(weights.checks) <= {c.id for c in get_registry()}
    weights = rubric.for_task(TaskType.CLASSIFICATION)
    assert weights.categories["target"] == 0.35
    assert weights.checks["target.balance"] == 1.5


@pytest.mark.req("R-02.4")
def test_your_own_rubric(frame: pd.DataFrame, tmp_path: Path) -> None:
    path = tmp_path / "mine.toml"
    path.write_text(
        'rubric_version = "mine-1"\n[tasks.any.categories]\nquality = 1.0\n'
        '[tasks.any.checks]\n"quality.size" = 0.0\n',
        encoding="utf-8",
    )
    default = survey(frame)
    for options in ({"rubric": path}, {"config": {"rubric": str(path)}}):
        report = survey(frame, **options)
        assert report.rubric_version == "mine-1"
        assert report.overall.confidence == pytest.approx(1.0)
        assert report.overall.score != default.overall.score
    with pytest.raises(ConfigError, match="no weights for the task"):
        survey(frame, task="classification", target="target", rubric=path)


@pytest.mark.req("R-02.4")
@pytest.mark.parametrize(
    ("body", "words"),
    [
        ("[tasks.any.categories]\nqualty = 1.0", "qualty"),
        ('[tasks.any.categories]\nquality = 1.0\n[tasks.any.checks]\n"quality.gone" = 1', "gone"),
        ("[tasks.any.categories]\nquality = -1.0", "not usable"),
        ("[tasks.any.categories]\nquality = 0.0", "not usable"),
        ("[tasks.any.categories]\nquality = 'x'", "quality"),
        ("[tasks.other.categories]\nquality = 1.0", "other"),
        ("[tasks", "Could not read"),
    ],
)
def test_bad_rubrics(frame: pd.DataFrame, tmp_path: Path, body: str, words: str) -> None:
    path = tmp_path / "bad.toml"
    path.write_text(f'rubric_version = "1"\n{body}\n', encoding="utf-8")
    with pytest.raises(ConfigError, match=words):
        survey(frame, rubric=path)
    with pytest.raises(ConfigError, match="Could not read"):
        survey(frame, rubric=tmp_path / "gone.toml")


# ---------------------------------------------------------------- sampling and preparation


def test_stratified_sample_keeps_the_shares() -> None:
    df = pd.DataFrame({"y": ["a"] * 9000 + ["b"] * 900 + ["c"] * 90 + [None] * 10})
    ctx = context(df)
    picked = ctx.sample(1000, "k", stratify="y")
    assert len(picked) == picked.index.nunique() == 1000
    assert picked.index.is_monotonic_increasing
    counts = picked["y"].value_counts()
    assert [abs(counts[k] - n) <= 1 for k, n in (("a", 900), ("b", 90), ("c", 9))] == [True] * 3
    pd.testing.assert_frame_equal(picked, context(df).sample(1000, "k", stratify="y"))


def test_model_data() -> None:
    rng = np.random.default_rng(0)
    n = 4000
    df = pd.DataFrame(
        {
            "x": [np.inf, np.nan, 1.0, 2.0] * 1000,
            "as_text": [str(v) for v in rng.normal(size=n)],
            "city": [f"city {i}" for i in rng.integers(0, 400, n)],
            "flag": rng.choice(["yes", "no"], n),
            "story": ["one two three four five six"] * 2000 + ["a b c d e f g"] * 2000,
            "when": pd.date_range("2026-01-01", periods=n),
            "row_id": range(n),
            "y": rng.choice(["p", "q"], n),
        }
    )
    df.loc[:9, "y"] = None
    data = prep.model_data(context(df, type="classification", target="y"))
    assert data.names == ["x", "as_text", "city", "flag"]
    assert data.categorical.tolist() == [False, False, True, True]
    assert len(data.y) == n - 10
    assert np.isnan(data.x[:, 0]).mean() == pytest.approx(0.5, abs=0.01)
    codes = data.x[:, 2]
    assert (codes.min(), codes.max()) == (0, 254)
    assert (codes == 254).sum() > (codes == 0).sum()  # the levels that share one code
    small = context(df, {"target": {"max_model_rows": 500}}, type="classification", target="y")
    assert 495 <= len(prep.model_data(small).y) <= 500


def test_encode_puts_common_levels_first() -> None:
    codes = prep.encode(pd.Series(["b", "a", "a", None, "c", "a", "b"]))
    assert codes[:3].tolist() == [1, 0, 0]
    assert np.isnan(codes[3])


# ---------------------------------------------------------------- folds and metrics


@pytest.mark.req("R-02.6")
def test_folds_respect_the_task(frame: pd.DataFrame) -> None:
    def folds(**task: Any) -> tuple[prep.ModelData, np.ndarray[Any, Any]]:
        data = prep.model_data(context(frame, **task))
        return data, cv.assign_folds(data, 5, 0)

    data, fold = folds(type="classification", target="word")
    table = pd.crosstab(fold, data.y)
    assert len(table) == 5
    assert (table.max() - table.min()).max() <= 1  # stratified
    _, fold = folds(type="regression", target="number")
    assert np.bincount(fold).tolist() == [40] * 5
    for task in (
        {"type": "classification", "target": "word"},
        {"type": "regression", "target": "number"},
    ):
        data, fold = folds(**task, groups="shop")
        assert pd.Series(fold).groupby(data.groups).nunique().max() == 1
        assert len(set(fold)) == 5


@pytest.mark.req("R-02.6")
def test_groups_remove_signal_that_only_names_the_group() -> None:
    """Each patient has many rows and one outcome. Only a group split shows there's no pattern."""
    rng = np.random.default_rng(0)
    n = 60
    patients = pd.DataFrame(rng.normal(size=(n, 3)), columns=["a", "b", "c"])
    patients = patients.assign(patient=[f"p{i}" for i in range(n)], target=rng.integers(0, 2, n))
    df = patients.loc[np.repeat(range(n), 10)].reset_index(drop=True)
    options: dict[str, Any] = {
        "task": "classification",
        "target": "target",
        "config": {"enabled": ["target.signal"]},
    }
    without = survey(df.drop(columns="patient"), **options).results[0].evidence["auc"]
    with_groups = survey(df, groups="patient", **options).results[0].evidence["auc"]
    assert without > 0.95
    assert with_groups < 0.7


@pytest.mark.req("R-02.5")
def test_many_classes_get_fewer_rounds() -> None:
    """One tree per class and round: about 1,000 trees at most (proposal 0015)."""
    rounds = {k: cv.signal_model(k)["max_iter"] for k in (0, 2, 5, 6, 10, 30, 100, 1000)}
    assert rounds == {0: 200, 2: 200, 5: 200, 6: 166, 10: 100, 30: 33, 100: 10, 1000: 10}
    assert cv.signal_model(30) == {**cv.SIGNAL_MODEL, "max_iter": 33}
    df = synth.make_tabular(n=600, n_classes=12, signal=3.0)[0]
    report = survey(
        df,
        task="classification",
        target="target",
        config={"enabled": ["target.signal", "target.learning_curve"]},
    )
    assert [r.error for r in report.results] == [None, None]
    assert report.results[1].evidence["auc"] > 0.7


def test_too_few_groups(frame: pd.DataFrame) -> None:
    options: dict[str, Any] = {"task": "classification", "target": "target", "groups": "g"}
    one = survey(frame.assign(g="a"), config={"enabled": ["target.signal"]}, **options)
    assert "2 groups" in str(one.results[0].skipped_reason)
    three = frame.assign(g=np.resize(["a", "b", "c"], 200))
    result = survey(three, config={"enabled": ["target.signal"]}, **options).results[0]
    assert result.evidence["n_folds"] == 3


def test_metrics_match_scikit_learn() -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 4, 500).astype(float)
    p = rng.dirichlet(np.ones(4), 500).round(2) + 0.01
    p /= p.sum(axis=1, keepdims=True)
    assert cv.macro_auc(y, p) == pytest.approx(roc_auc_score(y, p, multi_class="ovr"))
    assert cv.log_loss(y, p) == pytest.approx(log_loss(y, p))
    assert cv.balanced_accuracy(y, p) == pytest.approx(balanced_accuracy_score(y, p.argmax(1)))
    two = p[:, :2] / p[:, :2].sum(axis=1, keepdims=True)
    half = (y > 1).astype(float)
    assert cv.macro_auc(half, two) == pytest.approx(roc_auc_score(half, two[:, 1]))
    assert cv.r_squared(y, p[:, 0]) == pytest.approx(r2_score(y, p[:, 0]))
    assert np.isnan(cv.macro_auc(np.zeros(5), p[:5]))
    assert np.isnan(cv.r_squared(np.ones(5), np.ones(5)))


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_a_feature_can_be_empty_in_the_training_rows(task: str) -> None:
    """A nearly empty column often has no value at all in one of the folds."""
    df = synth.make_tabular(n=100, task=task)[0].assign(rare=[1.5, 2.5] + [np.nan] * 98)
    data = prep.model_data(context(df, type=task, target="target"))
    before = data.x.copy()
    train, test = np.arange(2, 100), np.arange(2)
    for params in (cv.SIGNAL_MODEL, {"max_depth": 3, "max_iter": 50}):
        assert np.isfinite(cv.fit_predict(data, train, test, 0, params)).all()
    np.testing.assert_array_equal(data.x, before)
