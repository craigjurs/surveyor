"""The coverage space and the seven coverage checks (SPEC-03 section 7)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy.stats import qmc

from surveyor import survey
from surveyor.config import SurveyConfig
from surveyor.core.check import CheckResult
from surveyor.core.context import SurveyContext
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.task import TaskSpec
from surveyor.coverage import geometry
from surveyor.coverage.space import Scaler, build_space
from surveyor.profile import infer_schema
from surveyor.testing import synth
from surveyor.testing.asserts import assert_monotone, assert_no_false_alarm, ladder_correlation

CHECKS = [
    "coverage.categorical",
    "coverage.density",
    "coverage.discrepancy",
    "coverage.holes",
    "coverage.pairwise",
    "coverage.reference",
    "coverage.stratified",
]
AS_SPECIFIED = {
    "envelope_quantile": 0.01,
    "counted_levels": 0,
    "max_missing_rate": 1.0,
    "max_mode_share": 1.0,
    "log_long_tails": False,
    "grid_floor": False,
    "count_unseen_levels": False,
}
"""The settings that give SPEC-03 1.0.0 as written. The defaults follow proposals 0021 to 0024."""

NUMERIC_CHECKS = ["coverage.density", "coverage.discrepancy", "coverage.holes", "coverage.pairwise"]


def gaussian(n: int = 3000, d: int = 2, seed: int = 1) -> pd.DataFrame:
    """Independent standard normal columns ``x0, x1, ...``."""
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.standard_normal((n, d)), columns=[f"x{i}" for i in range(d)])


def run(check: str, df: pd.DataFrame, **options: Any) -> CheckResult:
    config = {"enabled": [check], **options.pop("config", {})}
    (result,) = survey(df, config=config, **options).results
    assert result.error is None, result.error
    return result


def context(df: pd.DataFrame, **coverage: Any) -> SurveyContext:
    config = SurveyConfig.model_validate({"coverage": coverage})
    return SurveyContext(
        data=df,
        task=TaskSpec(),
        config=config,
        schema=infer_schema(df, config=config),
        rng_for=make_rng_for(config.seed),
    )


# The shared tools


@pytest.mark.req("R-03.4")
def test_registered_checks() -> None:
    found = [c for c in get_registry() if c.category == "coverage" and "text" not in c.requires]
    assert [c.id for c in found] == CHECKS
    assert not any(c.blocking for c in found)
    tasks = {"classification", "regression", "clustering", "representation", "any"}
    assert all({t.value for t in c.applies_to} == tasks for c in found)
    assert all(c.investigate for c in found)


@pytest.mark.req("R-03.1")
def test_scaling_goes_there_and_back() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(50.0, 10.0, size=(2000, 3))
    scaler = Scaler.fit(x)
    u = scaler.scale(x)
    assert u.min() == 0.0 and u.max() == 1.0
    inside = ((x >= scaler.lo) & (x <= scaler.hi)).all(axis=1)
    assert 0.96 < inside.mean() < 1.0
    np.testing.assert_allclose(scaler.unscale(u[inside]), x[inside])
    # A value beyond the clip limits lands on the limit.
    np.testing.assert_allclose(scaler.unscale(u[~inside]).max(axis=0), scaler.hi)


@pytest.mark.req("R-03.1")
def test_the_space_is_built_once_and_keeps_all_columns_up_to_eight() -> None:
    df = gaussian(500, d=8)
    ctx = context(df)
    space = build_space(ctx)
    assert space is not None and build_space(ctx) is space
    assert space.d == 8 and not space.pca_used and space.explained_variance == 1.0
    assert space.names == space.columns == list(df.columns)
    assert space.u.shape == (500, 8) and space.u.min() >= 0.0 and space.u.max() <= 1.0
    np.testing.assert_array_equal(space.rows, np.arange(500))


@pytest.mark.req("R-03.1", "R-03.5")
def test_pca_keeps_ninety_percent_and_leads_back_to_original_units() -> None:
    rng = np.random.default_rng(3)
    hidden = rng.standard_normal((4000, 3))
    x = hidden @ rng.standard_normal((3, 12)) * 100.0 + 5000.0  # 12 columns, 3 real dimensions
    df = pd.DataFrame(x, columns=[f"f{i}" for i in range(12)])
    space = build_space(context(df))
    assert space is not None and space.pca_used
    assert space.d == 3 and space.names == ["PC1", "PC2", "PC3"]
    assert space.explained_variance >= 0.90
    assert set(space.top_loadings()) == {"PC1", "PC2", "PC3"}
    assert all(len(pairs) == 3 for pairs in space.top_loadings().values())
    # Rows that no step clipped come back as they were.
    scaled = space.scaler.scale(x)
    untouched = ((scaled > 0) & (scaled < 1)).all(axis=1) & ((space.u > 0) & (space.u < 1)).all(1)
    assert untouched.mean() > 0.8
    # Clipping bends the three dimensions a little, so the way back is close and not exact.
    error = np.abs(space.to_original(space.u[untouched]) - x[untouched]).max()
    assert error < 0.05 * x.std()
    np.testing.assert_allclose(space.transform(x[untouched]), space.u[untouched], atol=1e-9)


@pytest.mark.req("R-03.1")
def test_pca_is_capped_at_max_dims() -> None:
    space = build_space(context(gaussian(1000, d=12), max_dims=5))
    assert space is not None and space.pca_used and space.d == 5
    assert space.explained_variance < 0.90


@pytest.mark.req("R-03.1")
def test_missing_values_drop_rows_or_are_filled() -> None:
    df = gaussian(1000, d=3)
    few = df.copy()
    few.loc[:99, "x0"] = np.nan
    space = build_space(context(few))
    assert space is not None and space.dropped_missing_rows == 100 and not space.imputed
    assert len(space.u) == 900 and space.rows[0] == 100
    many = df.copy()
    many.loc[:599, "x0"] = np.nan
    space = build_space(context(many, max_missing_rate=1.0))
    assert space is not None and space.imputed and space.dropped_missing_rows == 0
    assert len(space.u) == 1000
    assert space.evidence()["imputed"] is True
    # By default a column that is mostly missing is left out, so nothing has to be filled.
    space = build_space(context(many))
    assert space is not None and space.columns == ["x1", "x2"] and not space.imputed
    assert space.left_out == {"x0": "mostly missing"}


@pytest.mark.req("R-03.1")
def test_columns_without_a_range_are_dropped_and_listed() -> None:
    df = gaussian(1000, d=3)
    df["flat"] = np.where(np.arange(1000) < 2, 9.0, 1.0)  # the clipped range is zero
    as_specified = {"counted_levels": 0, "max_mode_share": 1.0}
    space = build_space(context(df, **as_specified))
    assert space is not None and space.columns == ["x0", "x1", "x2"]
    assert space.dropped_columns == ["flat"]
    assert space.evidence()["dropped_columns"] == ["flat"]
    assert build_space(context(df[["x0", "flat"]], **as_specified)) is None


@pytest.mark.req("R-03.1")
def test_large_data_is_sampled() -> None:
    space = build_space(context(gaussian(3000), max_rows=1000))
    assert space is not None and len(space.u) == 1000
    note = space.evidence()
    assert (note["sampled"], note["sample_rows"], note["total_rows"]) == (True, 1000, 3000)


@pytest.mark.req("R-03.2")
def test_probe_counts_are_powers_of_two() -> None:
    assert [geometry.probe_power(n) for n in (1, 256, 257, 2000, 8192, 10**6)] == [
        10,
        10,
        11,
        13,
        15,
        15,
    ]
    points = geometry.sobol(3, 10, np.random.default_rng(5))
    assert points.shape == (1024, 3) and points.min() >= 0 and points.max() < 1
    np.testing.assert_array_equal(points, geometry.sobol(3, 10, np.random.default_rng(5)))
    assert not np.array_equal(points, geometry.sobol(3, 10, np.random.default_rng(6)))
    # Evenly spread: more even than random points.
    assert qmc.discrepancy(points) < qmc.discrepancy(np.random.default_rng(5).random((1024, 3)))


@pytest.mark.req("R-03.2")
def test_probes_are_doubled_once_when_few_fall_inside() -> None:
    rng = np.random.default_rng(0)
    small = 0.5 + 0.02 * rng.standard_normal((400, 3))  # a tiny blob in the cube
    envelope = geometry.Envelope.fit(small, 64, 0.01, rng)
    probes = geometry.make_probes(envelope, 3, len(small), np.random.default_rng(1))
    assert len(probes.points) == 2 ** (geometry.probe_power(400) + 1)
    assert not probes.enough and probes.n_inside < geometry.MIN_INSIDE
    wide = rng.random((400, 3))
    probes = geometry.make_probes(geometry.Envelope.fit(wide, 64, 0.01, rng), 3, 400, rng)
    assert len(probes.points) == 2 ** geometry.probe_power(400) and probes.enough


@pytest.mark.req("R-03.3")
def test_the_envelope_holds_the_core_and_not_a_far_point() -> None:
    rng = np.random.default_rng(2)
    x = rng.standard_normal((5000, 2)) @ np.array([[1.0, 0.95], [0.0, 0.31]])  # correlated
    u = Scaler.fit(x).scale(x)
    envelope = geometry.Envelope.fit(u, 256, 0.01, np.random.default_rng(9))
    assert len(envelope.directions) == 256
    np.testing.assert_array_equal(envelope.directions[:2], np.eye(2))
    np.testing.assert_allclose(np.linalg.norm(envelope.directions, axis=1), 1.0)
    assert envelope.contains(u).mean() > 0.85
    middle = np.quantile(u, 0.5, axis=0, keepdims=True)
    assert envelope.contains(middle)[0]
    # The corner where one feature is high and the other low is empty on purpose.
    assert not envelope.contains(np.array([[0.95, 0.05]]))[0]
    assert not envelope.contains(np.array([[3.0, 3.0]]))[0]
    again = geometry.Envelope.fit(u, 256, 0.01, np.random.default_rng(9))
    np.testing.assert_array_equal(envelope.directions, again.directions)
    np.testing.assert_array_equal(envelope.lo, again.lo)


@pytest.mark.req("R-03.4")
def test_the_ruler_grows_when_the_data_is_thinned() -> None:
    u = np.random.default_rng(4).random((4000, 2))
    assert geometry.ruler(u[:500], 1.5) > geometry.ruler(u[:2000], 1.5) > geometry.ruler(u, 1.5)
    assert geometry.ruler(u, 3.0) == pytest.approx(2 * geometry.ruler(u, 1.5))
    # Repeated rows don't shrink it to nothing: the distance is to the nearest other place.
    assert geometry.ruler(np.vstack([u, u]), 1.5) == pytest.approx(geometry.ruler(u, 1.5))


# coverage.holes


@pytest.mark.req("R-03.4", "R-03.5")
def test_holes_finds_a_planted_hole_in_original_units() -> None:
    base = gaussian(3000)
    scale, shift = np.array([100.0, 0.01]), np.array([5000.0, -3.0])  # two very different scales
    df = base * scale + shift
    holed = synth.with_hole(base, ["x0", "x1"], (0, 0), 1.0) * scale + shift
    clean, flawed = run("coverage.holes", df), run("coverage.holes", holed)
    assert flawed.evidence["hole_fraction"] - clean.evidence["hole_fraction"] >= 0.05
    assert flawed.score is not None and clean.score is not None and flawed.score < clean.score
    region = flawed.evidence["regions"][0]
    assert region["space"] == "original" and set(region) >= {"volume_share", "n_probes", "ranges"}
    centre = region["center"]
    assert abs(centre["x0"] - 5000.0) / 100.0 < 0.5 and abs(centre["x1"] + 3.0) / 0.01 < 0.5
    low, high = region["ranges"]["x0"]
    assert 4850 < low < 5000 < high < 5150  # about one standard deviation each way
    assert "x0 near" in flawed.summary and flawed.recommendations


@pytest.mark.req("R-03.4")
@pytest.mark.parametrize("d", [2, 5])
@pytest.mark.parametrize("seed", range(3))
def test_holes_is_quiet_on_clean_data(d: int, seed: int) -> None:
    assert_no_false_alarm("coverage.holes", gaussian(3000, d=d, seed=seed))


@pytest.mark.req("R-03.3", "R-03.4")
def test_holes_does_not_count_the_empty_corners_of_correlated_data() -> None:
    rng = np.random.default_rng(7)
    x0 = rng.standard_normal(4000)
    x1 = 0.95 * x0 + np.sqrt(1 - 0.95**2) * rng.standard_normal(4000)
    result = run("coverage.holes", pd.DataFrame({"x0": x0, "x1": x1}))
    assert result.score is not None and result.score >= 0.8
    assert result.evidence["hole_fraction"] < 0.05


@pytest.mark.req("R-03.4")
def test_a_grid_of_whole_numbers_has_no_holes() -> None:
    rng = np.random.default_rng(8)
    df = pd.DataFrame({"a": rng.integers(0, 40, 5000), "b": rng.integers(0, 40, 5000)})
    result = run("coverage.holes", df.astype(float))
    assert result.evidence["tau"] > 0
    assert result.evidence["hole_fraction"] < 0.02


@pytest.mark.req("R-03.4")
def test_a_tube_through_five_dimensions_is_seen_by_pairwise_not_by_holes() -> None:
    """SPEC-03 section 7 asks ``coverage.holes`` for this in 5D. Proposal 0022 says why it can't:
    with five features the usual distance between neighbours is as large as the hole."""
    df = gaussian(5000, d=5)
    holed = synth.with_hole(df, ["x0", "x1"], (0, 0), 1.0)
    clean, flawed = run("coverage.holes", df), run("coverage.holes", holed)
    assert flawed.evidence["hole_fraction"] - clean.evidence["hole_fraction"] < 0.05
    pairs = run("coverage.pairwise", holed)
    assert pairs.evidence["worst_pairs"][0]["features"] == ["x0", "x1"]
    assert pairs.evidence["worst_pairs"][0]["hole_fraction"] > 0.10


@pytest.mark.req("R-03.4")
def test_holes_ladder() -> None:
    df = gaussian(4000)
    ladder = [synth.with_hole(df, ["x0", "x1"], (0, 0), r) for r in (0.0, 0.3, 0.6, 0.9, 1.2, 1.5)]
    assert_monotone("coverage.holes", ladder)
    fractions = [run("coverage.holes", f).evidence["hole_fraction"] for f in ladder]
    assert ladder_correlation(fractions) == pytest.approx(1.0)


@pytest.mark.req("R-03.4")
def test_same_seed_same_regions() -> None:
    holed = synth.with_hole(gaussian(3000), ["x0", "x1"], (0.5, -0.5), 0.8)
    first, second = run("coverage.holes", holed), run("coverage.holes", holed)
    assert first.evidence == second.evidence
    other = run("coverage.holes", holed, config={"seed": 1})
    assert other.evidence["regions"] != first.evidence["regions"]
    assert other.evidence["hole_fraction"] == pytest.approx(
        first.evidence["hole_fraction"], abs=0.02
    )


@pytest.mark.req("R-03.4")
def test_the_figure_shows_areas_and_no_single_row() -> None:
    df = synth.with_hole(gaussian(3000), ["x0", "x1"], (0, 0), 1.0)
    (figure,) = run("coverage.holes", df).evidence["_figures"]
    assert figure["kind"] == "scatter"
    areas, probes = figure["data"]["series"]
    assert "at least 5 rows" in areas["name"] and 0 < len(areas["x"]) <= 40 * 40
    assert 0 < len(probes["x"]) <= 400
    rows = {(round(a, 6), round(b, 6)) for a, b in zip(df["x0"], df["x1"], strict=True)}
    shown = {(round(a, 6), round(b, 6)) for a, b in zip(areas["x"], areas["y"], strict=True)}
    assert not rows & shown
    # Nearly all the empty spots lie in the hole.
    assert (np.hypot(probes["x"], probes["y"]) < 1.0).mean() > 0.9


@pytest.mark.req("R-03.4")
def test_holes_confidence_falls_with_dimension_and_lost_variance() -> None:
    assert run("coverage.holes", gaussian(1500, d=3)).confidence == 1.0
    wider = {"coverage": {"envelope_quantile": 0.01}}
    assert run("coverage.holes", gaussian(1500, d=7), config=wider).confidence == 0.75
    # With the outline at 5%, few probes fall inside 7 dimensions, and the check says so.
    few = run("coverage.holes", gaussian(1500, d=7))
    assert few.confidence == 0.5 and few.evidence["n_inside_probes"] < 256
    assert "Few test points" in few.summary
    wide = run("coverage.holes", gaussian(1500, d=20))  # 8 of 20 equal dimensions keep 40%
    assert wide.evidence["pca_used"] and wide.evidence["explained_variance"] < 0.8
    assert wide.confidence == 0.5
    assert wide.evidence["regions"] == [] or wide.evidence["regions"][0]["space"] == "pca"


@pytest.mark.req("R-03.5")
def test_pca_regions_give_the_centre_in_original_units_and_name_the_loadings() -> None:
    rng = np.random.default_rng(11)
    hidden = rng.standard_normal((6000, 2))
    hidden = hidden[np.hypot(hidden[:, 0], hidden[:, 1]) > 1.0]  # a hole in the two real dimensions
    x = hidden @ rng.standard_normal((2, 10)) + 20.0
    df = pd.DataFrame(x, columns=[f"f{i}" for i in range(10)])
    result = run("coverage.holes", df)
    assert result.evidence["pca_used"] and result.evidence["dimension"] == 2
    region = result.evidence["regions"][0]
    assert region["space"] == "pca" and set(region["ranges"]) == {"PC1", "PC2"}
    assert set(region["center"]) == set(df.columns)
    assert all(abs(value - 20.0) < 1.0 for value in region["center"].values())
    assert set(region["top_loadings"]) == {"PC1", "PC2"}
    feature, loading = region["top_loadings"]["PC1"][0]
    assert feature in df.columns and isinstance(loading, float)


# coverage.density


@pytest.mark.req("R-03.4")
def test_density_finds_a_planted_cluster() -> None:
    df = gaussian(10_000)
    piled = synth.with_cluster(df, ["x0", "x1"], (1.0, -1.0), share=0.4)
    result = run("coverage.density", piled)
    assert result.score is not None and result.score <= 0.5
    assert result.confidence == 0.75
    region = result.evidence["regions"][0]
    assert abs(region["center"]["x0"] - 1.0) < 0.1 and abs(region["center"]["x1"] + 1.0) < 0.1
    assert region["row_share"] == pytest.approx(0.4, abs=0.05) and region["space"] == "original"
    assert result.evidence["excess"] == pytest.approx(
        result.evidence["top5_share"] - result.evidence["top5_uniform"]
    )
    assert 0.0 < result.evidence["gini"] < 1.0
    assert "most crowded region" in result.summary


@pytest.mark.req("R-03.4")
@pytest.mark.parametrize("d", [2, 5])
@pytest.mark.parametrize("seed", range(2))
def test_density_is_quiet_on_clean_data(d: int, seed: int) -> None:
    assert_no_false_alarm("coverage.density", gaussian(3000, d=d, seed=seed))


@pytest.mark.req("R-03.4")
def test_density_ladder() -> None:
    df = gaussian(10_000)
    ladder = [
        df if share == 0 else synth.with_cluster(df, ["x0", "x1"], (1.0, -1.0), share)
        for share in (0.0, 0.15, 0.3, 0.45, 0.6)
    ]
    assert_monotone("coverage.density", ladder)


def test_density_helpers() -> None:
    assert geometry.gini(np.array([5.0, 5.0, 5.0, 5.0])) == pytest.approx(0.0)
    assert geometry.gini(np.array([0.0, 0.0, 0.0, 20.0])) == pytest.approx(0.75)
    assert geometry.gini(np.zeros(3)) == 0.0
    counts = np.array([1.0] * 95 + [21.0] * 5)
    assert geometry.top_share(counts, 0.05) == pytest.approx(105 / 200)
    assert geometry.top_share(np.zeros(4)) == 0.0


# coverage.pairwise


@pytest.mark.req("R-03.4")
def test_pairwise_finds_a_hole_that_only_two_features_show() -> None:
    df = gaussian(6000, d=10)
    holed = synth.with_hole(df, ["x2", "x3"], (0, 0), 1.0)
    result = run("coverage.pairwise", holed)
    worst = result.evidence["worst_pairs"]
    assert worst[0]["features"] == ["x2", "x3"] and worst[0]["hole_fraction"] > 0.10
    region = worst[0]["largest_region"]
    assert abs(region["center"]["x2"]) < 0.5 and abs(region["center"]["x3"]) < 0.5
    assert result.evidence["n_pairs"] == 30 and result.evidence["n_possible_pairs"] == 45
    assert result.evidence["ranked_by"] == "variance"
    assert "x2 with x3" in result.summary
    assert run("coverage.holes", holed).evidence["hole_fraction"] < 0.02  # hidden in 8 dimensions


@pytest.mark.req("R-03.4")
def test_pairwise_ranks_pairs_by_what_they_say_about_the_target() -> None:
    df, target = synth.make_tabular(n=3000, n_numeric=10, n_categorical=0, seed=4)
    result = run("coverage.pairwise", df, task="classification", target=target)
    assert result.evidence["ranked_by"] == "mutual_information"
    assert result.score is not None and result.score >= 0.8
    assert target not in {
        name for pair in result.evidence["worst_pairs"] for name in pair["features"]
    }


@pytest.mark.req("R-03.4")
def test_pairwise_scores_the_ninetieth_percentile_of_the_pairs() -> None:
    df = gaussian(4000, d=3)
    holed = synth.with_hole(df, ["x0", "x1"], (0, 0), 1.3)
    result = run("coverage.pairwise", holed)
    fractions = [pair["hole_fraction"] for pair in result.evidence["worst_pairs"]]
    assert len(fractions) == 3
    assert result.evidence["hole_fraction_q90"] == pytest.approx(
        np.quantile(fractions, 0.9), rel=1e-4
    )
    assert result.score is not None and result.score < run("coverage.pairwise", df).score


# coverage.discrepancy


@pytest.mark.req("R-03.4")
def test_discrepancy_ratios() -> None:
    even = pd.DataFrame(geometry.sobol(3, 12, np.random.default_rng(0)), columns=list("abc"))
    assert run("coverage.discrepancy", even).evidence["ratio"] < 1.0
    rng = np.random.default_rng(1)
    random = run("coverage.discrepancy", pd.DataFrame(rng.random((4000, 3)), columns=list("abc")))
    assert 0.3 < random.evidence["ratio"] < 3.0
    assert random.score == 1.0 and random.confidence == 0.5
    assert random.evidence["D_sobol"] < random.evidence["D_unif"]
    blob = np.vstack([0.5 + 0.01 * rng.standard_normal((3900, 3)), rng.random((100, 3))])
    tight = run("coverage.discrepancy", pd.DataFrame(blob, columns=list("abc")))
    assert tight.evidence["ratio"] > 50.0
    # A very uneven spread is a warning and never a failure.
    assert tight.score == 0.0 and tight.severity.value == "warn"
    assert "coverage.holes" in tight.evidence["note"]


# coverage.categorical


def two_categories(n: int = 4800, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "size": rng.choice(["S", "M", "L", "XL"], n),
            "colour": rng.choice(["red", "blue", "green", "black"], n),
            "x": rng.standard_normal(n),
        }
    )


@pytest.mark.req("R-03.4")
def test_categorical_reports_a_combination_that_should_be_there() -> None:
    df = two_categories()
    clean = run("coverage.categorical", df)
    assert clean.score == 1.0 and clean.evidence["n_gap_cells"] == 0
    assert clean.evidence["n_cells_judged"] == 16
    gone = df[~((df["size"] == "L") & (df["colour"] == "red"))]
    result = run("coverage.categorical", gone)
    (gap,) = result.evidence["unexpected_gaps"]
    assert gap["columns"] == ["size", "colour"] and gap["levels"] == ["L", "red"]
    # About 300 rows went. What is left of the two categories still says about 185 should be there.
    assert gap["rows"] == 0 and 150 < gap["expected_rows"] < 320
    assert result.evidence["gap_rate"] == pytest.approx(1 / 16)
    assert result.evidence["n_empty_combinations"] == 1
    assert result.evidence["empty_combinations"][0]["levels"] == {"size": "L", "colour": "red"}
    assert result.score is not None and result.score < clean.score
    assert "size = L with colour = red" in result.summary


@pytest.mark.req("R-03.4")
def test_categorical_counts_rare_levels_and_thin_cells() -> None:
    df = two_categories()
    df.loc[:19, "size"] = "XXL"  # 20 rows: below min_cell, above the privacy limit
    df.loc[20:22, "colour"] = "pink"  # 3 rows: too few to name
    result = run("coverage.categorical", df)
    rare = {(e["column"], e["level"]): e["rows"] for e in result.evidence["rare_levels"]}
    assert rare == {("size", "XXL"): 20, ("colour", "<rare>"): 3}
    assert result.evidence["rare_level_share"] == pytest.approx(23 / (4800 * 2), rel=1e-4)
    assert result.evidence["n_thin_cells"] > 0  # cells of the rare levels: too little to judge
    assert result.evidence["n_gap_cells"] == 0
    assert "pink" not in result.model_dump_json()


@pytest.mark.req("R-03.4")
def test_categorical_adds_the_classes_and_leaves_out_long_lists() -> None:
    df = two_categories(6000)
    rng = np.random.default_rng(3)
    df["city"] = [f"city{i}" for i in rng.integers(0, 80, len(df))]
    df["label"] = rng.choice(["yes", "no"], len(df))
    result = run("coverage.categorical", df, task="classification", target="label")
    assert result.evidence["columns"] == ["size", "colour", "label"]
    assert result.evidence["excluded_columns"] == ["city"]
    assert result.evidence["n_pairs"] == 3 and result.evidence["n_combinations"] == 32
    without = run("coverage.categorical", df)
    assert "label" in without.evidence["columns"]  # a feature now, like any other


@pytest.mark.req("R-03.4")
def test_categorical_ladder() -> None:
    df = two_categories(8000)
    # One cell from each row and column, so that no category disappears.
    cells = [("S", "red"), ("M", "blue"), ("L", "green"), ("XL", "black")]
    ladder = []
    for n_gone in range(5):
        gone = np.zeros(len(df), dtype=bool)
        for size, colour in cells[:n_gone]:
            gone |= ((df["size"] == size) & (df["colour"] == colour)).to_numpy()
        ladder.append(df[~gone])
    assert_monotone("coverage.categorical", ladder)


# coverage.stratified


def yes_no(n: int = 6000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    df = gaussian(n, seed=seed)
    df["answer"] = rng.choice(["yes", "no"], n)
    return df


@pytest.mark.req("R-03.4")
def test_stratified_finds_the_group_with_a_hole_of_its_own() -> None:
    df = yes_no()
    clean = run("coverage.stratified", df)
    assert clean.score == 1.0 and clean.evidence["group_columns"] == ["answer"]
    gone = (df["answer"] == "no") & (np.hypot(df["x0"], df["x1"]) < 1.0)
    result = run("coverage.stratified", df[~gone])
    groups = {row["group"]["answer"]: row for row in result.evidence["groups"]}
    assert groups["no"]["excess"] > 0.10 and abs(groups["yes"]["excess"]) < 0.03
    assert result.evidence["max_excess"] == pytest.approx(groups["no"]["excess"])
    assert result.evidence["share_bad_groups"] == 0.5
    assert result.score is not None and result.score < 0.5
    assert "answer = no" in result.summary
    # All rows together hide it: the other group fills the region.
    assert run("coverage.holes", df[~gone]).evidence["hole_fraction"] < 0.02


@pytest.mark.req("R-03.4")
def test_stratified_uses_two_columns_their_combinations_and_the_classes() -> None:
    rng = np.random.default_rng(5)
    df = gaussian(8000)
    df["a"] = rng.choice(["p", "q"], 8000)
    df["b"] = rng.choice(["u", "v"], 8000)
    df["many"] = rng.choice(list("ABCDEFGH"), 8000)
    df["label"] = np.where(df["x0"] + rng.standard_normal(8000) > 0, "up", "down")
    result = run("coverage.stratified", df, task="classification", target="label")
    assert (
        len(result.evidence["group_columns"]) == 3
        and result.evidence["group_columns"][-1] == "label"
    )
    labels = [row["group"] for row in result.evidence["groups"]]
    assert {"label": "up"} in labels and {"label": "down"} in labels
    assert sum(len(label) == 2 for label in labels) >= 4  # the combinations of the two columns
    sizes = [row["rows"] for row in result.evidence["groups"]]
    assert sizes == sorted(sizes, reverse=True)
    without = run("coverage.stratified", df.drop(columns="label"))
    assert without.evidence["group_columns"] == ["a", "b"]  # the two with the fewest levels


@pytest.mark.req("R-03.4")
def test_stratified_lists_small_groups_and_skips_without_large_ones() -> None:
    df = yes_no(1000)
    df.loc[:49, "answer"] = "maybe"
    df.loc[50:52, "answer"] = "unsure"
    result = run("coverage.stratified", df)
    small = {tuple(e["group"].values()): e["rows"] for e in result.evidence["too_small_to_map"]}
    assert small == {("maybe",): 50, ("<rare>",): 3}
    assert result.evidence["n_groups"] == 2 and "2 groups had too few rows" in result.summary
    tiny = run("coverage.stratified", yes_no(300))
    assert tiny.severity.value == "skipped" and "200 rows" in (tiny.skipped_reason or "")
    none = run("coverage.stratified", gaussian(500))
    assert none.severity.value == "skipped"
    limited = run("coverage.stratified", yes_no(), config={"coverage": {"max_groups": 1}})
    assert limited.evidence["n_groups"] == 1 and limited.evidence["n_groups_not_analysed"] == 1


# coverage.reference


@pytest.mark.req("R-03.4", "R-03.6")
def test_reference_from_the_same_source_looks_alike() -> None:
    df, target = synth.make_tabular(n=8000, n_numeric=2, seed=6)
    train, later = df.iloc[:4000], df.iloc[4000:].drop(columns=target).reset_index(drop=True)
    result = run("coverage.reference", train, task="classification", target=target, reference=later)
    assert result.evidence["adv_auc"] < 0.6 and result.evidence["ooc_share"] < 0.05
    assert result.score is not None and result.score >= 0.8
    assert result.evidence["missing_columns"] == []


@pytest.mark.req("R-03.4", "R-03.6")
def test_reference_that_moved_is_found() -> None:
    df, target = synth.make_tabular(n=8000, n_numeric=2, seed=6)
    train, later = df.iloc[:4000], df.iloc[4000:].reset_index(drop=True)
    later = later.assign(x0=later["x0"] + 2.0)
    result = run("coverage.reference", train, task="classification", target=target, reference=later)
    assert result.evidence["adv_auc"] > 0.9
    assert result.evidence["ooc_share"] > 0.20
    assert result.score is not None and result.score < 0.5
    assert result.evidence["top_features"][0]["feature"] == "x0"
    region = result.evidence["regions"][0]
    assert region["center"]["x0"] > 2.0 and region["space"] == "original"
    assert "Compare x0" in " ".join(result.recommendations)
    assert target not in [entry["feature"] for entry in result.evidence["top_features"]]


@pytest.mark.req("R-03.6")
def test_reference_reports_missing_columns_and_reads_text_numbers(tmp_path: Path) -> None:
    df, target = synth.make_tabular(n=3000, n_numeric=3, seed=2)
    later = df.iloc[1500:].drop(columns=["x2", "c1", target]).reset_index(drop=True)
    later["x0"] = later["x0"].map(lambda v: f"{v:.6f}")  # the same numbers, stored as text
    later["extra"] = 1
    result = run(
        "coverage.reference", df.iloc[:1500], task="classification", target=target, reference=later
    )
    assert result.evidence["missing_columns"] == ["x2", "c1"]
    assert result.evidence["extra_columns"] == ["extra"]
    assert "lacks x2, c1" in result.summary
    assert "ooc_share" not in result.evidence  # the numeric space needs x2
    assert result.evidence["adv_auc"] < 0.65
    # A file works like a frame.
    path = tmp_path / "later.csv"
    df.iloc[1500:].to_csv(path, index=False)
    from_file = run(
        "coverage.reference", df.iloc[:1500], task="classification", target=target, reference=path
    )
    assert from_file.evidence["reference_rows"] == 1500 and "ooc_share" in from_file.evidence


@pytest.mark.req("R-03.6")
def test_reference_is_skipped_without_reference_data() -> None:
    result = run("coverage.reference", gaussian(500))
    assert (
        result.severity.value == "skipped"
        and result.skipped_reason == "no reference data was given"
    )
    tiny = run("coverage.reference", gaussian(500), reference=gaussian(10, seed=2))
    assert tiny.severity.value == "skipped"


# Settings that are off by default (proposals 0021, 0023 and 0024)


def mixed_frame(n: int = 4000, seed: int = 0) -> pd.DataFrame:
    """Two measured columns and three that are numbers without being measurements."""
    rng = np.random.default_rng(seed)
    df = gaussian(n, seed=seed)
    df["grade"] = rng.integers(1, 4, n).astype(float)  # 3 values
    df["mostly_empty"] = np.where(rng.random(n) < 0.9, np.nan, rng.standard_normal(n))
    df["mostly_zero"] = np.where(rng.random(n) < 0.9, 0.0, rng.exponential(100.0, n))
    return df


def test_as_specified_every_numeric_column_is_in_the_space() -> None:
    """SPEC-03 1.0.0 as written. Three columns raise false alarms: proposal 0021."""
    df = mixed_frame()
    result = run("coverage.holes", df, config={"coverage": AS_SPECIFIED})
    assert result.evidence["n_input_columns"] == 5 and result.evidence["imputed"] is True
    assert "left_out_columns" not in result.evidence
    assert run("coverage.pairwise", df, config={"coverage": AS_SPECIFIED}).score == 0.0


def test_columns_that_are_not_measurements_are_left_out() -> None:
    df = mixed_frame()
    settings: dict[str, Any] = {}
    result = run("coverage.holes", df, config={"coverage": settings})
    assert result.summary.endswith(
        "Left out of the gap search: grade (few distinct values: counted like a category); "
        "mostly_empty (mostly missing); mostly_zero (one value fills most rows)."
    )
    assert result.evidence["left_out_columns"] == {
        "grade": "few distinct values: counted like a category",
        "mostly_empty": "mostly missing",
        "mostly_zero": "one value fills most rows",
    }
    assert result.evidence["n_input_columns"] == 2 and result.evidence["imputed"] is False
    assert result.score is not None and result.score >= 0.8
    pairs = run("coverage.pairwise", df, config={"coverage": settings})
    assert pairs.score is not None and pairs.score >= 0.8
    # The column with three values is counted like a category.
    counted = run("coverage.categorical", df, config={"coverage": settings})
    assert counted.evidence["columns"] == ["grade"]
    groups = run("coverage.stratified", df, config={"coverage": settings})
    assert groups.evidence["group_columns"] == ["grade"]


def test_a_long_tailed_column_goes_on_a_log_scale() -> None:
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"price": rng.lognormal(3.0, 1.5, 4000), "x": rng.standard_normal(4000)})
    df.loc[:9, "price"] = 0.0  # zeros count as the smallest positive value
    plain = run("coverage.holes", df, config={"coverage": {"log_long_tails": False}})
    logged = run("coverage.holes", df)
    assert "log_scaled_columns" not in plain.evidence
    assert logged.evidence["log_scaled_columns"] == ["price"]
    assert logged.evidence["hole_fraction"] < plain.evidence["hole_fraction"]
    assert logged.score is not None and logged.score >= 0.8
    # Regions come back in original units.
    holed = df[~(df["price"].between(10, 40) & df["x"].between(-0.7, 0.7))]
    region = run("coverage.holes", holed).evidence["regions"][0]
    low, high = region["ranges"]["price"]
    assert 8 < low < 25 < high < 50 and 10 < region["center"]["price"] < 40
    pair = run("coverage.pairwise", holed)
    assert 10 < pair.evidence["worst_pairs"][0]["largest_region"]["center"]["price"] < 40


def test_scaler_on_a_log_scale_goes_there_and_back() -> None:
    rng = np.random.default_rng(3)
    x = np.column_stack([rng.lognormal(0, 1, 2000), rng.standard_normal(2000)])
    scaler = Scaler.fit(x, log_tails=True)
    assert scaler.logged.tolist() == [True, False]
    u = scaler.scale(x)
    inside = ((u > 0) & (u < 1)).all(axis=1)
    np.testing.assert_allclose(scaler.unscale(u[inside]), x[inside])
    assert not Scaler.fit(x).logged.any()
    one = scaler.keep([0])
    np.testing.assert_allclose(one.unscale(one.scale(x[inside][:, [0]])), x[inside][:, [0]])


def test_the_ruler_respects_whole_number_steps() -> None:
    rng = np.random.default_rng(4)
    df = pd.DataFrame(
        {"years": rng.integers(1, 41, 20_000).astype(float), "x": rng.standard_normal(20_000)}
    )
    plain = run("coverage.holes", df, config={"coverage": {"grid_floor": False}})
    floored = run("coverage.holes", df)
    assert plain.evidence["hole_fraction"] > 0.25  # the strips between the years
    assert floored.evidence["hole_fraction"] < 0.02
    assert floored.evidence["tau"] >= 1 / 40 > plain.evidence["tau"]
    points = np.column_stack([np.repeat(np.arange(11) / 10, 50), rng.random(550)])
    assert geometry.grid_step(points) == pytest.approx(0.1)
    assert geometry.grid_step(rng.random((500, 2))) < 0.01


@pytest.mark.req("R-03.4")
def test_a_planted_hole_is_found_as_specified_too() -> None:
    settings = {"coverage": AS_SPECIFIED}
    df = gaussian(3000)
    holed = synth.with_hole(df, ["x0", "x1"], (0, 0), 1.0)
    clean = run("coverage.holes", df, config=settings)
    flawed = run("coverage.holes", holed, config=settings)
    assert clean.score == 1.0
    assert flawed.evidence["hole_fraction"] - clean.evidence["hole_fraction"] >= 0.05
    centre = flawed.evidence["regions"][0]["center"]
    assert abs(centre["x0"]) < 0.5 and abs(centre["x1"]) < 0.5
    assert_no_false_alarm("coverage.density", df, config=settings)
    assert_no_false_alarm("coverage.pairwise", gaussian(3000, d=5), config=settings)


@pytest.mark.req("R-03.4")
def test_discrepancy_is_shown_and_not_scored() -> None:
    """Proposal 0022: a clean Gaussian has a ratio far above the anchors."""
    df = gaussian(3000, d=3)
    report = survey(df)
    result = next(r for r in report.results if r.check_id == "coverage.discrepancy")
    assert result.score == 0.0 and result.evidence["ratio"] > 50
    assert report.category_scores["coverage"].score == 1.0
    assert "coverage.discrepancy" not in report.overall.held_back_by
    assert report.overall.verdict.value == "GO"


# All of them


@pytest.mark.req("R-03.8")
def test_every_numeric_check_states_its_space() -> None:
    df = yes_no(3000)
    df["extra"] = np.random.default_rng(1).standard_normal(3000)
    report = survey(df, reference=df.iloc[:1500], config={"enabled": CHECKS})
    for result in report.results:
        if result.check_id == "coverage.categorical":
            continue
        assert result.error is None and result.score is not None, result.check_id
        assert isinstance(result.evidence["dimension"], int), result.check_id
        assert result.evidence["pca_used"] is False, result.check_id
        assert result.evidence["explained_variance"] == 1.0, result.check_id
    wide = survey(gaussian(1500, d=12), config={"enabled": NUMERIC_CHECKS})
    for result in wide.results:
        if result.check_id == "coverage.pairwise":  # two columns at a time, never PCA
            assert result.evidence["dimension"] == 2 and not result.evidence["pca_used"]
        else:
            assert result.evidence["pca_used"] and result.evidence["dimension"] == 8
            assert 0.0 < result.evidence["explained_variance"] < 1.0


@pytest.mark.req("R-03.4")
def test_checks_survive_odd_frames() -> None:
    rng = np.random.default_rng(0)
    frames = {
        "tiny": gaussian(12),
        "one numeric": pd.DataFrame({"x": rng.random(300), "c": rng.choice(list("ab"), 300)}),
        "constant": pd.DataFrame({"x": np.ones(300), "y": np.ones(300), "z": rng.random(300)}),
        "all missing": pd.DataFrame(
            {"x": np.full(300, np.nan), "y": rng.random(300), "z": rng.random(300)}
        ),
        "repeats": pd.concat([gaussian(50)] * 20, ignore_index=True),
        "infinite": gaussian(400).assign(x0=lambda f: f["x0"].where(f["x0"] < 2, np.inf)),
        "no rows in common": gaussian(400, d=3).assign(
            x2=lambda f: f["x2"].where(f.index % 2 == 0)
        ),
    }
    for name, frame in frames.items():
        report = survey(frame, reference=frame, config={"enabled": CHECKS})
        for result in report.results:
            assert result.severity.value != "error", f"{name}: {result.check_id}: {result.error}"


@pytest.mark.req("R-03.4")
def test_the_target_and_the_time_column_are_not_features() -> None:
    df, target = synth.make_tabular(n=2000, task="regression", n_numeric=3, n_categorical=0)
    result = run("coverage.holes", df, task="regression", target=target)
    assert result.evidence["n_input_columns"] == 3
    assert (
        target not in result.evidence["regions"][0]["center"]
        if result.evidence["regions"]
        else True
    )


@pytest.mark.slow
@pytest.mark.req("R-03.7")
def test_coverage_is_fast_enough_on_a_large_table() -> None:
    rng = np.random.default_rng(0)
    mix = rng.standard_normal((30, 30))
    df = pd.DataFrame(
        rng.standard_normal((200_000, 30)) @ mix, columns=[f"f{i}" for i in range(30)]
    )
    started = time.perf_counter()
    report = survey(df, config={"enabled": CHECKS})
    elapsed = time.perf_counter() - started
    coverage_time = sum(r.runtime_s for r in report.results)
    assert all(r.error is None for r in report.results)
    assert coverage_time < 60.0, f"coverage checks took {coverage_time:.1f} s"
    assert elapsed < 120.0


@pytest.mark.req("R-03.5")
def test_reference_counts_values_that_training_never_saw() -> None:
    """Proposal 0021: a counted column is out of the space, so its levels are compared instead."""
    df, target = mixed_frame(), "target"
    df[target] = (df["x0"] > 0).astype(int)
    train = df[df["grade"] != 3]
    result = run("coverage.reference", train, task="classification", target=target, reference=df)
    share = float((df["grade"] == 3).mean())
    assert result.evidence["unseen_level_share"] == pytest.approx(share)
    assert result.evidence["not_covered_share"] >= share
    first = result.evidence["unseen_levels"][0]
    assert (first["column"], first["level"]) == ("grade", "3")
    assert "grade = 3" in result.summary and result.score < 0.5
    same = run("coverage.reference", train, task="classification", target=target, reference=train)
    assert same.evidence["unseen_level_share"] == 0.0 and same.evidence["unseen_levels"] == []
    off = run(
        "coverage.reference",
        train,
        task="classification",
        target=target,
        reference=df,
        config={"coverage": {"count_unseen_levels": False}},
    )
    assert "unseen_level_share" not in off.evidence and off.score > result.score


@pytest.mark.req("R-03.5", "R-00.23")
def test_reference_hides_unseen_values_of_single_rows() -> None:
    train = gaussian(600)
    train["plan"] = np.where(np.arange(600) % 2, "basic", "plus")
    later = train.copy()
    later.loc[:2, "plan"] = ["only-once-a", "only-once-b", "only-once-c"]
    later.loc[3:12, "plan"] = "team"
    result = run("coverage.reference", train, reference=later)
    assert result.evidence["unseen_levels"] == [
        {"column": "plan", "level": "team", "rows": 10, "row_share": 0.0166667},
        {"column": "plan", "level": "<rare>", "rows": 3, "row_share": 0.005},
    ]
    assert "only-once" not in result.model_dump_json()
