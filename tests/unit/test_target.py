"""The eight supervised checks (SPEC-02 4.4 and section 7)."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from surveyor import survey
from surveyor.core.check import CheckResult
from surveyor.core.errors import InputError
from surveyor.core.registry import get_registry
from surveyor.testing import synth
from surveyor.testing.asserts import assert_detects, assert_monotone, assert_no_false_alarm

CHECKS = [
    "target.balance",
    "target.distribution",
    "target.label_consistency",
    "target.leakage",
    "target.learning_curve",
    "target.sample_sufficiency",
    "target.signal",
    "target.validity",
]
CLASSIFY: dict[str, Any] = {"task": "classification", "target": "target"}
REGRESS: dict[str, Any] = {"task": "regression", "target": "target"}


def data(task: str = "classification", n: int = 1000, **options: Any) -> pd.DataFrame:
    return synth.make_tabular(n=n, task=task, **options)[0]


def run(check: str, df: pd.DataFrame, **options: Any) -> CheckResult:
    config = {"enabled": [check], **options.pop("config", {})}
    (result,) = survey(df, config=config, **{**CLASSIFY, **options}).results
    assert result.error is None, result.error
    return result


@pytest.mark.req("R-02.5")
def test_registered_checks() -> None:
    found = [c for c in get_registry() if c.category == "target"]
    assert [c.id for c in found] == CHECKS
    assert [c.id for c in found if c.blocking] == ["target.leakage", "target.validity"]
    only = {c.id: {t.value for t in c.applies_to} for c in found}
    assert only.pop("target.balance") == {"classification"}
    assert only.pop("target.distribution") == {"regression"}
    assert all(tasks == {"classification", "regression"} for tasks in only.values())


@pytest.mark.req("R-02.5")
@pytest.mark.parametrize("task", ["classification", "regression"])
@pytest.mark.parametrize("seed", range(3))
def test_no_false_alarm(task: str, seed: int) -> None:
    df = data(task, n=2000, signal=2.0, seed=seed)
    results = survey(df, task=task, target="target").results
    scores = {
        r.check_id: r.score for r in results if r.category == "target" and r.score is not None
    }
    scores.pop("target.learning_curve")  # depends on the size, tested below
    assert len(scores) == 6
    assert min(scores.values()) >= 0.8, scores


# ---------------------------------------------------------------- validity


@pytest.mark.req("R-02.5")
@pytest.mark.parametrize("task", ["classification", "regression"])
def test_mostly_missing_target_blocks(task: str) -> None:
    df = synth.with_missing(data(task), 0.6, cols=["target"])
    report = survey(df, task=task, target="target")
    assert report.overall.verdict.value == "NO-GO"
    assert report.overall.blocking_failures == ["target.validity"]


def test_validity() -> None:
    df = data()
    partly = run("target.validity", synth.with_missing(df, 0.15, cols=["target"]))
    assert partly.score == pytest.approx(0.5)
    assert partly.recommendations
    poor = run("target.validity", synth.with_missing(df, 0.4, cols=["target"]))
    assert (poor.score, poor.severity.value, poor.blocking) == (0.0, "fail", False)
    few = run("target.validity", df.head(29))
    assert (few.severity.value, few.blocking) == ("fail", True)
    flat = run("target.validity", df.assign(target=1.0), **REGRESS)
    assert flat.blocking
    assert "same" in flat.summary
    steps = run("target.validity", df.assign(target=np.arange(1000) % 5), **REGRESS)
    assert "5 distinct values" in steps.recommendations[0]
    assert steps.evidence["std"] == pytest.approx(np.sqrt(2), rel=1e-5)


# ---------------------------------------------------------------- balance


@pytest.mark.req("R-02.5")
def test_balance_finds_a_rare_class() -> None:
    df = data(n=2000)
    assert_detects(
        "target.balance",
        df,
        synth.with_imbalance(df, "target", 0.01),
        "classification",
        target="target",
    )
    ladder = [synth.with_imbalance(df, "target", s) for s in (0.5, 0.3, 0.2, 0.1, 0.05, 0.01)]
    assert_monotone("target.balance", ladder, "classification", target="target")


def test_balance_metrics() -> None:
    df = pd.DataFrame({"x": np.arange(200.0), "target": ["a"] * 120 + ["b"] * 75 + ["c"] * 5})
    result = run("target.balance", df)
    shares = np.array([120, 75, 5]) / 200
    assert result.evidence["norm_entropy"] == pytest.approx(
        stats.entropy(shares) / np.log(3), rel=1e-5
    )
    assert result.evidence["imbalance_ratio"] == 24
    assert result.severity.value == "fail"  # fewer than 10 rows of c
    assert not result.blocking
    assert result.evidence["classes"][2] == {"label": "c", "count": 5, "share": 0.025}


def test_class_labels_are_masked_when_there_are_many() -> None:
    labels = [f"person {i}" for i in range(30)]
    target = np.repeat(labels, [40] * 28 + [2, 2])
    df = pd.DataFrame({"x": np.arange(len(target), dtype=float), "target": target})
    text = survey(df, config={"enabled": ["target.balance"]}, **CLASSIFY).model_dump_json()
    assert "person 28" not in text
    assert "person 29" not in text
    few = df[df["target"].isin([*labels[:3], "person 29"])]
    assert (
        "person 29"
        in survey(few, config={"enabled": ["target.balance"]}, **CLASSIFY).model_dump_json()
    )  # up to 20 classes are always shown (SPEC-02 4.4)


# ---------------------------------------------------------------- distribution


@pytest.mark.req("R-02.5")
def test_distribution() -> None:
    df = data("regression", n=2000)
    rng = np.random.default_rng(0)
    skewed = df.assign(target=rng.lognormal(0, 2, 2000))
    assert_detects("target.distribution", df, skewed, "regression", target="target")
    result = run("target.distribution", skewed, **REGRESS)
    assert "logarithm" in result.recommendations[0]
    assert result.evidence["skewness"] == pytest.approx(skewed["target"].skew(), rel=1e-5)
    assert result.evidence["excess_kurtosis"] == pytest.approx(skewed["target"].kurt(), rel=1e-5)
    zeros = run(
        "target.distribution", df.assign(target=df["target"].where(df["target"] > 0, 0)), **REGRESS
    )
    assert zeros.evidence["mode_share"] == pytest.approx(0.5, abs=0.05)
    assert "two parts" in zeros.recommendations[-1]
    negative = run("target.distribution", df.assign(target=-skewed["target"]), **REGRESS)
    assert "MAE" in negative.recommendations[0]
    assert run("target.distribution", df.assign(target=1), **REGRESS).severity.value == "skipped"


# ---------------------------------------------------------------- leakage


@pytest.mark.req("R-02.5")
@pytest.mark.parametrize("task", ["classification", "regression"])
def test_copies_of_the_target_block(task: str) -> None:
    result = run("target.leakage", synth.with_leakage(data(task), "target"), task=task)
    assert (result.score, result.severity.value, result.blocking) == (0.0, "fail", True)
    assert result.evidence["top_features"][0]["feature"] == "leak"
    assert result.evidence["n_leak"] == 1
    assert "when leak is recorded" in result.recommendations[0]


@pytest.mark.req("R-02.5")
def test_noisy_copy_is_a_suspect() -> None:
    for n in (200, 5000):
        df = synth.with_leakage(data("regression", n=n), "target", "noisy_copy")
        result = run("target.leakage", df, **REGRESS)
        assert result.evidence["top_features"][0]["flag"] == "suspect", n
    assert (result.severity.value, result.blocking) == ("warn", False)
    assert result.score == pytest.approx(2 / 3)


@pytest.mark.req("R-02.5")
@pytest.mark.parametrize("n", [60, 300, 2000])
@pytest.mark.parametrize("tail", [False, True])
def test_a_copy_is_found_in_small_data_and_with_a_long_tail(n: int, tail: bool) -> None:
    """A small model can't reproduce extreme values. Ranks can (proposal 0014)."""
    df = data("regression", n=n)
    if tail:
        df["target"] = np.exp(1.5 * df["target"])
    clean = run("target.leakage", df, **REGRESS)
    assert clean.evidence["n_leak"] == clean.evidence["n_suspect"] == 0
    result = run("target.leakage", synth.with_leakage(df, "target"), **REGRESS)
    assert result.blocking
    top = result.evidence["top_features"][0]
    assert (top["feature"], top["flag"]) == ("leak", "leak")
    hidden = df.assign(leak=-np.sqrt(df["target"] - df["target"].min()))  # any one-to-one change
    assert run("target.leakage", hidden, **REGRESS).evidence["n_leak"] == 1


def test_ranks_are_compared_only_where_they_mean_something() -> None:
    df = data("regression", n=400)
    df["sparse"] = df["target"].where(np.arange(400) < 20)  # 20 values: too few to judge
    df["flat"] = 1.0
    result = run("target.leakage", df, **REGRESS)
    assert result.evidence["n_leak"] == 0
    assert all(np.isfinite(f["metric"]) for f in result.evidence["top_features"])
    words = data(n=400)
    measures = {f["measure"] for f in run("target.leakage", words).evidence["top_features"]}
    assert measures == {"auc"}


def test_value_recorded_after_the_event() -> None:
    df = synth.with_leakage(data(), "target", "post_event")
    assert run("target.leakage", df).evidence["n_leak"] == 1


@pytest.mark.req("R-02.5")
def test_an_id_in_target_order() -> None:
    df = data().sort_values("target", ignore_index=True)
    result = run("target.leakage", df.assign(row_id=range(1000)))
    assert result.evidence["n_id_signal"] == 1
    top = result.evidence["top_features"][0]
    assert (top["feature"], top["flag"]) == ("row_id", "id_signal")
    assert top["metric"] == pytest.approx(1.0, abs=0.01)
    assert not result.blocking
    text_id = df.assign(code=[f"A{i:04d}" for i in range(1000)])
    assert run("target.leakage", text_id).evidence["n_id_signal"] == 1
    mixed = df.sample(frac=1, random_state=0, ignore_index=True).assign(row_id=range(1000))
    assert run("target.leakage", mixed).evidence["n_id_signal"] == 0


@pytest.mark.req("R-02.5")
def test_checked_columns_stop_counting() -> None:
    """You looked at a strong feature and it is honest (proposal 0017)."""
    df = synth.with_leakage(data("regression", n=2000), "target", "noisy_copy")
    df["again"] = df["leak"] * 2
    plain = run("target.leakage", df, **REGRESS)
    assert plain.evidence["n_suspect"] == 2
    assert "checked_columns" in plain.recommendations[-1]

    one = run("target.leakage", df, **REGRESS, checked_columns="leak")
    assert (one.evidence["n_suspect"], one.evidence["n_checked"]) == (1, 1)
    assert one.score == pytest.approx(2 / 3)
    assert "You marked leak as checked" in one.summary
    assert not any("when leak is" in advice for advice in one.recommendations)

    config = {"target": {"checked_columns": ["leak", "again", "x0"]}}
    both = run("target.leakage", df, **REGRESS, config=config)
    assert (both.score, both.severity.value, both.recommendations) == (1.0, "pass", [])
    flags = {f["feature"]: f["flag"] for f in both.evidence["top_features"]}
    assert (flags["leak"], flags["again"], flags["x0"]) == ("checked", "checked", None)


def test_a_checked_copy_still_blocks() -> None:
    df = synth.with_leakage(data(n=500), "target")
    result = run("target.leakage", df, checked_columns=["leak"])
    assert result.blocking
    assert result.evidence["n_checked"] == 0


def test_a_checked_id_stops_counting() -> None:
    df = data().sort_values("target", ignore_index=True).assign(row_id=range(1000))
    result = run("target.leakage", df, checked_columns=["row_id"])
    assert (result.evidence["n_id_signal"], result.evidence["n_checked"]) == (0, 1)
    assert result.score == 1.0


def test_a_checked_column_must_exist() -> None:
    with pytest.raises(InputError, match="checked column 'gone'") as caught:
        survey(data(n=100), checked_columns=["gone"], **CLASSIFY)
    assert caught.value.code.value == "COLUMN_NOT_FOUND"


def test_many_suspects_warn_at_most() -> None:
    df = data(n=500)
    for i in range(4):
        df[f"copy{i}"] = df["target"]
    config = {"checks": {"target.leakage": {"leak_auc": 1.1}}}
    result = run("target.leakage", df, config=config)
    assert (result.score, result.severity.value, result.blocking) == (0.0, "warn", False)


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_leakage_screens_the_features_when_there_are_many(task: str) -> None:
    df = synth.with_leakage(
        synth.with_missing(data(task, n=800, n_numeric=12), 0.1, cols=["x0", "c0"]), "target"
    )
    config = {"checks": {"target.leakage": {"max_features": 3}}}
    result = run("target.leakage", df, task=task, config=config)
    assert result.evidence["n_features_tested"] == 3
    assert result.evidence["n_leak"] == 1


# ---------------------------------------------------------------- label consistency


@pytest.mark.req("R-02.5")
def test_label_consistency() -> None:
    df = data()
    copies = df.head(100).assign(target=1 - df["target"].head(100))
    flawed = pd.concat([df.iloc[:-100], copies], ignore_index=True)
    assert_detects("target.label_consistency", df, flawed, "classification", target="target")
    result = run("target.label_consistency", flawed)
    assert result.evidence["affected_share"] == 0.2
    assert result.evidence["conflict_rate"] == 1.0
    clean = run("target.label_consistency", df)
    assert (clean.score, clean.confidence) == (1.0, 0.5)
    # An ID doesn't hide the conflict, and two gaps count as the same value.
    hidden = flawed.assign(row_id=range(1000), x0=np.nan, gap=[None, np.nan] * 500)
    assert run("target.label_consistency", hidden).evidence["affected_share"] >= 0.2


def test_label_consistency_for_numbers() -> None:
    df = pd.DataFrame({"x": np.repeat(np.arange(50.0), 2), "target": np.repeat(10.0, 100)})
    df.loc[[0, 2, 4], "target"] = [20.0, 10.5, 11.0]  # only the first pair is far apart
    result = run("target.label_consistency", df, **REGRESS)
    assert result.evidence["affected_share"] == 0.02
    assert result.evidence["cv_within"] == pytest.approx(
        np.mean([5 / 15, 0.25 / 10.25, 0.5 / 10.5] + [0] * 47), rel=1e-4
    )


# ---------------------------------------------------------------- signal


@pytest.mark.req("R-02.5")
@pytest.mark.parametrize("task", ["classification", "regression"])
def test_signal(task: str) -> None:
    strong = data(task, n=2000, signal=2.0)
    assert_no_false_alarm("target.signal", strong, task, target="target")
    shuffled = synth.with_random_labels(strong, "target")
    assert_detects("target.signal", strong, shuffled, task, max_score=0.3, target="target")
    result = run("target.signal", shuffled, task=task)
    assert result.severity.value == "fail"
    assert not result.blocking
    assert "than always g" in result.summary


@pytest.mark.req("R-02.5")
def test_signal_falls_with_label_noise() -> None:
    df = data(n=2000, signal=2.0)
    ladder = [synth.with_label_noise(df, "target", r) for r in (0, 0.1, 0.2, 0.3, 0.4)]
    assert_monotone("target.signal", ladder, "classification", target="target")


def test_signal_finds_a_target_with_a_different_seed_of_nothing() -> None:
    """Confidence follows the number of rows."""
    small = run("target.signal", data(n=200, signal=3.0))
    large = run("target.signal", data(n=3000, signal=3.0))
    assert small.confidence < large.confidence


# ---------------------------------------------------------------- learning curve


@pytest.mark.req("R-02.5")
@pytest.mark.slow
def test_more_rows_flatten_the_curve() -> None:
    small, large = (
        run("target.learning_curve", data(n=n, signal=2.0)).score for n in (300, 20_000)
    )
    assert small is not None
    assert large is not None
    assert large > small


def test_learning_curve_points() -> None:
    result = run("target.learning_curve", data(n=400, signal=3.0))
    points = result.evidence["points"]
    assert [p["fraction"] for p in points] == [0.1, 0.25, 0.5, 0.75, 1.0]
    assert result.evidence["tail_slope"] == pytest.approx(
        points[4]["mean"] - points[2]["mean"], abs=1e-5
    )
    assert result.evidence["_figures"][0]["kind"] == "line"
    assert run("target.learning_curve", data(n=199)).severity.value == "skipped"


def test_the_curve_does_not_depend_on_the_signal_check() -> None:
    df = data(n=300)
    alone = run("target.learning_curve", df)
    both = survey(
        df, config={"enabled": ["target.learning_curve", "target.signal"]}, **CLASSIFY
    ).results[0]
    assert alone.evidence == both.evidence


# ---------------------------------------------------------------- sample sufficiency


@pytest.mark.req("R-02.5")
def test_sample_sufficiency() -> None:
    assert_detects(
        "target.sample_sufficiency",
        data(n=2000),
        data(n=100, n_numeric=40),
        "classification",
        target="target",
    )
    levels = [f"level {i}" for i in range(30)]
    df = pd.DataFrame(
        {
            "x": np.arange(600.0),
            "many": np.tile(levels, 20),
            "flag": np.tile([True, False], 300),
            "target": np.repeat([0, 1], [480, 120]),
        }
    )
    result = run("target.sample_sufficiency", df)
    assert result.evidence["n_encoded_features"] == 1 + 20 + 1
    assert result.evidence["epv"] == pytest.approx(120 / 22, rel=1e-5)
    assert result.score == pytest.approx(np.log10(120 / 22 / 2), rel=1e-4)
    rows = run("target.sample_sufficiency", df.assign(target=np.arange(600) * 1.5), **REGRESS)
    assert rows.evidence["rpv"] == pytest.approx(600 / 22, rel=1e-5)


# ---------------------------------------------------------------- all together


@pytest.mark.req("R-02.5")
@pytest.mark.parametrize("seed", range(5))
def test_end_to_end(seed: int) -> None:
    df = data(n=500, seed=seed)
    assert survey(df, **CLASSIFY).overall.verdict.value in ("GO", "CAUTION")
    leaky = survey(synth.with_leakage(df, "target"), **CLASSIFY)
    assert leaky.overall.verdict.value == "NO-GO"


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_checks_survive_odd_frames(task: str) -> None:
    n = 60
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, n)
    frames = [
        pd.DataFrame({"target": y}),
        pd.DataFrame({"target": y, "when": pd.date_range("2026-01-01", periods=n)}),
        pd.DataFrame({"target": y, "x": [np.inf, -np.inf, np.nan] * 20}),
        pd.DataFrame({"target": y, "x": [None] * n, "c": pd.Categorical(["a", "b"] * 30)}),
        pd.DataFrame({"target": y, "nested": [[1], [2, 3]] * 30, "x": rng.normal(size=n)}),
        pd.DataFrame({"target": y, "mixed": [1, "a", None] * 20, "x": rng.normal(size=n)}),
        pd.DataFrame({"target": pd.array([0, 1, None] * 20, dtype="Int64"), "x": range(n)}),
        pd.DataFrame({"target": [0, 1] + [None] * 58, "x": range(n)}),
        pd.DataFrame({"target": [0] * 59 + [1], "x": rng.normal(size=n)}),
    ]
    if task == "classification":
        frames.append(pd.DataFrame({"target": [f"c{i}" for i in range(n)], "x": range(n)}))
    for i, df in enumerate(frames):
        report = survey(df, task=task, target="target")
        assert [r.error for r in report.results if r.error] == [], i


def test_row_order_of_the_index_does_not_matter() -> None:
    df = data(n=300)
    moved = df.set_axis(range(1000, 1300), axis=0)
    for a, b in zip(survey(df, **CLASSIFY).results, survey(moved, **CLASSIFY).results, strict=True):
        assert a.evidence == b.evidence, a.check_id


@pytest.mark.req("R-02.7")
@pytest.mark.slow
@pytest.mark.parametrize("task", ["classification", "regression"])
def test_fifty_thousand_rows_take_under_a_minute(task: str) -> None:
    df = data(task, n=50_000, n_numeric=40, n_categorical=10)
    # R-02.7 is about the checks that fit models. The checks of later phases have their own
    # limits (R-03.7, R-04.5) and their own tests, so they are left out of this minute.
    later = [c.id for c in get_registry() if c.category in ("coverage", "information")]
    started = time.perf_counter()
    report = survey(df, task=task, target="target", config={"disabled": later})
    assert [r.error for r in report.results if r.error] == []
    assert time.perf_counter() - started < 60
