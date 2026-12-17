from __future__ import annotations

import inspect

import numpy as np
import pandas as pd
import pytest

from surveyor.core.scoring import ramp
from surveyor.testing import assert_detects, assert_monotone, assert_no_false_alarm, synth
from surveyor.testing.asserts import ladder_correlation
from tests.conftest import make_check

SEEDS = range(5)


@pytest.mark.req("R-00.29")
@pytest.mark.parametrize("seed", SEEDS)
def test_make_tabular(seed: int) -> None:
    df, target = synth.make_tabular(n=3000, n_classes=3, seed=seed)
    assert list(df.columns) == ["x0", "x1", "x2", "x3", "x4", "c0", "c1", target]
    assert df[target].value_counts().tolist() == [1000, 1000, 1000]
    numeric = df[[f"x{i}" for i in range(5)]]
    assert numeric.mean().abs().max() < 0.1
    assert (numeric.std() - 1).abs().max() < 0.1
    off_diagonal = numeric.corr().to_numpy()[np.triu_indices(5, 1)]
    assert np.abs(off_diagonal).max() > 0.05
    assert df[["c0", "c1"]].nunique().between(3, 5).all()
    pd.testing.assert_frame_equal(df, synth.make_tabular(n=3000, n_classes=3, seed=seed)[0])


@pytest.mark.req("R-00.29")
def test_make_tabular_options() -> None:
    df, target = synth.make_tabular(task="regression", signal=3.0, n_categorical=0)
    assert df[target].nunique() == 1000
    r2 = lambda d: np.linalg.lstsq(d.iloc[:, :5], d[target], rcond=None)[1][0]  # noqa: E731
    weak, _ = synth.make_tabular(task="regression", signal=0.0, n_categorical=0)
    share = lambda d: 1 - r2(d) / ((d[target] - d[target].mean()) ** 2).sum()  # noqa: E731
    assert share(df) > 0.5 > 0.05 > share(weak)
    assert synth.make_tabular(n=0)[0].empty
    assert list(synth.make_tabular(n_numeric=0, n_categorical=1)[0]) == ["c0", "target"]
    with pytest.raises(ValueError, match="task"):
        synth.make_tabular(task="rag")


@pytest.mark.req("R-00.29")
@pytest.mark.parametrize("pattern", ["mcar", "mar", "mnar"])
@pytest.mark.parametrize("seed", SEEDS)
def test_with_missing(pattern: str, seed: int) -> None:
    df, _ = synth.make_tabular(seed=seed)
    before = df.copy(deep=True)
    out = synth.with_missing(df, 0.2, cols=["x1", "c0"], pattern=pattern, driver=None, seed=seed)
    pd.testing.assert_frame_equal(df, before)
    assert out.isna().sum()[lambda s: s > 0].to_dict() == {"x1": 200, "c0": 200}
    blank = out["x1"].isna()
    link = {"mcar": "x0", "mar": "x0", "mnar": "x1"}[pattern]
    strength = blank.astype(float).corr(df[link])
    assert strength < 0.15 if pattern == "mcar" else strength > 0.3


@pytest.mark.req("R-00.29")
def test_with_missing_edges() -> None:
    df, _ = synth.make_tabular(n=50)
    assert synth.with_missing(df, 1.0).isna().all(axis=None)
    assert synth.with_missing(df, 0.5, pattern="mar", driver="c0")["c0"].notna().all()
    for bad in ({"rate": 1.5}, {"rate": 0.1, "pattern": "odd"}):
        with pytest.raises(ValueError, match="must be"):
            synth.with_missing(df, **bad)
    with pytest.raises(ValueError, match="driver"):
        synth.with_missing(df[["c0"]], 0.1, pattern="mar")


@pytest.mark.req("R-00.29")
@pytest.mark.parametrize("seed", SEEDS)
def test_with_duplicates(seed: int) -> None:
    df, _ = synth.make_tabular(seed=seed)
    out = synth.with_duplicates(df, 0.25, seed=seed)
    assert out.shape == df.shape
    assert out.duplicated().mean() == 0.25

    with_id = df.assign(id=range(1000))
    hidden = synth.with_duplicates(with_id, 0.25, ignore_cols=["id"], seed=seed)
    assert hidden["id"].tolist() == list(range(1000))
    assert hidden.duplicated().sum() == 0
    assert hidden.drop(columns="id").duplicated().mean() == 0.25
    with pytest.raises(ValueError, match="no original"):
        synth.with_duplicates(df, 1.0)


LATER = [
    "with_hole",
    "with_cluster",
    "with_redundant",
    "with_noise_features",
    "make_blobs_frame",
    "make_uniform_frame",
    "make_series",
    "with_ts_gaps",
    "with_breaks",
    "make_corpus",
    "with_near_dups",
    "with_pii",
    "with_boilerplate",
]


@pytest.mark.req("R-00.29")
@pytest.mark.parametrize("name", LATER)
def test_later_functions_say_when_they_arrive(name: str) -> None:
    function = getattr(synth, name)
    required = [p for p in inspect.signature(function).parameters.values() if p.default is p.empty]
    assert "seed" in inspect.signature(function).parameters
    with pytest.raises(NotImplementedError, match=r"Phase \d"):
        function(*[None] * len(required))


@pytest.mark.req("R-00.29")
def test_asserts() -> None:
    big, _ = synth.make_tabular(n=2000)
    ladder = [big.head(n) for n in (900, 700, 500, 300, 100)]
    check = "quality.rows"
    make_check(
        lambda self, ctx: self.result(
            score=ramp(len(ctx.data), good=1000, bad=30), summary="", evidence={}
        ),
        id=check,
    )
    assert_no_false_alarm(check, big)
    assert_detects(check, big, big.head(100))
    assert_monotone(check, ladder)
    with pytest.raises(AssertionError, match="false alarm"):
        assert_no_false_alarm(check, big.head(100))
    with pytest.raises(AssertionError, match="missed"):
        assert_detects(check, big, big.head(900))
    with pytest.raises(AssertionError, match="separate"):
        assert_detects(check, big.head(20), big.head(10))
    with pytest.raises(AssertionError, match="steadily"):
        assert_monotone(check, ladder[::-1])
    with pytest.raises(AssertionError, match="steadily"):
        assert_monotone(check, [big] * 4)
    with pytest.raises(AssertionError, match="did not run"):
        assert_no_false_alarm("quality.gone", big, config={})
    make_check(requires=frozenset({"time"}))
    with pytest.raises(AssertionError, match="gave no score"):
        assert_no_false_alarm("quality.fake", big)


def test_with_outliers() -> None:
    df = pd.DataFrame({"x": range(1000), "flat": 1.0, "c": "a"}).astype({"x": float})
    out = synth.with_outliers(df, 0.12)
    assert (out["x"] != df["x"]).sum() == (out["flat"] != 1.0).sum() == 120
    far = (out["x"] - df["x"].median()).abs()[out["x"] != df["x"]]
    assert far.min() >= 8 * 250 / 0.6745
    assert out["c"].equals(df["c"])
    pd.testing.assert_frame_equal(out, synth.with_outliers(df, 0.12))


def test_with_constant() -> None:
    df = pd.DataFrame({"x": range(250)})
    assert synth.with_constant(df, n_cols=2).nunique().tolist() == [250, 1, 1]
    quasi = synth.with_constant(df, quasi=True)["constant0"]
    assert quasi.value_counts().tolist() == [248, 2]


def test_with_mixed_types() -> None:
    df = pd.DataFrame({"x": [1.5, None] * 50})
    out = synth.with_mixed_types(df, "x", 0.3)["x"]
    words = out.isin(["unknown", "not recorded", "see notes"])
    assert words.sum() == 30
    assert set(out[~words].dropna()) == {"1.5"}


@pytest.mark.req("R-00.29")
def test_with_leakage() -> None:
    df, target = synth.make_tabular(n=2000, task="regression")
    assert synth.with_leakage(df, target)["leak"].equals(df[target].rename("leak"))
    noise = synth.with_leakage(df, target, "noisy_copy")["leak"] - df[target]
    assert noise.std() / df[target].std() == pytest.approx(0.3, abs=0.02)
    late = synth.with_leakage(df, target, "post_event")["leak"]
    assert df[target][late.notna()].min() > df[target][late.isna()].max()
    words = df.assign(target=np.where(df[target] > 0, "yes", "no"))
    late = synth.with_leakage(words, target, "post_event")["leak"]
    assert set(words[target][late.notna()]) == {"yes"}
    with pytest.raises(ValueError, match="kind"):
        synth.with_leakage(df, target, "other")  # type: ignore[arg-type]


@pytest.mark.req("R-00.29")
@pytest.mark.parametrize("share", [0.01, 0.2, 0.5])
def test_with_imbalance(share: float) -> None:
    df, target = synth.make_tabular(n=2000)
    shares = synth.with_imbalance(df, target, share)[target].value_counts(normalize=True)
    assert shares.min() == pytest.approx(share, abs=0.002)
    uneven = synth.with_imbalance(df, target, 0.1)  # the share can also go up
    assert synth.with_imbalance(uneven, target, 0.4)[target].mean() == pytest.approx(0.4, abs=0.01)
    with pytest.raises(ValueError, match="minority_share"):
        synth.with_imbalance(df, target, 0.0)


@pytest.mark.req("R-00.29")
def test_label_flaws() -> None:
    df, target = synth.make_tabular(n=1000, n_classes=3)
    words = df.assign(target=df[target].map({0: "a", 1: "b", 2: "c"}))
    for data in (df, words):
        noisy = synth.with_label_noise(data, target, 0.2)
        assert (noisy[target] != data[target]).sum() == 200
        assert set(noisy[target]) == set(data[target])
        shuffled = synth.with_random_labels(data, target)
        assert sorted(shuffled[target]) == sorted(data[target])
        assert (shuffled[target] != data[target]).mean() > 0.5
    numbers, target = synth.make_tabular(n=1000, task="regression")
    noisy = synth.with_label_noise(numbers, target, 0.2)
    assert (noisy[target] != numbers[target]).sum() == 200
    assert sorted(noisy[target]) == sorted(numbers[target])


def test_ladder_correlation_is_exact_at_the_limit() -> None:
    assert ladder_correlation([4, 5, 3, 2, 1]) == -0.9
