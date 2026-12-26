"""Time handling and the ten time series checks (SPEC-05 4.2 to 4.4 and section 7)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest

from surveyor import survey
from surveyor.checks.ts import seasonality_trend
from surveyor.config import SurveyConfig
from surveyor.core.check import CheckResult, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.errors import InputError
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.runner import Runner
from surveyor.core.scoring import Verdict
from surveyor.core.task import TaskSpec, TaskType
from surveyor.profile import infer_schema
from surveyor.report import figures
from surveyor.report.models import Report
from surveyor.testing import synth
from surveyor.testing.asserts import assert_detects
from surveyor.timeseries import stats, timing
from surveyor.timeseries.panel import build_panel, clean, combine
from surveyor.timeseries.timing import (
    acf,
    detect_season,
    from_alias,
    infer_frequency,
    parse_time,
    positions,
)

CHECKS = [
    "ts.baseline_backtest",
    "ts.exogenous_leakage",
    "ts.forecastability",
    "ts.gaps",
    "ts.history",
    "ts.index_integrity",
    "ts.intermittency",
    "ts.outliers",
    "ts.seasonality_trend",
    "ts.structural_breaks",
]
DAY = 86_400 * 10**9


def task(**fields: Any) -> dict[str, Any]:
    return {"type": "forecasting", "target": "y", "time": "time", "horizon": 7, **fields}


def scan(df: pd.DataFrame, config: dict[str, Any] | None = None, **fields: Any) -> Report:
    return survey(df, task=task(**fields), config=config or {})


def results(report: Report) -> dict[str, CheckResult]:
    found = {r.check_id: r for r in report.results}
    for check in CHECKS:
        assert found[check].error is None, (check, found[check].error)
    return found


def one(
    check: str, df: pd.DataFrame, config: dict[str, Any] | None = None, **fields: Any
) -> CheckResult:
    report = scan(df, {"enabled": [check], **(config or {})}, **fields)
    (found,) = [r for r in report.results if r.check_id == check]
    assert found.error is None, found.error
    return found


def context(df: pd.DataFrame, config: dict[str, Any] | None = None, **fields: Any) -> SurveyContext:
    settings = SurveyConfig.model_validate(config or {})
    return SurveyContext(
        data=df,
        task=TaskSpec.model_validate(task(**fields)),
        config=settings,
        schema=infer_schema(df, config=settings),
        rng_for=make_rng_for(settings.seed),
    )


def daily(n: int = 3 * 365, seed: int = 0, **options: Any) -> pd.DataFrame:
    """Three years of days with a week and a year in them."""
    return synth.make_series(n, "D", None, 0.01, 2.0, seed, **options)


def panel_frame(lengths: list[int], season: int = 7, seed: int = 0) -> pd.DataFrame:
    parts = []
    for i, n in enumerate(lengths):
        part = synth.make_series(n, "D", season, 0.0, 1.0, seed + i)
        part.insert(1, "store", f"store-{i:03d}")
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


# ---------------------------------------------------------------- time handling (4.2)


@pytest.mark.parametrize(
    ("freq", "label", "season", "seasons"),
    [
        ("D", "D", 7, (7, 365)),
        ("h", "h", 24, (24, 168)),
        ("min", "min", 60, (60, 1440)),
        ("B", "B", 5, (5,)),
        ("W", "W", 52, (52,)),
        ("MS", "MS", 12, (12,)),
        ("QS", "QS", 4, (4,)),
        ("YS", "YS", 1, (1,)),
    ],
)
@pytest.mark.req("R-05.11", "R-05.12")
def test_frequency_and_season_are_read_from_the_times(
    freq: str, label: str, season: int, seasons: tuple[int, ...]
) -> None:
    times = parse_time(pd.Series(pd.date_range("2021-01-04", periods=200, freq=freq)))
    found = infer_frequency(times.stamp, times.is_step)
    assert (found.label, found.irregular) == (label, False)
    assert found.seasons() == seasons
    assert found.seasons()[0] == season


@pytest.mark.req("R-05.11")
def test_month_ends_and_gaps_do_not_confuse_the_frequency() -> None:
    # The alias for month ends is "M" in pandas 1 and "ME" in pandas 2.2, so no alias here.
    starts = pd.date_range("2020-01-01", periods=60, freq="MS")
    ends = parse_time(pd.Series(starts + pd.offsets.MonthEnd(0)))
    assert infer_frequency(ends.stamp, False).label == "ME"
    days = pd.date_range("2021-01-01", periods=400, freq="D").delete([5, 6, 7, 90, 200, 201])
    holed = parse_time(pd.Series(days))
    assert infer_frequency(holed.stamp, False).label == "D"


@pytest.mark.req("R-05.11")
def test_a_frequency_without_a_calendar_name_is_marked_irregular() -> None:
    stamps = pd.Series(pd.date_range("2021-01-01", periods=100, freq="1500ms"))
    found = infer_frequency(parse_time(stamps).stamp, False)
    assert found.irregular
    assert found.seasons() == ()
    assert found.step == 1_500_000_000
    odd = pd.Series(pd.date_range("2021-01-01", periods=100, freq="37h"))  # odd, and regular
    found = infer_frequency(parse_time(odd).stamp, False)
    assert (found.label, found.irregular, found.seasons()) == ("37h", False, (1,))
    quarter_hours = pd.Series(pd.date_range("2021-01-01", periods=500, freq="15min"))
    found = infer_frequency(parse_time(quarter_hours).stamp, False)
    assert (found.label, found.irregular) == ("15min", False)
    assert found.seasons()[0] == 96  # a day of quarter hours


@pytest.mark.req("R-05.11")
def test_whole_numbers_are_steps_and_old_and_new_names_are_read() -> None:
    steps = parse_time(pd.Series(np.arange(1, 101)))
    assert steps.is_step
    assert steps.valid.all()
    assert infer_frequency(steps.stamp, True).label == "step"
    assert from_alias("ME").label == from_alias("M", False).label == "ME"
    assert from_alias("MS").label == "MS"
    assert from_alias("H").label == from_alias("h").label == "h"
    assert from_alias("step").unit == "step"
    assert from_alias("nonsense") is None
    assert not parse_time(pd.Series(["a", "b", "c"])).valid.any()
    mixed = parse_time(pd.Series(["2021-01-01", "not a date", "2021-01-03"]))
    assert mixed.valid.tolist() == [True, False, True]


@pytest.mark.req("R-05.11")
def test_times_with_a_zone_are_read_as_one_clock() -> None:
    zoned = pd.Series(pd.date_range("2021-03-01", periods=24 * 60, freq="h", tz="Europe/Berlin"))
    times = parse_time(zoned)
    assert infer_frequency(times.stamp, False).label == "h"
    assert (np.diff(times.stamp) == 3600 * 10**9).all()  # the summer time change is no gap


def test_positions_on_the_grid_of_months_and_days() -> None:
    months = parse_time(pd.Series(pd.to_datetime(["2021-01-01", "2021-02-01", "2021-05-01"])))
    first = np.full(3, months.stamp[0])
    at, on_grid = positions(from_alias("MS"), months.stamp, first)
    assert at.tolist() == [0, 1, 4]
    assert on_grid.all()
    days = np.array([0, DAY, DAY + DAY // 2, 3 * DAY], dtype=np.int64)
    at, on_grid = positions(from_alias("D"), days, np.zeros(4, dtype=np.int64))
    assert on_grid.tolist() == [True, True, False, True]
    assert at[[0, 1, 3]].tolist() == [0, 1, 3]


@pytest.mark.req("R-05.12")
def test_the_season_of_a_step_index_is_read_from_the_series() -> None:
    rng = np.random.default_rng(0)
    steps = np.arange(400)
    wave = np.sin(2 * np.pi * steps / 25) + rng.normal(0, 0.3, 400)
    assert detect_season(wave) == 25
    assert detect_season(rng.normal(0, 1, 400)) == 1
    assert acf(wave, 30)[0] == pytest.approx(1.0)
    frame = pd.DataFrame({"time": steps + 1, "y": wave})
    report = scan(frame, {"enabled": ["ts.index_integrity"]})
    assert (report.task.frequency, report.task.season_length) == ("step", 25)
    assert any("season length of 25" in w for w in report.dataset.warnings)


@pytest.mark.req("R-05.11", "R-05.12")
def test_the_report_records_frequency_and_season_and_the_user_can_set_them() -> None:
    frame = daily()
    report = scan(frame)
    assert (report.task.frequency, report.task.season_length) == ("D", 7)
    evidence = results(report)["ts.index_integrity"].evidence
    assert (evidence["frequency"], evidence["season_length"]) == ("D", 7)
    assert evidence["season_length_from"] == "frequency"
    by_config = scan(frame, {"timeseries": {"season_length": 30}})
    assert by_config.task.season_length == 30
    assert results(by_config)["ts.index_integrity"].evidence["season_length_from"] == "config"
    by_task = scan(frame, frequency="D", season_length=14)
    assert by_task.task.season_length == 14
    assert Report.model_validate_json(report.model_dump_json()).task.season_length == 7


@pytest.mark.req("R-05.10")
def test_forecasting_needs_a_target_a_time_and_a_horizon() -> None:
    frame = daily(200)
    for missing in ("target", "time", "horizon"):
        fields = task()
        del fields[missing]
        with pytest.raises(InputError, match=f"needs a {missing}"):
            survey(frame, task=fields)
    words = frame.assign(y=["high" if v > 100 else "low" for v in frame["y"]])
    with pytest.raises(InputError, match="number"):
        survey(words, task=task())
    assert scan(frame).task.type is TaskType.FORECASTING


# ---------------------------------------------------------------- the checks (4.3)


@pytest.mark.req("R-05.13")
def test_registered_checks() -> None:
    registry = get_registry()
    found = {c.id: c for c in registry if c.id.startswith("ts.")}
    assert sorted(found) == CHECKS
    for check in found.values():
        assert check.category == "temporal"
        assert check.applies_to == frozenset({TaskType.FORECASTING})
        assert check.requires == frozenset({"target", "time"})
        assert check.investigate
    assert {c.id for c in found.values() if c.blocking} == {
        "ts.index_integrity",
        "ts.exogenous_leakage",
    }


@pytest.mark.req("R-05.13")
@pytest.mark.parametrize("seed", [0, 1])
def test_a_clean_daily_series_raises_no_alarm(seed: int) -> None:
    report = scan(daily(seed=seed))
    found = results(report)
    assert not [r.check_id for r in found.values() if r.severity is Severity.FAIL]
    assert found["ts.history"].score is not None
    assert found["ts.history"].score >= 0.8
    assert (report.task.frequency, report.task.season_length) == ("D", 7)
    assert found["ts.exogenous_leakage"].severity is Severity.SKIPPED
    assert found["ts.intermittency"].severity is Severity.INFO
    assert report.overall.verdict is Verdict.GO
    assert set(report.category_scores) >= {"quality", "temporal"}


@pytest.mark.req("R-05.13")
def test_missing_periods_are_found() -> None:
    clean_frame = daily()
    holed = synth.with_ts_gaps(clean_frame, 0.2)
    assert_detects("ts.gaps", clean_frame, holed, task=TaskSpec.model_validate(task()))
    found = one("ts.gaps", holed)
    assert found.evidence["missing_period_share"] == pytest.approx(0.2, abs=0.005)
    assert found.evidence["n_gaps"] > 100
    assert len(found.evidence["gap_table"]) == 10
    longest = found.evidence["gap_table"][0]
    assert longest["periods"] == found.evidence["longest_gap_periods"]
    assert pd.Timestamp(longest["start"]) <= pd.Timestamp(longest["end"])


@pytest.mark.req("R-05.13")
def test_one_long_gap_counts_even_when_few_periods_are_missing() -> None:
    frame = daily()
    cut = frame.drop(index=range(500, 514)).reset_index(drop=True)  # two weeks of 1,095 days
    found = one("ts.gaps", cut)
    assert found.evidence["missing_period_share"] < 0.02
    assert found.evidence["longest_gap_periods"] == 14
    assert found.score == pytest.approx(0.0)
    blank = frame.copy()
    blank.loc[500:513, "y"] = np.nan  # a row without a target is a missing period too
    assert one("ts.gaps", blank).evidence["longest_gap_periods"] == 14


@pytest.mark.req("R-05.13")
def test_a_short_history_is_flagged() -> None:
    short = synth.make_series(40, "D", 7, 0.0, 1.0)
    found = one("ts.history", short, horizon=14)
    assert found.score == pytest.approx(0.20)  # capped: no forecast can be tested
    assert "No forecast can be tested" in found.summary
    assert found.evidence["n_obs"] == 40
    assert found.evidence["min_train"] == 42  # max(2 x 7, 3 x 14, 30)
    assert found.evidence["backtest_folds"] == 0
    assert found.evidence["complete_seasons"] == pytest.approx(40 / 7)
    assert one("ts.baseline_backtest", short, horizon=14).severity is Severity.SKIPPED


@pytest.mark.req("R-05.13")
def test_history_without_a_season_drops_the_seasons_term() -> None:
    yearly = synth.make_series(60, "YS", 1, 0.5, 1.0)
    found = one("ts.history", yearly, horizon=2)
    # 60 years: 15 test forecasts and 30 times the horizon. Seasons can't be counted.
    assert found.score == pytest.approx(1.0)
    assert "seasons of" not in found.summary


@pytest.mark.req("R-05.13")
def test_noise_is_not_forecastable_and_a_wave_is() -> None:
    noise = synth.make_series(1000, "D", 1, 0.0, 1.0)
    wave = synth.make_series(1000, "D", 7, 0.0, 0.5)
    low, high = one("ts.forecastability", noise), one("ts.forecastability", wave)
    assert low.score is not None
    assert high.score is not None
    assert low.score <= 0.3
    assert high.score >= 0.8
    assert low.evidence["spectral_entropy"] > 0.95
    assert low.evidence["ljung_box_p"] > 0.01
    assert high.evidence["ljung_box_p"] < 0.001
    assert high.evidence["acf_lag_m"] > 0.9
    assert "close to noise" in low.summary
    assert high.evidence["_figures"][0]["kind"] == "bar"


def test_spectral_entropy_and_ljung_box_agree_with_what_is_known() -> None:
    pytest.importorskip("statsmodels")
    rng = np.random.default_rng(0)
    noise = rng.normal(size=4000)
    assert stats.spectral_entropy(noise) > 0.97
    assert stats.spectral_entropy(np.sin(np.arange(4000) / 5.0)) < 0.2
    assert np.isnan(stats.spectral_entropy(np.ones(100)))
    from statsmodels.stats.diagnostic import acorr_ljungbox

    theirs = acorr_ljungbox(noise, lags=[10])
    q, p = stats.ljung_box(noise, 10)
    assert q == pytest.approx(float(theirs["lb_stat"].iloc[0]), rel=1e-6)
    assert p == pytest.approx(float(theirs["lb_pvalue"].iloc[0]), rel=1e-6)


@pytest.mark.req("R-05.13")
def test_a_random_walk_is_told_to_difference() -> None:
    pytest.importorskip("statsmodels")
    rng = np.random.default_rng(0)
    walk = synth.make_series(1000, "D", 1).assign(y=rng.normal(size=1000).cumsum())
    found = one("ts.seasonality_trend", walk)
    assert found.severity is Severity.INFO
    assert found.score is None
    assert found.evidence["stationarity"] == "difference"
    assert found.evidence["suggested_differences"] == 1
    assert any("Difference the series once" in r for r in found.recommendations)
    steady = one("ts.seasonality_trend", synth.make_series(1000, "D", 1, 0.0, 1.0))
    assert steady.evidence["stationarity"] == "stationary"
    assert steady.evidence["suggested_differences"] == 0


@pytest.mark.req("R-05.13")
def test_season_and_trend_strength() -> None:
    pytest.importorskip("statsmodels")
    seasonal = one("ts.seasonality_trend", synth.make_series(600, "D", 7, 0.0, 1.0))
    assert seasonal.evidence["seasonal_strength"] > 0.9
    assert seasonal.evidence["trend_strength"] < 0.4
    assert any("seasonal part" in r for r in seasonal.recommendations)
    rising = one("ts.seasonality_trend", synth.make_series(600, "D", 1, 0.5, 1.0), frequency="D")
    assert "trend_strength" not in rising.evidence or rising.evidence["trend_strength"] > 0.9


@pytest.mark.req("R-05.13")
def test_checks_that_need_statsmodels_say_how_to_install_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seasonality_trend, "has_statsmodels", lambda: False)
    found = one("ts.seasonality_trend", daily(200))
    assert found.severity is Severity.SKIPPED
    assert "pip install statsmodels" in (found.skipped_reason or "")
    # The other checks have their own arithmetic and run without it.
    monkeypatch.setattr(stats, "has_statsmodels", lambda: False)
    breaks = one("ts.structural_breaks", synth.with_breaks(synth.make_series(200, "MS", 12)))
    assert breaks.evidence["season_removed_by"] == "classical"
    assert breaks.evidence["n_breaks"] >= 1


@pytest.mark.req("R-05.13")
def test_simple_forecasts_are_tested_on_the_past() -> None:
    found = one("ts.baseline_backtest", daily())
    assert found.confidence == 0.75
    assert found.evidence["best_baseline"] == "seasonal_naive"
    assert set(found.evidence["models"]) == {"naive", "seasonal_naive", "drift"}
    assert found.evidence["n_folds"] == 5
    assert 0.6 < found.evidence["best_mase"] < 1.2
    trend = one("ts.baseline_backtest", synth.make_series(120, "YS", 1, 2.0, 0.5), horizon=3)
    assert set(trend.evidence["models"]) == {"naive", "drift"}  # no season, no seasonal naive
    assert trend.evidence["best_baseline"] == "drift"


def test_the_backtest_by_hand() -> None:
    y = np.arange(1.0, 41.0)  # rises by 1 at every step
    out = stats.backtest(y, m=1, horizon=4, folds=2)
    # Drift follows the line exactly. Naive is off by 1, 2, 3 and 4: 2.5 on average, and the
    # one-step error inside the history is 1.
    assert out["drift"]["mase"] == pytest.approx(0.0, abs=1e-12)
    assert out["naive"]["mase"] == pytest.approx(2.5)
    assert out["naive"]["mase_std"] == pytest.approx(0.0, abs=1e-12)
    wave = np.tile([1.0, 5.0, 3.0, 9.0], 12)
    assert stats.backtest(wave, m=4, horizon=4, folds=3)["seasonal_naive"]["mase"] == 0.0
    assert stats.min_train(7, 14) == 42
    assert stats.possible_folds(100, 7, 14) == 4


@pytest.mark.req("R-05.13")
def test_sporadic_demand_is_classed_and_scored() -> None:
    rng = np.random.default_rng(0)
    counts = synth.make_series(500, "D", 1).assign(y=rng.poisson(0.2, 500).astype(float))
    found = one("ts.intermittency", counts)
    assert found.evidence["class"] in {"intermittent", "lumpy"}
    assert found.evidence["zero_share"] > 0.7
    assert found.score is not None
    assert found.score < 0.3
    assert any("Croston" in r for r in found.recommendations)
    assert one("ts.intermittency", daily(300)).severity is Severity.INFO
    below_zero = synth.make_series(300, "D", 1, 0.0, 1.0, level=0.0)
    assert one("ts.intermittency", below_zero).severity is Severity.SKIPPED


def test_demand_classes_by_hand() -> None:
    often_even = stats.demand_class(np.array([5.0, 5, 5, 5, 0, 5, 5, 5, 5, 5]))
    assert often_even["class"] == "smooth"
    assert often_even["adi"] == pytest.approx(10 / 9)
    rare_even = stats.demand_class(np.array([5.0, 0, 0, 5, 0, 0, 5, 0, 0, 5]))
    assert (rare_even["class"], rare_even["adi"], rare_even["cv2"]) == ("intermittent", 2.5, 0.0)
    assert stats.demand_class(np.array([1.0, 30, 2, 40, 1, 50]))["class"] == "erratic"
    assert stats.demand_class(np.array([1.0, 0, 0, 30, 0, 0, 2, 0, 0, 60]))["class"] == "lumpy"
    assert stats.demand_class(np.zeros(5))["class"] == "no_demand"


@pytest.mark.req("R-05.13")
def test_a_recent_change_of_level_is_found() -> None:
    hits = 0
    for seed in range(5):
        frame = synth.with_breaks(synth.make_series(200, "MS", 12, 0.0, 1.0, seed), 0.9, seed)
        found = one("ts.structural_breaks", frame, horizon=3)
        assert found.score is not None
        assert found.score <= 0.5
        true = frame["time"].iloc[180]
        months = [
            abs((pd.Period(d, "M") - pd.Period(true, "M")).n) for d in found.evidence["break_dates"]
        ]
        hits += min(months) <= 10  # 5% of 200 months
        assert found.evidence["last_regime_share"] == pytest.approx(0.1, abs=0.05)
    assert hits >= 4
    calm = one("ts.structural_breaks", synth.make_series(200, "MS", 12), horizon=3)
    assert (calm.evidence["n_breaks"], calm.score) == (0, 1.0)


@pytest.mark.req("R-05.13")
def test_a_steady_trend_is_not_a_change_of_level() -> None:
    quiet = 0
    for seed in range(5):
        rising = synth.make_series(120, "MS", 12, 0.3, 1.0, seed)
        quiet += one("ts.structural_breaks", rising, horizon=3).evidence["n_breaks"] == 0
        jumped = one("ts.structural_breaks", synth.with_breaks(rising, 0.9, seed), horizon=3)
        assert jumped.evidence["n_breaks"] >= 1
        assert jumped.score is not None
        assert jumped.score <= 0.5
    assert quiet >= 4


def test_breaks_by_hand_and_without_false_alarms() -> None:
    rng = np.random.default_rng(0)
    flat = np.concatenate([np.zeros(60), np.full(40, 10.0)]) + rng.normal(0, 1, 100)
    assert stats.mean_breaks(flat, 10) == [60]
    assert stats.noise_variance(flat) == pytest.approx(1.0, rel=0.5)  # the jump does not move it
    alarms = sum(bool(stats.mean_breaks(rng.normal(0, 1, 400), 10)) for _ in range(100))
    assert alarms <= 5
    assert stats.steady_slope(np.arange(100) * 0.5 + rng.normal(0, 0.1, 100), 50) == (
        pytest.approx(0.5, abs=0.01)
    )


@pytest.mark.req("R-05.13")
def test_a_column_that_holds_the_target_blocks_and_a_lag_does_not() -> None:
    frame = daily()
    y = frame["y"].to_numpy()
    rng = np.random.default_rng(0)
    wide = frame.assign(
        copy=y, lagged=np.roll(y, 1), future=np.roll(y, -1), noise=rng.normal(size=len(y))
    ).iloc[1:-1]
    report = scan(wide)
    found = results(report)["ts.exogenous_leakage"]
    assert (found.severity, found.blocking, found.score) == (Severity.FAIL, True, 0.0)
    assert report.overall.verdict is Verdict.NO_GO
    assert report.overall.blocking_failures == ["ts.exogenous_leakage"]
    flags = {row["feature"]: row["flag"] for row in found.evidence["columns"]}
    assert flags == {
        "copy": "leak",
        "future": "ahead_of_target",
        "lagged": "lag_of_target",
        "noise": None,
    }
    assert "copy" in found.summary

    lag_only = one("ts.exogenous_leakage", wide[["time", "y", "lagged", "noise"]])
    assert (lag_only.severity, lag_only.score) == (Severity.PASS, 1.0)
    ahead = one("ts.exogenous_leakage", wide[["time", "y", "future"]])
    assert ahead.severity is not Severity.PASS
    assert not ahead.blocking
    assert ahead.score == pytest.approx(2 / 3)
    assert ahead.evidence["columns"][0]["peak_lag"] == 1


@pytest.mark.req("R-05.13")
def test_columns_known_in_advance_are_named_by_the_user() -> None:
    frame = synth.make_series(600, "D", 7, 0.5, 1.0)
    frame["day_number"] = np.arange(600.0)  # follows the trend, as a calendar column does
    found = one("ts.exogenous_leakage", frame)
    assert found.evidence["columns"][0]["flag"] == "tracks_level"
    assert not found.blocking
    assert any("known_future" in r for r in found.recommendations)
    named = one("ts.exogenous_leakage", frame, {"timeseries": {"known_future": ["day_number"]}})
    assert named.evidence["columns"][0]["flag"] == "known_future"
    assert named.score == 1.0
    assert named.evidence["n_not_declared_known"] == 0


def test_lag_profiles_by_hand() -> None:
    rng = np.random.default_rng(0)
    y = rng.normal(size=300).cumsum()
    assert stats.peak_lag(stats.lag_profile(y, y, 5)) == (0, pytest.approx(1.0))
    lag, r = stats.peak_lag(stats.lag_profile(np.roll(y, 2), y, 5))  # x repeats y two steps on
    assert (lag, round(r, 2)) == (-2, 1.0)
    lag, _ = stats.peak_lag(stats.lag_profile(np.roll(y, -3), y, 5))  # x shows y three ahead
    assert lag == 3
    assert stats.peak_lag(stats.lag_profile(np.ones(300), y, 5)) == (0, 0.0)


@pytest.mark.req("R-05.13")
def test_repeated_times_lower_the_index_score() -> None:
    frame = synth.make_series(500, "D", 7)
    doubled = pd.concat([frame, frame.sample(50, random_state=0)], ignore_index=True)
    found = one("ts.index_integrity", doubled)
    assert found.score is not None
    assert found.score <= 0.5
    assert found.evidence["n_duplicate_rows"] == 100
    assert not found.blocking
    assert one("ts.index_integrity", frame).score == 1.0
    # Later checks use the mean of the rows that share a time.
    panel = build_panel(context(doubled))
    assert len(panel.series[0].y) == 500


@pytest.mark.req("R-05.13")
def test_uneven_steps_lower_the_index_score() -> None:
    frame = synth.make_series(400, "D", 7)
    shifted = frame.copy()
    rng = np.random.default_rng(0)
    late = rng.choice(400, 80, replace=False)
    shifted.loc[late, "time"] += pd.Timedelta(hours=7)
    found = one("ts.index_integrity", shifted)
    assert found.evidence["irregular_rate"] > 0.2
    assert found.score is not None
    assert found.score <= 0.5
    holed = one("ts.index_integrity", synth.with_ts_gaps(frame, 0.2))
    assert holed.evidence["irregular_rate"] == 0.0  # a whole number of steps is a gap


@pytest.mark.req("R-05.13")
def test_too_few_times_block() -> None:
    frame = synth.make_series(8, "D", 1)
    ctx = context(frame, {"enabled": CHECKS})
    found = {r.check_id: r for r in Runner(get_registry()).run(ctx).results}
    index = found["ts.index_integrity"]
    assert (index.severity, index.blocking, index.score) == (Severity.FAIL, True, 0.0)
    assert "too few" in index.summary
    others = [r for r in found.values() if r.check_id != "ts.index_integrity"]
    assert {r.severity for r in others} == {Severity.SKIPPED}


@pytest.mark.req("R-05.13")
def test_clocks_that_change_for_summer_time_are_suspected() -> None:
    local = pd.date_range("2021-01-01", "2023-12-31 23:00", freq="h", tz="Europe/Berlin")
    naive = pd.Series(local.tz_localize(None))  # what a table without a zone holds
    frame = pd.DataFrame({"time": naive, "y": np.sin(np.arange(len(naive)) / 4.0)})
    found = one("ts.index_integrity", frame, horizon=24)
    assert found.evidence["dst_suspect"] is True
    assert any("UTC" in r for r in found.recommendations)
    assert one("ts.index_integrity", daily(200)).evidence["dst_suspect"] is False


# ---------------------------------------------------------------- panels (4.4)


@pytest.mark.req("R-05.10", "R-05.14")
def test_a_panel_with_short_series() -> None:
    frame = panel_frame([20] * 10 + [400] * 40)
    report = scan(frame, groups=["store"])
    found = results(report)
    history = found["ts.history"]
    assert history.evidence["n_series"] == 50
    assert history.evidence["cold_start_share"] == pytest.approx(0.2)
    spread = history.evidence["score_distribution"]
    assert spread["median"] == 1.0
    assert spread["p10"] < 0.5
    assert history.score == pytest.approx(combine([spread["p10"]] * 10 + [1.0] * 40))
    assert history.score < 0.8  # the weak tail pulls it down
    assert len(history.evidence["worst_series"]) == 10
    assert all(row["n_obs"] == 20 for row in history.evidence["worst_series"])
    all_long = scan(panel_frame([400] * 50), groups=["store"])
    assert results(all_long)["ts.history"].score == 1.0
    assert (report.task.frequency, report.task.season_length) == ("D", 7)


@pytest.mark.req("R-05.14")
def test_series_ids_are_shown_as_codes_unless_the_user_asks() -> None:
    frame = panel_frame([20] * 5 + [200] * 15)
    hidden = one("ts.history", frame, groups=["store"])
    assert hidden.evidence["series_named_by"] == "code"
    text = hidden.model_dump_json()
    assert "store-0" not in text
    assert all(len(row["series"]) == 8 for row in hidden.evidence["worst_series"])
    shown = one("ts.history", frame, {"privacy": {"show_series_ids": True}}, groups=["store"])
    assert {row["series"] for row in shown.evidence["worst_series"]} >= {"store-000"}


@pytest.mark.req("R-05.14")
def test_many_series_are_checked_on_the_longest_and_a_random_part() -> None:
    lengths = [300] * 10 + [60] * 50
    frame = panel_frame(lengths)
    ctx = context(frame, {"timeseries": {"max_series": 20}}, groups=["store"])
    panel = build_panel(ctx)
    assert len(panel.series) == 60
    assert len(panel.chosen) == 20
    picked = [panel.series[i] for i in panel.chosen]
    assert sum(s.n_obs == 300 for s in picked) == 10  # the ten longest are all in
    again = build_panel(context(frame, {"timeseries": {"max_series": 20}}, groups=["store"]))
    assert again.chosen == panel.chosen  # the random part is seeded
    found = one("ts.history", frame, {"timeseries": {"max_series": 20}}, groups=["store"])
    assert found.evidence["series_sampled"] is True
    assert found.evidence["n_series_checked"] == 20
    assert found.evidence["cold_start_share"] == 0.0  # counted over all 60 series


@pytest.mark.req("R-05.14")
def test_every_check_runs_on_a_panel() -> None:
    pytest.importorskip("statsmodels")
    frame = panel_frame([150] * 12)
    frame["price"] = np.random.default_rng(0).normal(10, 1, len(frame))
    found = results(scan(frame, groups=["store"]))
    ran = {found[check].severity for check in CHECKS}
    assert ran <= {Severity.PASS, Severity.WARN, Severity.INFO}
    assert found["ts.forecastability"].evidence["n_series_scored"] == 12
    assert found["ts.seasonality_trend"].evidence["n_series_described"] == 12
    assert found["ts.exogenous_leakage"].evidence["n_columns_tested"] == 1


def test_gaps_are_filled_only_when_short() -> None:
    grid = np.array([1.0, np.nan, 3.0, 4.0, np.nan, np.nan, np.nan, 8.0, 9.0, 10.0, 11.0])
    stretch = clean(grid, max_gap=1)
    assert stretch.y.tolist() == [1.0, 2.0, 3.0, 4.0]  # the gap of one is filled, of three not
    assert (stretch.start, stretch.n_filled, stretch.n_left_out) == (0, 1, 4)
    longer = clean(np.append(grid, 12.0), max_gap=1)
    assert (longer.start, len(longer.y)) == (7, 5)  # the longest part wins
    filled = clean(grid, max_gap=3)
    assert filled.y.tolist() == [float(v) for v in range(1, 12)]
    assert filled.n_filled == 4
    assert clean(grid, max_gap=3, last=3).y.tolist() == [9.0, 10.0, 11.0]
    assert combine([1.0, 1.0, 1.0, 1.0, 0.0]) == pytest.approx(0.5 * 1.0 + 0.5 * 0.4)


# ---------------------------------------------------------------- other checks on a series


def test_a_series_that_repeats_values_has_no_duplicate_rows() -> None:
    frame = synth.make_series(400, "D", 7).assign(y=lambda d: d["y"].round(-1))
    report = scan(frame, {"enabled": ["quality.duplicates", "quality.size"]})
    found = {r.check_id: r for r in report.results}
    assert found["quality.duplicates"].score == 1.0
    assert found["quality.duplicates"].evidence["n_hidden"] == 0
    assert found["quality.size"].severity is Severity.INFO


@pytest.mark.slow
def test_a_long_series_and_a_wide_panel_are_quick() -> None:
    import time

    long = synth.make_series(200_000, "min", None, 0.0, 1.0)
    start = time.perf_counter()
    results(scan(long, horizon=60))
    assert time.perf_counter() - start < 60
    wide = panel_frame([200] * 500)
    start = time.perf_counter()
    results(scan(wide, groups=["store"]))
    assert time.perf_counter() - start < 60


@pytest.mark.req("R-05.13")
def test_the_advice_carries_good_forecasting_practice() -> None:
    """A report on a series tells the reader how to test a model, whatever the scores are."""
    pytest.importorskip("statsmodels")
    frame = daily()
    frame["price"] = np.random.default_rng(0).normal(10, 1, len(frame))
    found = results(scan(frame))
    backtest = " ".join(found["ts.baseline_backtest"].recommendations)
    for practice in ("Never split the rows at random", "MASE", "average", "range", "tune"):
        assert practice in backtest
    assert found["ts.baseline_backtest"].recommendations[0].startswith("Use the ")
    leak = " ".join(found["ts.exogenous_leakage"].recommendations)
    assert "at least 7 steps back" in leak and "Calendar" in leak
    short = one("ts.history", synth.make_series(40, "D", season=7), horizon=14)
    assert any("exponential smoothing" in r for r in short.recommendations)
    noise = one("ts.forecastability", synth.make_series(600, "D", season=1, noise=1.0))
    assert any("range" in r for r in noise.recommendations)
    hourly = one("ts.seasonality_trend", synth.make_series(24 * 60, "h", noise=0.5), horizon=24)
    assert any("more than one season" in r for r in hourly.recommendations)
    pooled = one("ts.history", panel_frame([150] * 6), groups=["store"])
    assert any("one model trained on all" in r for r in pooled.recommendations)


# ---------------------------------------------------------------- unusual values and figures


def test_noise_has_no_unusual_values_and_planted_spikes_are_all_found() -> None:
    clean = synth.make_series(730, "D", season=7, noise=2.0, seed=3)
    assert len(stats.unusual_values(clean["y"].to_numpy(), 7)["positions"]) <= 3
    for n in (3, 15, 60):
        spiked = synth.with_spikes(clean, n, size=10.0, seed=n)
        planted = set(np.flatnonzero(spiked["y"].to_numpy() != clean["y"].to_numpy()))
        marked = set(stats.unusual_values(spiked["y"].to_numpy(), 7)["positions"].tolist())
        assert planted <= marked
        assert len(marked) <= n + 3


@pytest.mark.parametrize("kind", ["walk", "trend", "smooth"])
def test_wandering_and_rising_series_are_not_read_as_unusual(kind: str) -> None:
    rng = np.random.default_rng(5)
    noise = rng.standard_normal(2000)
    y = {
        "walk": noise.cumsum(),
        "trend": 0.5 * np.arange(2000) + noise,
        "smooth": np.convolve(noise, np.ones(5) / 5, mode="same"),
    }[kind]
    assert len(stats.unusual_values(y, 1)["positions"]) <= 4


def test_the_outlier_score_falls_as_spikes_are_added() -> None:
    clean = synth.make_series(730, "D", season=7, noise=2.0, seed=1)
    scores = []
    for n in (0, 8, 20, 60):
        found = one("ts.outliers", synth.with_spikes(clean, n, size=10.0, seed=2), horizon=14)
        assert found.score is not None
        scores.append(found.score)
        assert abs(found.evidence["n_outliers"] - n) <= 3
    assert scores == sorted(scores, reverse=True)
    assert scores[0] >= 0.95
    assert scores[-1] <= 0.1


def test_a_recent_spike_and_its_direction_are_reported() -> None:
    frame = synth.make_series(400, "D", season=7, noise=1.0, seed=4)
    frame.loc[len(frame) - 3, "y"] += 80.0
    found = one("ts.outliers", frame, horizon=14)
    assert found.evidence["recent_outliers"] >= 1
    assert found.evidence["n_above"] >= 1
    assert found.evidence["largest_outlier_dates"][-1] == f"{frame['time'].iloc[-3]:%Y-%m-%d}"
    assert any("most recent" in line for line in found.recommendations)
    assert found.evidence["_figures"][0]["kind"] == "scatter"


def test_a_short_or_flat_series_skips_the_outlier_check() -> None:
    flat = synth.make_series(200, "D", season=1).assign(y=5.0)
    assert one("ts.outliers", flat).severity is Severity.SKIPPED


def test_partial_autocorrelation_of_a_series_that_follows_its_last_value() -> None:
    rng = np.random.default_rng(0)
    y = np.zeros(20_000)
    for i in range(1, len(y)):
        y[i] = 0.7 * y[i - 1] + rng.standard_normal()
    found = timing.pacf(y, 10)
    assert found[0] == 1.0
    assert found[1] == pytest.approx(0.7, abs=0.03)
    assert np.abs(found[2:]).max() < 0.04
    assert not timing.pacf(np.ones(50), 5).any()
    statsmodels = pytest.importorskip("statsmodels.tsa.stattools")
    theirs = statsmodels.pacf(y, nlags=10, method="ldbiased")
    assert found == pytest.approx(theirs, abs=1e-6)


def test_one_series_is_drawn_with_trend_season_and_both_correlation_charts() -> None:
    pytest.importorskip("statsmodels")
    frame = synth.make_series(730, "D", season=7, noise=2.0, seed=1)
    drawn = one("ts.seasonality_trend", frame).evidence["_figures"]
    assert [f["kind"] for f in drawn] == ["line", "line", "line"]
    assert [s["name"] for s in drawn[0]["data"]["series"]] == ["Series", "Trend"]
    assert len(drawn[1]["data"]["series"][0]["y"]) == 7
    assert all(len(s["x"]) <= 400 for f in drawn for s in f["data"]["series"])
    bars = one("ts.forecastability", frame).evidence["_figures"]
    assert [f["data"]["y_label"] for f in bars] == ["Autocorrelation", "Partial autocorrelation"]
    for figure in [*drawn, *bars]:
        assert figures.to_table(figure) is not None
        if figures.has_matplotlib():
            assert figures.to_svg(figure) is not None


def test_the_values_of_a_series_are_not_drawn_when_the_settings_forbid_it() -> None:
    pytest.importorskip("statsmodels")
    frame = synth.with_spikes(synth.make_series(400, "D", season=7, seed=2), 10, seed=1)
    for check in ("ts.seasonality_trend", "ts.outliers"):
        found = one(check, frame, {"privacy": {"show_series_values": False}})
        assert "_figures" not in found.evidence


def test_a_series_that_can_not_be_tested_is_never_go() -> None:
    short = synth.make_series(40, "D", 7, 0.0, 1.0)
    report = scan(short, horizon=14)
    assert report.overall.verdict.value != "GO"
    testable = synth.make_series(120, "D", 7, 0.0, 1.0)
    found = one("ts.history", testable, horizon=14)
    assert found.evidence["backtest_folds"] >= 1
    assert found.score is not None and found.score > 0.20  # the cap is for zero folds only


def _walk_frame(steps: Any, n: int = 730) -> pd.DataFrame:
    return synth.make_series(n, "D", 1).assign(y=100.0 + np.asarray(steps).cumsum())


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_a_random_walk_is_scored_on_its_changes(seed: int) -> None:
    steps = np.random.default_rng(seed).normal(size=730)
    found = one("ts.forecastability", _walk_frame(steps))
    assert found.evidence["walk_like"] is True
    assert found.evidence["variance_ratio"] == pytest.approx(1.0, abs=0.25)
    assert found.evidence["spectral_entropy"] < 0.6  # the values look orderly
    assert found.evidence["entropy_scored"] > 0.9  # the changes are noise
    assert found.score is not None and found.score <= 0.2
    assert "random walk" in found.summary
    assert any("naive forecast" in line for line in found.recommendations)


def test_a_random_walk_is_never_go() -> None:
    steps = np.random.default_rng(0).normal(size=1000)
    assert scan(_walk_frame(steps, 1000)).overall.verdict.value != "GO"


def test_a_drift_is_credited_to_a_walk() -> None:
    steps = np.random.default_rng(5).normal(size=730)
    plain = one("ts.forecastability", _walk_frame(steps))
    drifting = one("ts.forecastability", _walk_frame(steps + 1.0))
    assert drifting.evidence["walk_like"] is True
    assert drifting.evidence["drift_share"] > 0.8
    assert plain.evidence["drift_share"] < 0.1
    assert drifting.score is not None and plain.score is not None
    assert drifting.score > plain.score + 0.5
    assert "drift" in drifting.summary


@pytest.mark.parametrize("kind", ["line", "season", "season_and_line", "noise"])
def test_noise_around_a_steady_path_is_not_a_walk(kind: str) -> None:
    rng = np.random.default_rng(7)
    t = np.arange(730)
    noise = rng.normal(size=730)
    season = 5 * np.sin(2 * np.pi * t / 7)
    y = {
        "line": 0.05 * t + noise,
        "season": season + noise,
        "season_and_line": season + 0.05 * t + noise,
        "noise": noise,
    }[kind]
    m = 1 if kind in ("line", "noise") else 7
    found = one("ts.forecastability", synth.make_series(730, "D", m).assign(y=y))
    assert found.evidence["walk_like"] is False
    assert found.evidence["variance_ratio"] < 0.5
    assert found.evidence["entropy_scored"] == found.evidence["spectral_entropy"]
    assert (found.score == 0.0) is (kind == "noise")


def test_a_walk_with_a_season_keeps_the_credit_for_its_season() -> None:
    rng = np.random.default_rng(3)
    t = np.arange(730)
    y = 5 * np.sin(2 * np.pi * t / 7) + rng.normal(size=730).cumsum()
    found = one("ts.forecastability", synth.make_series(730, "D", 7).assign(y=y))
    assert found.score is not None and found.score >= 0.8


def test_the_walk_reading_by_hand() -> None:
    # Steps of +1 and -1 in turn: the series returns after two steps, so the change over two
    # steps is always 0 and the ratio is 0.
    z = np.cumsum(np.tile([1.0, -1.0], 50))
    back = stats.walk_reading(z, 1, 2)
    assert back["variance_ratio"] == pytest.approx(0.0, abs=1e-3)  # 99 steps: mean not quite 0
    assert back["walk_like"] is False
    flat = stats.walk_reading(np.full(100, 3.0), 1, 7)
    assert flat["variance_ratio"] is None and flat["walk_like"] is False
    short = stats.walk_reading(np.arange(10.0), 1, 7)
    assert short["variance_ratio"] is None
