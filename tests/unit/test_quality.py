from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from surveyor import TaskSpec, survey
from surveyor.checks.quality.missing import cramers_v, pairwise_correlation
from surveyor.checks.quality.outliers import find_fences, quartile_skewness, tail_ratio
from surveyor.core.check import CheckResult
from surveyor.core.registry import get_registry
from surveyor.testing import assert_detects, assert_monotone, assert_no_false_alarm, synth

ROOT = Path(__file__).parents[2]
CHECKS = [
    "quality.balance",
    "quality.cardinality",
    "quality.constant",
    "quality.duplicates",
    "quality.missing",
    "quality.outliers",
    "quality.size",
    "quality.types",
]


def clean(seed: int = 0, **options: Any) -> pd.DataFrame:
    return synth.make_tabular(seed=seed, **options)[0]


def run(check: str, df: pd.DataFrame, **options: Any) -> CheckResult:
    config = {"enabled": [check], **options.pop("config", {})}
    [result] = survey(df, config=config, **options).results
    assert result.error is None, result.error
    return result


@pytest.mark.req("R-01.7", "R-01.8")
def test_registered_checks() -> None:
    found = [c for c in get_registry() if c.category == "quality"]
    assert [c.id for c in found] == CHECKS
    versions = {c.id: c.version for c in found if c.version != "1.0.1"}
    # quality.size uses the row count of the whole table for sampled data since 1.1.0 (R-09.9).
    # For a forecasting task it points to ts.history since 1.2.0, and quality.duplicates keeps
    # the time column in the comparison since 1.1.0, and sets aside row keys only since 1.2.0.
    assert versions == {
        "quality.balance": "1.0.0",
        "quality.duplicates": "1.2.0",
        "quality.outliers": "3.0.1",
        "quality.size": "1.2.0",
    }
    assert all(c.investigate for c in found)
    assert [c.id for c in found if c.blocking] == ["quality.size"]


@pytest.mark.req("R-01.10")
@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("check", CHECKS)
def test_no_false_alarm(check: str, seed: int) -> None:
    assert_no_false_alarm(check, clean(seed))


def many_levels() -> pd.DataFrame:
    shares = 1 / np.arange(1, 501) ** 1.5
    rng = np.random.default_rng(0)
    levels = rng.choice(500, size=1000, p=shares / shares.sum())
    return clean().assign(shop=[f"shop {i}" for i in levels])


def untidy() -> pd.DataFrame:
    df = synth.with_mixed_types(clean(), "x0", 0.3)
    df["x1"] = df["x1"].map(str)
    df["c0"] = df["c0"].where(df.index % 2 == 0, df["c0"].str.upper() + " ")
    return df


FLAWS = {
    "quality.missing": lambda: synth.with_missing(clean(), 0.4),
    "quality.duplicates": lambda: synth.with_duplicates(clean(), 0.25),
    "quality.outliers": lambda: synth.with_outliers(clean(), 0.12),
    "quality.constant": lambda: synth.with_constant(clean(n_numeric=4), n_cols=3),
    "quality.cardinality": lambda: many_levels()[["x0", "shop"]],
    "quality.types": untidy,
    "quality.size": lambda: clean(n=20),
}


@pytest.mark.req("R-01.10")
@pytest.mark.parametrize("check", [c for c in CHECKS if c != "quality.balance"])  # never judges
def test_planted_flaws_are_found(check: str) -> None:
    assert_detects(check, clean(), FLAWS[check]())


@pytest.mark.req("R-01.7")
@pytest.mark.parametrize(
    ("check", "flaw", "rates"),
    [
        ("quality.missing", synth.with_missing, [0, 0.1, 0.2, 0.3, 0.4, 0.5]),
        ("quality.duplicates", synth.with_duplicates, [0, 0.05, 0.1, 0.15, 0.2, 0.3]),
        ("quality.outliers", synth.with_outliers, [0, 0.03, 0.06, 0.09, 0.12, 0.15]),
    ],
)
def test_ladders(check: str, flaw: Any, rates: list[float]) -> None:
    assert_monotone(check, [flaw(clean(), rate) for rate in rates])


# ---------------------------------------------------------------- missing


@pytest.mark.req("R-01.7")
def test_missing_metrics_and_score() -> None:
    df = pd.DataFrame({"a": [1.5, None, None, None], "b": [2.5, 3.5, 4.5, None], "gone": None})
    df["key"] = "same"
    result = run("quality.missing", df)
    # "gone" is empty and "key" is constant, so neither is a feature. "a" holds one value.
    assert result.evidence["cell_rate"] == 0.25
    assert result.evidence["columns"] == [{"name": "b", "missing_rate": 0.25}]

    df = pd.DataFrame({"a": [1.0, 2.0, 5.0, 7.0] + [None] * 6, "b": np.arange(10) / 3})
    result = run("quality.missing", df)
    assert (result.evidence["cell_rate"], result.evidence["row_rate"]) == (0.3, 0.6)
    assert result.evidence["frac_cols_over_50"] == 0.5
    assert result.score == 0.0
    assert "a" in result.recommendations[0]
    lenient = run(
        "quality.missing", df, config={"checks": {"quality.missing": {"col_drop_threshold": 0.7}}}
    )
    assert lenient.score == pytest.approx(0.4)


@pytest.mark.req("R-01.10")
def test_informative_missingness_names_the_driver() -> None:
    df = synth.with_missing(clean(), 0.2, cols=["x1"], pattern="mar", driver="x0")
    [pair, *_] = run("quality.missing", df).evidence["informative_pairs"]
    assert (pair["column"], pair["related_to"], pair["measure"]) == ("x1", "x0", "point_biserial")

    df = clean()
    df["x1"] = df["x1"].mask(df["c0"] == df["c0"].iloc[0])
    result = run("quality.missing", df)
    assert result.evidence["informative_pairs"][0]["related_to"] == "c0"
    assert result.evidence["informative_pairs"][0]["measure"] == "cramers_v"
    assert any("missing indicator" in text for text in result.recommendations)
    assert (
        run("quality.missing", synth.with_missing(clean(), 0.2)).evidence["informative_pairs"] == []
    )


def test_pairwise_correlation_matches_scipy() -> None:
    rng = np.random.default_rng(1)
    flags = (rng.random((300, 2)) < 0.3).astype(float)
    values = rng.normal(size=(300, 3)) * [1, 1e200, 1e-9] + flags[:, :1] * [1, 1e200, 0]
    values[rng.random(values.shape) < 0.2] = np.nan
    found = pairwise_correlation(flags, values)
    for i in range(2):
        for j in range(3):
            keep = ~np.isnan(values[:, j])
            scale = np.abs(values[keep, j]).max()
            expected = stats.pointbiserialr(flags[keep, i], values[keep, j] / scale)[0]
            assert found[i, j] == pytest.approx(expected, abs=1e-9)
    assert pairwise_correlation(np.ones((5, 1)), np.ones((5, 1))).tolist() == [[0.0]]


def test_cramers_v_matches_the_published_formula() -> None:
    rng = np.random.default_rng(2)
    codes = rng.integers(0, 4, size=500)
    flag = (rng.random(500) < 0.1 + 0.2 * codes).astype(np.intp)
    table = pd.crosstab(flag, codes)
    chi2 = stats.chi2_contingency(table, correction=False)[0]
    n, (r, k) = 500, table.shape
    phi2 = max(0, chi2 / n - (k - 1) * (r - 1) / (n - 1))
    expected = np.sqrt(phi2 / min(k - (k - 1) ** 2 / (n - 1) - 1, r - (r - 1) ** 2 / (n - 1) - 1))
    assert cramers_v(flag, codes, 4) == pytest.approx(expected)
    assert cramers_v(codes % 2, codes % 2, 2) == pytest.approx(1.0)
    assert cramers_v(flag, np.full(500, -1), 0) == cramers_v(flag, np.zeros(500, np.intp), 1) == 0


# ---------------------------------------------------------------- duplicates


@pytest.mark.req("R-01.10")
def test_copies_that_differ_by_an_id() -> None:
    df = clean().assign(id=range(1000))
    result = run("quality.duplicates", synth.with_duplicates(df, 0.15, ignore_cols=["id"]))
    assert result.evidence["exact_rate"] == 0.0
    assert result.evidence["hidden_rate"] == pytest.approx(0.15)
    assert any("ID or time" in text for text in result.recommendations)


@pytest.mark.req("R-01.10")
def test_a_repeating_key_stays_in_the_comparison() -> None:
    # 500 orders, each for two users: the rows of a pair differ only in the key.
    base = clean().iloc[:500]
    df = pd.concat([base.assign(user_key=range(500)), base.assign(user_key=range(250, 750))])
    result = run("quality.duplicates", df.reset_index(drop=True))
    assert result.evidence["n_hidden"] == 0


@pytest.mark.req("R-01.10")
def test_a_unique_name_stays_in_the_comparison() -> None:
    # 500 products in two colours each: the rows of a pair differ only in the name.
    base = clean().iloc[:500]
    names = [f"product {i}" for i in range(1000)]
    df = pd.concat([base, base]).reset_index(drop=True).assign(product=names)
    assert run("quality.duplicates", df).evidence["n_hidden"] == 0
    renamed = run("quality.duplicates", df.rename(columns={"product": "product_uuid"}))
    assert renamed.evidence["n_hidden"] == 500
    report = survey(
        df, config={"enabled": ["quality.duplicates"]}, schema={"product": "identifier"}
    )
    assert report.results[0].evidence["n_hidden"] == 500


def test_duplicate_groups_and_the_time_column() -> None:
    df = pd.DataFrame({"a": [1, 1, 1, 2, 2, 3], "b": [None] * 6, "t": range(6)})
    result = run("quality.duplicates", df, task=TaskSpec(time="t"))
    assert result.evidence["n_exact"] == 0
    assert result.evidence["n_hidden"] == 3
    assert (result.evidence["n_duplicate_groups"], result.evidence["largest_group"]) == (2, 3)
    lists = pd.DataFrame({"a": [[1], [1], [2]]})
    assert run("quality.duplicates", lists).evidence["n_exact"] == 1


# ---------------------------------------------------------------- outliers


@pytest.mark.req("R-01.7")
def test_outlier_rules() -> None:
    values = np.array([1.0, 2, 3, 4, 5, 100])
    found = find_fences(values)
    assert found.method == "modified_z"
    assert found.rate == pytest.approx(1 / 6)
    assert found.upper == pytest.approx(3.5 + 3.5 * 1.5 / 0.6745)

    # More than half the values are 0, so the MAD is 0 but the quartiles differ.
    iqr = find_fences(np.array([0.0] * 60 + [1.0] * 38 + [50.0, -50.0]))
    assert (iqr.method, iqr.lower, iqr.upper, iqr.rate) == ("iqr", -3.0, 4.0, 0.02)

    rare = find_fences(np.array([0.0] * 995 + [7.0] * 5))
    assert (rare.method, rare.rate) == ("not_median", 0.005)
    common = find_fences(np.array([0.0] * 800 + [7.0] * 200))
    assert (common.method, common.rate) == ("none", 0.0)
    assert find_fences(np.array([1.0, 2, 3, 4, np.inf])).rate == 0.2


def test_a_long_tail_is_not_a_column_full_of_outliers() -> None:
    """Prices and counts are judged on their logarithms (proposal 0013)."""
    rng = np.random.default_rng(0)
    prices = rng.lognormal(3, 1.2, 5000)
    found = find_fences(prices)
    assert found.method == "modified_z_log"
    assert found.rate < 0.005
    assert found.lower is not None
    assert found.upper is not None
    assert 0 < found.lower < np.median(prices) < found.upper
    # A real outlier in such a column is still one, at both ends.
    wild = find_fences(np.append(prices, [1e9, 1e-9, np.inf]))
    assert wild.rate == pytest.approx(found.rate * 5000 / 5003 + 3 / 5003)
    # Zeros have no logarithm. They count as normal values.
    counts = find_fences(np.append(prices, np.zeros(1000)))
    assert counts.method.endswith("_log")
    assert counts.rate < 0.005

    even = find_fences(rng.normal(50, 10, 5000))
    assert even.method == "modified_z"
    below_zero = find_fences(np.append(prices, -1.0))
    assert below_zero.method == "modified_z"
    assert below_zero.rate > 0.05


def test_small_values_are_not_outliers_on_a_log_scale() -> None:
    """Ages lean a little to the right, but a baby is not an outlier (proposal 0016)."""
    titanic = pd.read_csv(ROOT / "data/reference/titanic/titanic.csv", na_values=["?"])
    ages = titanic["age"].dropna().to_numpy(dtype=float)
    assert quartile_skewness(ages) > 0.2
    assert abs(quartile_skewness(np.log(ages))) < quartile_skewness(ages)  # the rule of 0013
    found = find_fences(ages)
    assert found.method == "modified_z"
    assert found.rate < 0.02
    assert find_fences(titanic["fare"].dropna().to_numpy(dtype=float)).method.endswith("_log")
    assert tail_ratio(np.array([1.0, 2, 3, 4, 5])) == pytest.approx(1.0)
    assert tail_ratio(np.array([1.0, 1, 1, 9])) == float("inf")
    assert tail_ratio(np.array([])) == float("inf")


def test_outliers_edges() -> None:
    assert run("quality.outliers", pd.DataFrame({"c": list("ab") * 20})).skipped_reason
    few = run("quality.outliers", pd.DataFrame({"n": [1, 2, 3] * 20}))
    assert few.skipped_reason == "needs a continuous numeric column"
    wild = clean(n=100)
    wild.loc[0, "x0"], wild.loc[1, "x0"] = np.inf, 1e300
    result = run("quality.outliers", wild)
    assert result.evidence["columns"][0]["rate"] == 0.02
    assert 0 <= result.evidence["iforest_flag_rate"] <= 1


def test_a_sample_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("surveyor.checks.quality.outliers.SAMPLE_ROWS", 100)
    evidence = run("quality.outliers", clean()).evidence
    assert (evidence["sampled"], evidence["sample_rows"]) == (True, 100)
    assert evidence["total_rows"] == 1000
    gaps = synth.with_missing(clean(), 0.1)
    assert run("quality.missing", gaps, config={"max_rows": 50}).evidence["sample_rows"] == 50


# ---------------------------------------------------------------- constant, cardinality


@pytest.mark.req("R-01.7")
def test_constant_columns() -> None:
    df = synth.with_constant(clean(), n_cols=1, quasi=True)
    df["mostly_missing"] = [1.5, 2.5, *[None] * 998]
    df["empty"] = None
    result = run("quality.constant", df)
    assert result.evidence["columns"] == [
        {"name": "constant0", "top_share": 0.99},
        {"name": "mostly_missing", "top_share": 0.998},
        {"name": "empty", "top_share": 1.0},
    ]
    assert result.score == pytest.approx(1 - 3 / 11 / 0.3)


@pytest.mark.req("R-01.7")
def test_cardinality_flags_high_and_rare() -> None:
    result = run("quality.cardinality", many_levels())
    shop = next(c for c in result.evidence["columns"] if c["name"] == "shop")
    assert shop["high_cardinality"]
    assert shop["rare_share"] > 0.15
    assert len(result.recommendations) == 2
    assert run("quality.cardinality", clean(n_categorical=0)).skipped_reason


@pytest.mark.req("R-00.23")
def test_rare_labels_are_masked() -> None:
    cities = ["Oslo"] * 500 + ["Rome"] * 488 + ["rome "] * 8 + ["Hamlet"] * 2 + ["hamlet"] * 2
    df = pd.DataFrame({"city": cities, "x": np.arange(1000) / 7})
    top = run("quality.cardinality", df).evidence["columns"][0]["top_levels"]
    assert top == {"Oslo": 500, "Rome": 488, "rome ": 8, "<rare>": 4}
    [column] = run("quality.types", df).evidence["columns"]
    assert column["spellings"] == [{"Rome": 488, "rome ": 8}, {"<rare>": 4}]


# ---------------------------------------------------------------- types, size


@pytest.mark.req("R-01.7")
def test_type_flags() -> None:
    df = untidy()
    df["price"] = [f"{1 + i % 9},{100 + i % 800}" for i in range(1000)]
    df["stars"] = [1, 2, 3, 4] * 250
    df["zip"] = [f"0{2134 + i % 40}" for i in range(1000)]
    result = run("quality.types", df)
    flags = {c["name"]: c["flags"] for c in result.evidence["columns"]}
    assert flags == {
        "x0": ["mixed_types"],
        "x1": ["numbers_stored_as_text"],
        "c0": ["inconsistent_spelling"],
        "price": ["numbers_stored_as_text"],
        "stars": ["low_cardinality_integer"],
    }
    assert result.evidence["frac_flagged"] == pytest.approx(4 / 11, abs=1e-6)
    assert len(result.recommendations) == 4


@pytest.mark.req("R-01.7")
@pytest.mark.parametrize(
    ("n", "severity", "verdict"), [(20, "fail", "NO-GO"), (29, "fail", "NO-GO"), (30, "warn", None)]
)
def test_size_blocks_only_below_30_rows(n: int, severity: str, verdict: str | None) -> None:
    report = survey(clean(n=n))
    result = next(r for r in report.results if r.check_id == "quality.size")
    assert result.severity.value == severity
    assert (report.overall.blocking_failures == ["quality.size"]) is (severity == "fail")
    if verdict:
        assert report.overall.verdict.value == verdict


@pytest.mark.req("R-01.7")
def test_size_score() -> None:
    result = run("quality.size", clean(n=525, n_numeric=24, n_categorical=0))
    assert result.evidence["rows_per_feature"] == 21.0
    assert result.score == pytest.approx(0.25 + 0.5 * np.log10(21 / 5))


# ---------------------------------------------------------------- whole reports


def test_checks_survive_odd_frames() -> None:
    frames = [
        pd.DataFrame(),
        pd.DataFrame({"a": []}),
        pd.DataFrame({"a": [1.5]}),
        pd.DataFrame({"a": [None, None]}),
        pd.DataFrame({"id": range(60)}),
        pd.DataFrame({"a": [np.inf, -np.inf, np.nan, 1.5] * 10}),
        pd.DataFrame({"a": pd.to_timedelta(range(40), unit="s"), "b": [{1}, {2}] * 20}),
        pd.DataFrame({"a": pd.array([1, None, 3] * 10, dtype="Int64"), "b": [1, "x", 2.5] * 10}),
        pd.DataFrame({"a": pd.Categorical(["x", "y"] * 20, categories=list("xyz"))}),
        pd.DataFrame({"a": np.arange(40) / 3}, index=[0] * 40),
        pd.DataFrame({"a": [10**30, 5, 7] * 20}),
    ]
    for df in frames:
        for schema in (None, dict.fromkeys(df.columns, "numeric_continuous")):
            report = survey(df, schema=schema)
            assert {r.check_id: r.error for r in report.results if r.error} == {}, df


def test_rows_labels_do_not_change_the_result() -> None:
    df = synth.with_missing(clean(), 0.1)
    relabelled = df.set_index(pd.Index([7] * len(df)))
    one, two = survey(df), survey(relabelled)
    assert [r.evidence for r in one.results] == [r.evidence for r in two.results]


# --- quality.balance (proposal 0028) ------------------------------------------------------------


def balance_frame(n: int = 1000) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "plan": rng.choice(["basic", "plus", "pro"], n, p=[0.8, 0.15, 0.05]),
            "active": rng.random(n) < 0.3,
            "seats": rng.choice([1, 2, 3, 4], n, p=[0.4, 0.3, 0.2, 0.1]),
            "refund": np.where(rng.random(n) < 0.9, 0.0, rng.gamma(2.0, 50.0, n).round(2)),
            "spend": rng.normal(100, 20, n),
            "churned": rng.choice(["no", "yes"], n, p=[0.85, 0.15]),
        }
    )


@pytest.mark.req("R-01.13")
def test_balance_lists_the_share_of_every_value() -> None:
    df = balance_frame()
    result = run("quality.balance", df, task="classification", target="churned")
    assert (result.score, result.severity.value, result.confidence) == (1.0, "pass", 1.0)
    columns = {c["name"]: c for c in result.evidence["columns"]}
    assert list(columns) == ["plan", "active", "seats", "churned"]  # the target is listed too
    plan = columns["plan"]
    assert [x["value"] for x in plan["levels"]] == ["basic", "plus", "pro"]
    for level in plan["levels"]:
        assert level["rows"] == int((df["plan"] == level["value"]).sum())
        assert level["share"] == pytest.approx(level["rows"] / len(df))
    assert sum(x["share"] for x in plan["levels"]) == pytest.approx(1.0)
    assert plan["top_share"] == pytest.approx((df["plan"] == "basic").mean())
    assert plan["balance"].startswith("basic 7") and ", plus 1" in plan["balance"]
    assert [x["value"] for x in columns["seats"]["levels"]] == ["1", "2", "3", "4"]
    assert {x["value"] for x in columns["active"]["levels"]} == {"True", "False"}


@pytest.mark.req("R-01.13")
def test_balance_names_the_most_lopsided_columns() -> None:
    df = balance_frame()
    result = run("quality.balance", df, task="classification", target="churned")
    (refund,) = result.evidence["dominant_values"]
    assert refund["name"] == "refund" and refund["value"] == "0"
    assert refund["share"] == pytest.approx((df["refund"] == 0).mean())
    assert result.summary.startswith("The most lopsided columns: refund (")
    assert "% are 0), churned (" in result.summary and "% no), plan (" in result.summary
    assert result.summary.endswith("Balance is listed for 5 columns.")
    assert "spend" not in str(result.evidence)  # many values and none of them common
    even = pd.DataFrame({"group": list("abc") * 100, "x": np.arange(300.0)})
    assert run("quality.balance", even).summary == (
        "No column has a value that fills half the rows. Balance is listed for 1 column."
    )


@pytest.mark.req("R-01.13", "R-00.23")
def test_balance_hides_values_of_few_rows_and_sums_long_lists() -> None:
    n = 2000
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"city": rng.choice([f"city{i:02d}" for i in range(30)], n)})
    df.loc[:2, "city"] = "Smallville"  # three rows: too few to show
    df.loc[3, "city"] = "Tinytown"
    df["code"] = [f"c{i % 400}" for i in range(n)]  # a category with very many values
    result = run("quality.balance", df, config={"schema": {"code": "categorical"}})
    (city,) = result.evidence["columns"]
    values = [x["value"] for x in city["levels"]]
    assert len(values) == 12 and values[-2:] == ["<other>", "<rare>"]
    assert city["levels"][-2]["n_values"] == 20
    assert city["levels"][-1] == {
        "value": "<rare>",
        "rows": 4,
        "share": pytest.approx(4 / n),
        "n_values": 2,
    }
    assert "20 other values" in city["balance"] and "2 rare values" in city["balance"]
    assert "Smallville" not in str(result.model_dump()) and "Tinytown" not in str(
        result.model_dump()
    )
    assert sum(x["rows"] for x in city["levels"]) == n
    assert result.evidence["many_levels"] == [
        {"name": "code", "n_unique": 400, "top_share": pytest.approx(5 / n)}
    ]


@pytest.mark.req("R-01.13")
def test_balance_uses_the_rows_that_have_a_value() -> None:
    df = pd.DataFrame({"plan": ["a"] * 60 + ["b"] * 20 + [None] * 20, "x": np.arange(100.0)})
    (plan,) = run("quality.balance", df).evidence["columns"]
    assert plan["missing_rate"] == pytest.approx(0.2)
    assert [x["share"] for x in plan["levels"]] == pytest.approx([0.75, 0.25])


@pytest.mark.req("R-01.13")
def test_balance_does_not_count_in_any_score() -> None:
    df = balance_frame()
    for task, options in (
        ("any", {}),
        ("classification", {"target": "churned"}),
        ("regression", {"target": "spend"}),
    ):
        scores = [
            survey(df, task=task, config={"disabled": disabled}, **options).overall.score
            for disabled in ([], ["quality.balance"])
        ]
        assert scores[0] == scores[1], task
    measured = pd.DataFrame(np.random.default_rng(0).normal(size=(200, 3)), columns=list("abc"))
    (skipped,) = survey(measured, config={"enabled": ["quality.balance"]}).results
    assert skipped.severity.value == "skipped"
