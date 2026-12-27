"""The FAMD matrix, mutual information and the six information checks (SPEC-04 section 7)."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.feature_selection import mutual_info_classif, mutual_info_regression

from surveyor import survey
from surveyor.config import SurveyConfig
from surveyor.core import cache_keys
from surveyor.core.check import CheckResult, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.runner import Runner
from surveyor.core.task import TaskSpec, TaskType
from surveyor.information import knn_mi
from surveyor.information.famd import build_matrix, effective_rank
from surveyor.information.mi import discrete_mi, linfoot, relevance
from surveyor.profile import infer_schema
from surveyor.testing import synth
from surveyor.testing.asserts import ladder_correlation

CHECKS = [
    "info.conditioning",
    "info.noise_floor",
    "info.redundancy",
    "info.relevance",
    "info.spectrum",
    "info.target_information",
]
SUPERVISED = {"classification", "regression"}
ALL_FIVE = {"any", "classification", "regression", "clustering", "representation"}


def context(df: pd.DataFrame, task: TaskSpec | None = None, **config: Any) -> SurveyContext:
    settings = SurveyConfig.model_validate(config)
    return SurveyContext(
        data=df,
        task=task or TaskSpec(),
        config=settings,
        schema=infer_schema(df, config=settings),
        rng_for=make_rng_for(settings.seed),
    )


def run(check: str, df: pd.DataFrame, **options: Any) -> CheckResult:
    """One check through ``survey``, with ``target.signal`` where the check reads its result."""
    enabled = [check] + (["target.signal"] if check == "info.target_information" else [])
    config = {"enabled": enabled, **options.pop("config", {})}
    results = {r.check_id: r for r in survey(df, config=config, **options).results}
    assert results[check].error is None, results[check].error
    return results[check]


def run_as(check: str, df: pd.DataFrame, task: str, **config: Any) -> CheckResult:
    """One check for a task that ``survey`` does not take before Phase 5."""
    ctx = context(df, TaskSpec(type=TaskType(task)), enabled=[check], **config)
    (result,) = Runner(get_registry()).run(ctx).results
    assert result.error is None, result.error
    return result


def gaussian(n: int = 2000, d: int = 6, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.standard_normal((n, d)), columns=[f"x{i}" for i in range(d)])


def factors(n: int = 2000, seed: int = 0, loading: float = 0.8) -> pd.DataFrame:
    """Twelve columns from three hidden factors, four columns each, plus noise."""
    rng = np.random.default_rng(seed)
    hidden = rng.standard_normal((n, 3))
    noise = rng.standard_normal((n, 12)) * np.sqrt(1 - loading**2)
    values = np.repeat(hidden, 4, axis=1) * loading + noise
    return pd.DataFrame(values, columns=[f"f{i}" for i in range(12)])


# Registration


@pytest.mark.req("R-04.2")
def test_registered_checks() -> None:
    found = {c.id: c for c in get_registry() if c.id.startswith("info.")}
    assert sorted(found) == CHECKS
    assert {c.category for c in found.values()} == {"information"}
    assert not any(c.blocking for c in found.values())
    tasks = {name: {t.value for t in c.applies_to} for name, c in found.items()}
    assert tasks["info.spectrum"] == tasks["info.noise_floor"] == ALL_FIVE
    assert tasks["info.conditioning"] == tasks["info.relevance"] == SUPERVISED
    assert tasks["info.target_information"] == SUPERVISED
    assert tasks["info.redundancy"] == ALL_FIVE - {"any"}
    assert all(c.investigate for c in found.values())
    # info.target_information reads folds in time order since 1.1.0 (R-05.20).
    versions = {name: c.version for name, c in found.items() if c.version != "1.0.0"}
    assert versions == {"info.target_information": "1.1.0"}


# The FAMD matrix


@pytest.mark.req("R-04.1")
def test_numeric_data_gives_the_eigenvalues_of_pca() -> None:
    rng = np.random.default_rng(1)
    x = rng.standard_normal((500, 6)) @ rng.standard_normal((6, 6)) * 50.0 + 7.0
    df = pd.DataFrame(x, columns=[f"x{i}" for i in range(6)])
    famd = build_matrix(context(df))
    assert famd is not None and famd.p_eff == 6 and not famd.truncated
    expected = np.sort(np.linalg.eigvalsh(np.corrcoef(x, rowvar=False)))[::-1]
    np.testing.assert_allclose(famd.eigenvalues, expected, atol=1e-8)
    assert famd.total_variance == pytest.approx(6.0, abs=1e-8)
    assert famd.ratios.sum() == pytest.approx(1.0, abs=1e-9)


@pytest.mark.req("R-04.1")
def test_a_category_column_counts_about_as_much_as_one_numeric_column() -> None:
    rng = np.random.default_rng(2)
    df = pd.DataFrame(
        {
            "number": rng.standard_normal(4000),
            "colour": rng.choice(["red", "green", "blue", "grey", "pink"], size=4000),
            "flag": rng.random(4000) < 0.3,
        }
    )
    famd = build_matrix(context(df))
    assert famd is not None
    assert famd.numeric == ["number"] and famd.categorical == ["colour", "flag"]
    assert [len(famd.groups[name]) for name in df.columns] == [1, 5, 2]
    variance = famd.z.var(axis=0, ddof=1)
    for name in df.columns:
        assert variance[famd.groups[name]].sum() == pytest.approx(1.0, abs=0.01), name
    np.testing.assert_allclose(famd.z.mean(axis=0), 0.0, atol=1e-9)


@pytest.mark.req("R-04.1")
def test_the_matrix_is_built_once_and_says_what_it_left_out() -> None:
    rng = np.random.default_rng(3)
    n = 600
    df = pd.DataFrame(
        {
            "x": np.where(rng.random(n) < 0.1, np.nan, rng.standard_normal(n)),
            "group": np.where(rng.random(n) < 0.05, None, rng.choice(["a", "b", "c"], size=n)),
            "city": [f"city {i % 80}" for i in range(n)],
            "same": 1.0,
            "y": rng.standard_normal(n),
        }
    )
    ctx = context(df, TaskSpec(type=TaskType.REGRESSION, target="y"))
    famd = build_matrix(ctx)
    assert famd is not None and build_matrix(ctx) is famd
    assert cache_keys.FAMD_MATRIX in ctx.cache
    assert list(famd.groups) == ["x", "group"]  # the target, the constant and city stay out
    assert famd.excluded == {"city": "more than 50 levels"}
    assert set(famd.n_imputed) == {"x", "group"}
    assert len(famd.groups["group"]) == 4  # three levels and one for the missing values
    assert not np.isnan(famd.z).any()


@pytest.mark.req("R-04.1")
def test_effective_rank_of_even_and_of_single_direction_data() -> None:
    assert effective_rank(np.ones(12)) == pytest.approx(12.0)
    assert effective_rank(np.array([5.0, 0.0, 0.0])) == pytest.approx(1.0)
    even = build_matrix(context(gaussian(20_000, d=10)))
    assert even is not None
    assert even.effective_rank() == pytest.approx(10.0, abs=0.1)
    assert even.participation_ratio == pytest.approx(10.0, abs=0.1)
    rng = np.random.default_rng(4)
    line = np.outer(rng.standard_normal(3000), rng.uniform(0.5, 2.0, size=8))
    one = build_matrix(context(pd.DataFrame(line, columns=[f"x{i}" for i in range(8)])))
    assert one is not None
    assert one.effective_rank() == pytest.approx(1.0, abs=1e-6)
    assert one.effective_rank("singular_values") == pytest.approx(1.0, abs=1e-3)
    assert one.k90 == 1


@pytest.mark.req("R-04.1")
def test_wide_data_uses_the_randomized_decomposition() -> None:
    rng = np.random.default_rng(5)
    hidden = rng.standard_normal((2100, 5))
    x = hidden @ rng.standard_normal((5, 2050)) + 0.05 * rng.standard_normal((2100, 2050))
    df = pd.DataFrame(x, columns=[f"x{i}" for i in range(2050)])
    config = SurveyConfig()
    schema = infer_schema(df, config=config)
    ctx = SurveyContext(
        data=df, task=TaskSpec(), config=config, schema=schema, rng_for=make_rng_for(0)
    )
    famd = build_matrix(ctx)
    assert famd is not None and famd.truncated and len(famd.singular) == 200
    assert famd.total_variance == pytest.approx(2050.0, rel=1e-6)
    assert famd.k90 is not None and famd.k90 <= 5
    assert famd.ratios[:5].sum() > 0.95


@pytest.mark.req("R-04.1")
def test_the_decomposition_is_right_on_a_machine_with_the_faulty_library(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR-0021: there the products are made without BLAS. The matrix is built from Hadamard
    matrices, so its singular values are known without any library computing them."""
    from scipy.linalg import hadamard

    from surveyor.core.linalg import blas_is_sound
    from surveyor.information import famd as module

    known = np.array([90.0, 70.0, 50.0, 30.0, 20.0, 10.0, 5.0, 2.0])
    left = hadamard(512)[:, 1:9] / np.sqrt(512)
    right = hadamard(256)[:, 1:9] / np.sqrt(256)
    z = module.product(left * known, right.T)

    monkeypatch.setattr(module, "blas_is_sound", lambda: False)
    np.testing.assert_allclose(module.largest_singular_values(z, 8, seed=3), known, rtol=1e-8)
    if blas_is_sound():  # scikit-learn's way is only right where the library is
        monkeypatch.setattr(module, "blas_is_sound", lambda: True)
        np.testing.assert_allclose(module.largest_singular_values(z, 8, seed=3), known, rtol=1e-8)


# info.spectrum


@pytest.mark.req("R-04.2")
def test_spectrum_counts_near_copies_as_one_direction() -> None:
    base, target = synth.make_tabular(n=2000, n_numeric=5, n_categorical=0, seed=0)
    clean = run("info.spectrum", base, task="classification", target=target)
    assert clean.score == 1.0 and clean.evidence["erank_ratio"] > 0.9
    assert clean.summary == "5 columns, and each brings something of its own."
    result = run(
        "info.spectrum", synth.with_redundant(base, 20), task="classification", target=target
    )
    evidence = result.evidence
    assert evidence["p_eff"] == 25 and evidence["erank_ratio"] <= 0.3
    assert evidence["effective_rank"] == pytest.approx(5.0, abs=0.5)
    assert evidence["k90"] <= 5 and len(evidence["explained_variance_ratios"]) == 25
    assert result.summary == "25 columns behave like about 5 independent directions."
    assert evidence["_figures"][0]["data"]["series"][0]["y"] == pytest.approx(
        evidence["explained_variance_ratios"]
    )


@pytest.mark.req("R-04.2")
def test_spectrum_may_fail_for_representation_only() -> None:
    rng = np.random.default_rng(6)
    line = np.outer(rng.standard_normal(1500), np.ones(15)) + 0.01 * rng.standard_normal((1500, 15))
    df = pd.DataFrame(line, columns=[f"x{i}" for i in range(15)])
    df["y"] = rng.standard_normal(1500)
    supervised = run("info.spectrum", df, task="regression", target="y")
    assert supervised.score is not None and supervised.score < 0.1
    assert supervised.severity.value == "warn"
    assert run_as("info.spectrum", df.drop(columns="y"), "representation").severity.value == "fail"


@pytest.mark.req("R-04.2")
def test_the_effective_rank_of_the_spec_as_written_is_a_setting() -> None:
    base, target = synth.make_tabular(n=2000, n_numeric=5, n_categorical=0, seed=0)
    df = synth.with_redundant(base, 20, noise=0.3)
    ours = run("info.spectrum", df, task="classification", target=target)
    written = run(
        "info.spectrum",
        df,
        task="classification",
        target=target,
        config={"information": {"erank_from": "singular_values"}},
    )
    assert written.evidence["effective_rank_of"] == "singular_values"
    assert written.evidence["effective_rank"] > ours.evidence["effective_rank"] + 2


# info.noise_floor


@pytest.mark.req("R-04.2", "R-04.3")
def test_noise_has_no_direction_above_the_noise_floor() -> None:
    # The test is made at the 5% level, so now and then noise passes it: 2 of 40 seeds.
    found = [
        run_as("info.noise_floor", gaussian(2000, d=10, seed=seed), "clustering")
        for seed in range(20)
    ]
    assert sum(r.evidence["k_signal"] == 0 for r in found[:5]) >= 4  # as SPEC-04 puts it
    assert sum(r.evidence["k_signal"] == 0 for r in found) >= 18
    assert max(r.evidence["k_signal"] for r in found) <= 1
    quiet = next(r for r in found if r.evidence["k_signal"] == 0)
    assert quiet.severity.value == "fail" and quiet.score == 0.0
    assert quiet.summary.startswith("No shared structure beyond noise")
    assert quiet.evidence["k_marchenko_pastur"] == 0
    assert quiet.evidence["n_permutations"] == 20
    assert len(quiet.evidence["permutation_thresholds"]) == 10


@pytest.mark.req("R-04.2", "R-04.3")
def test_three_factors_are_found() -> None:
    found = [run_as("info.noise_floor", factors(seed=seed), "representation") for seed in range(5)]
    assert sum(r.evidence["k_signal"] == 3 for r in found) >= 4
    assert all(r.evidence["k_marchenko_pastur"] == 3 for r in found)
    first = found[0]
    assert first.score == 1.0 and first.evidence["signal_share"] > 0.6
    assert first.summary.startswith("3 directions carry structure beyond noise")


@pytest.mark.req("R-04.2")
def test_noise_floor_informs_and_has_no_score_for_prediction() -> None:
    df = gaussian(1500, d=6)
    df["y"] = np.random.default_rng(7).standard_normal(1500)
    for options in ({"task": "regression", "target": "y"}, {}):
        result = run("info.noise_floor", df, **options)
        assert result.score is None and result.severity.value == "info"


@pytest.mark.req("R-04.2")
def test_one_column_alone_has_no_shared_structure_to_look_for() -> None:
    rng = np.random.default_rng(18)
    df = pd.DataFrame({"gate": rng.choice(list("abcdefgh"), size=800)})
    for check in ("info.spectrum", "info.noise_floor"):
        result = run(check, df)
        assert result.skipped_reason == "needs at least two numeric or category feature columns"


@pytest.mark.req("R-04.2")
def test_the_columns_of_one_category_stay_together_when_shuffled() -> None:
    rng = np.random.default_rng(8)
    df = pd.DataFrame({f"c{i}": rng.choice(list("abcdef"), size=3000) for i in range(6)})
    result = run_as("info.noise_floor", df, "clustering")
    # Six independent category columns share nothing, whatever the structure inside each.
    assert result.evidence["k_signal"] == 0


# info.conditioning


@pytest.mark.req("R-04.2")
def test_an_exact_copy_makes_the_features_singular() -> None:
    df = gaussian(1500, d=5)
    df["copy"] = df["x2"]
    df["total"] = df["x0"] + df["x1"]
    df["y"] = df["x0"] + np.random.default_rng(9).standard_normal(1500)
    result = run("info.conditioning", df, task="regression", target="y")
    assert result.score == 0.0 and result.evidence["singular"] is True
    assert result.evidence["condition_number"] is None
    assert "infinite" in result.evidence["condition_number_note"]
    assert result.evidence["dependency_sets"] == [["copy", "x2"], ["total", "x0", "x1"]]
    listed = {entry["feature"] for entry in result.evidence["high_vif"]}
    assert listed == {"copy", "x2", "total", "x0", "x1"}
    assert "exact combinations" in result.summary
    assert result.severity is Severity.WARN  # it warns and never fails (proposal 0035)


@pytest.mark.req("R-04.2")
def test_repeated_columns_alone_do_not_turn_go_into_caution() -> None:
    from surveyor import survey

    rng = np.random.default_rng(21)
    df = gaussian(3000, d=6, seed=21)
    df["y"] = (df["x0"] + df["x1"] + 0.5 * rng.standard_normal(3000) > 0).astype(int)
    plain = survey(df, task="classification", target="y")
    df["x0_in_cents"] = df["x0"] * 100
    copied = survey(df, task="classification", target="y")
    found = {r.check_id: r for r in copied.results}
    assert found["info.conditioning"].score == 0.0
    assert found["info.conditioning"].severity is Severity.WARN
    assert "info.conditioning" not in copied.overall.held_back_by
    assert copied.overall.verdict == plain.overall.verdict


@pytest.mark.req("R-04.2")
def test_independent_columns_are_well_conditioned() -> None:
    df = gaussian(3000, d=8)
    df["y"] = df["x0"] + np.random.default_rng(10).standard_normal(3000)
    result = run("info.conditioning", df, task="regression", target="y")
    assert result.evidence["condition_number"] < 5 and result.score == 1.0
    assert result.evidence["high_vif"] == [] and result.evidence["max_vif"] < 1.1
    assert result.recommendations == []


@pytest.mark.req("R-04.2")
def test_near_copies_raise_the_condition_number_and_the_vif() -> None:
    base, target = synth.make_tabular(n=2000, n_numeric=5, n_categorical=0, seed=0)
    ladder = [
        synth.with_redundant(base, 3, noise=noise) for noise in (0.05, 0.03, 0.02, 0.01, 0.005)
    ]
    found = [run("info.conditioning", df, task="classification", target=target) for df in ladder]
    numbers = [r.evidence["condition_number"] for r in found]
    assert numbers == sorted(numbers) and numbers[-1] > 100
    scores = [r.score for r in found]
    assert ladder_correlation([s for s in scores if s is not None]) <= -0.9
    worst = found[-1]
    assert {"redundant_0", "x0"} <= {entry["feature"] for entry in worst.evidence["high_vif"]}
    assert "Tree models are largely unaffected" in worst.recommendations[0]


@pytest.mark.req("R-04.2")
def test_conditioning_needs_two_numeric_features() -> None:
    df = pd.DataFrame({"x": np.arange(200.0), "c": list("ab") * 100, "y": np.arange(200.0) % 7})
    result = run("info.conditioning", df, task="regression", target="y")
    assert result.skipped_reason == "needs at least two numeric feature columns"


# Mutual information


@pytest.mark.req("R-04.2")
def test_the_estimators_give_what_scikit_learn_gives() -> None:
    rng = np.random.default_rng(11)
    n = 3000
    x = rng.standard_normal((n, 5))
    x[:, 3] = rng.integers(0, 4, size=n)
    x[:, 4] = np.exp(x[:, 0] + 0.2 * rng.standard_normal(n))
    discrete = np.array([False, False, False, True, False])
    y = 0.7 * x[:, 0] + 0.6 * (x[:, 3] == 2) + 0.7 * rng.standard_normal(n)
    classes = np.digitize(y, [-0.5, 0.8])
    ours = knn_mi.estimate(x, discrete, y, False, seed=0)
    theirs = mutual_info_regression(x, y, discrete_features=discrete, n_neighbors=3, random_state=0)
    np.testing.assert_allclose(ours, theirs, atol=2e-3)
    ours = knn_mi.estimate(x, discrete, classes, True, seed=0)
    theirs = mutual_info_classif(
        x, classes, discrete_features=discrete, n_neighbors=3, random_state=0
    )
    np.testing.assert_allclose(ours, theirs, atol=2e-3)
    assert ours[0] > 0.15 and ours[1] < 0.02 and ours[3] > 0.01


@pytest.mark.req("R-04.2")
def test_mutual_information_of_normal_columns_matches_the_formula() -> None:
    rng = np.random.default_rng(12)
    n = 8000
    for rho in (0.0, 0.5, 0.9):
        x = rng.standard_normal(n)
        y = rho * x + np.sqrt(1 - rho**2) * rng.standard_normal(n)
        found = knn_mi.mi_continuous(x, y)
        assert found == pytest.approx(-0.5 * np.log(1 - rho**2), abs=0.03)
        assert linfoot(found) == pytest.approx(rho, abs=0.05)


@pytest.mark.req("R-04.2")
def test_a_column_does_not_depend_on_its_company() -> None:
    rng = np.random.default_rng(13)
    x = np.round(rng.standard_normal((1500, 6)), 1)  # ties, which the noise has to break
    y = x[:, 0] + rng.standard_normal(1500)
    discrete = np.zeros(6, dtype=bool)
    together = knn_mi.estimate(x, discrete, y, False, seed=3)
    alone = knn_mi.estimate(x[:, [4]], discrete[[4]], y, False, seed=3, columns=np.array([4]))
    assert alone[0] == together[4]
    assert not np.array_equal(together, knn_mi.estimate(x, discrete, y, False, seed=4))


@pytest.mark.req("R-04.2")
def test_counts_within_a_distance_are_exact() -> None:
    rng = np.random.default_rng(14)
    values = np.round(rng.standard_normal(400) * 1e6 + 1e9, 1)  # large numbers, many ties
    radius = np.abs(rng.standard_normal(400)) * 1e5
    radius[:50] = np.abs(values[:50] - values[50:100])  # a value exactly on the edge
    found = knn_mi.count_within(np.sort(values), values, radius)
    expected = (np.abs(values[None, :] - values[:, None]) <= radius[:, None]).sum(axis=1)
    np.testing.assert_array_equal(found, expected)
    ordered = np.sort(values)
    by_hand = np.sort(np.abs(ordered[None, :] - ordered[:, None]), axis=1)[:, 3]
    np.testing.assert_array_equal(knn_mi.kth_distance_sorted(ordered, 3), by_hand)


@pytest.mark.req("R-04.2")
def test_discrete_mutual_information() -> None:
    rng = np.random.default_rng(15)
    a = rng.integers(0, 4, size=5000)
    assert discrete_mi(a, a) == pytest.approx(np.log(4), abs=0.01)
    assert discrete_mi(a, rng.integers(0, 4, size=5000)) < 0.002
    assert knn_mi.mi_discrete(a, a) == pytest.approx(np.log(4), abs=0.01)
    assert knn_mi.mi_mixed(rng.standard_normal(5000), a) < 0.01


# info.relevance


@pytest.mark.req("R-04.2", "R-04.3")
def test_relevance_tells_real_features_from_noise() -> None:
    base, target = synth.make_tabular(n=3000, n_numeric=4, n_categorical=0, signal=2.0, seed=1)
    flagged, total = 0, 0
    for seed in range(3):
        df = synth.with_noise_features(base, 20, seed=seed)
        result = run(
            "info.relevance", df, task="classification", target=target, config={"seed": seed}
        )
        ctx_relevant = {
            entry["feature"] for entry in result.evidence["top_features"] if entry["relevant"]
        }
        flagged += sum(name.startswith("noise_") for name in ctx_relevant)
        total += 20
        strong = [e for e in result.evidence["top_features"] if not e["feature"].startswith("n")]
        assert sum(e["relevant"] for e in strong) >= 3
        assert result.evidence["n_features"] == 24
    assert flagged / total <= 0.10


@pytest.mark.req("R-04.2", "R-04.3")
def test_relevance_reports_its_numbers_with_an_interval() -> None:
    base, target = synth.make_tabular(n=3000, n_numeric=4, n_categorical=2, signal=2.0, seed=1)
    result = run("info.relevance", base, task="classification", target=target)
    evidence = result.evidence
    top = evidence["top_features"]
    assert [e["mi_nats"] for e in top] == sorted((e["mi_nats"] for e in top), reverse=True)
    for entry in top:
        low, high = entry["mi_interval_90"]
        assert 0 <= low <= high
        assert 0 <= entry["information_coefficient"] < 1
        assert 0 <= entry["uncertainty_coefficient"] <= 1
    best = top[0]
    assert best["relevant"] and best["mi_interval_90"][0] < best["mi_nats"]
    assert best["mi_interval_90"][1] > best["mi_nats"] > 0.05
    assert evidence["max_information_coefficient"] == best["information_coefficient"]
    assert evidence["target_entropy_nats"] == pytest.approx(np.log(2), abs=0.01)
    assert evidence["interval_method"] == "half" and evidence["unit"] == "nats"
    assert evidence["n_relevant"] == round(evidence["relevant_share"] * evidence["n_features"])


@pytest.mark.req("R-04.3")
def test_a_bootstrap_reads_information_into_noise() -> None:
    """Why the interval comes from half samples (proposal 0030)."""
    df = gaussian(2000, d=3)
    df["y"] = np.random.default_rng(16).standard_normal(2000)
    task = TaskSpec(type=TaskType.REGRESSION, target="y")
    half = relevance(context(df, task))
    boot = relevance(context(df, task, information={"resample": "bootstrap"}))
    assert half is not None and boot is not None
    assert max(high for _, high in half.intervals.values()) < 0.05
    assert min(low for low, _ in boot.intervals.values()) > 0.5  # nats, out of nothing
    assert not half.relevant.any() or half.relevant.sum() <= 1


@pytest.mark.req("R-04.3")
def test_the_threshold_of_twenty_shuffles_is_the_largest_of_them() -> None:
    """An interpolated percentile lies just above the second largest value, and then data
    without any relation passes about twice as often as the 5% the test stands for."""
    from surveyor.information.mi import shuffle_threshold

    values = np.random.default_rng(19).random((20, 4))
    np.testing.assert_array_equal(shuffle_threshold(values), values.max(axis=0))
    assert (np.percentile(values, 95, axis=0) < values.max(axis=0)).all()
    hundred = np.arange(100.0).reshape(100, 1)
    assert shuffle_threshold(hundred)[0] == 95.0


@pytest.mark.req("R-04.2")
def test_relevance_stops_early_without_changing_the_answer() -> None:
    base, target = synth.make_tabular(n=1500, n_numeric=3, n_categorical=1, seed=2)
    df = synth.with_noise_features(base, 6)
    found = relevance(context(df, TaskSpec(type=TaskType.CLASSIFICATION, target=target)))
    assert found is not None
    # A feature with all its shuffles has a threshold; one that was dropped early is not relevant.
    assert np.isnan(found.threshold[~found.relevant]).any()
    assert not np.isnan(found.threshold[found.relevant]).any()
    assert (found.mi[found.relevant] > found.threshold[found.relevant]).all()


@pytest.mark.req("R-04.2")
def test_relevance_falls_as_labels_get_noisier() -> None:
    base, target = synth.make_tabular(n=3000, n_numeric=4, n_categorical=0, signal=3.0, seed=3)
    ladder = [synth.with_label_noise(base, target, rate) for rate in (0.0, 0.1, 0.2, 0.3, 0.4)]
    for check in ("info.relevance", "info.target_information"):
        scores = [run(check, df, task="classification", target=target).score for df in ladder]
        assert ladder_correlation([s for s in scores if s is not None]) <= -0.9, (check, scores)
        assert scores[0] is not None and scores[-1] is not None and scores[0] > scores[-1] + 0.2


# info.redundancy


@pytest.mark.req("R-04.2")
def test_copies_are_grouped_with_their_source() -> None:
    base, target = synth.make_tabular(n=2000, n_numeric=4, n_categorical=1, seed=4)
    df = synth.with_redundant(base, 4)
    df["c0_again"] = df["c0"].map(lambda level: f"copy of {level}")
    result = run("info.redundancy", df, task="classification", target=target)
    groups = [sorted(group) for group in result.evidence["groups"]]
    for i in range(4):
        assert [f"redundant_{i}", f"x{i}"] in groups
    assert ["c0", "c0_again"] in groups
    assert result.evidence["n_groups"] == 5 and result.evidence["share_in_groups"] == 1.0
    assert result.score == 0.0 and result.severity.value == "warn"  # never worse than a warning
    assert result.evidence["selected_by"] == "relevance"
    ranking = result.evidence["mrmr_ranking"]
    # A source and its copy tell the same about the target: the ranking takes one, then others.
    first_four = {name.replace("redundant_", "x") for name in ranking[:4]}
    assert len(first_four) >= 3


@pytest.mark.req("R-04.2")
def test_a_copy_of_a_yes_no_column_needs_the_share_of_entropy() -> None:
    """Proposal 0031: Linfoot's coefficient of a perfect copy of a yes/no column is 0.87."""
    rng = np.random.default_rng(17)
    n = 2000
    df = pd.DataFrame({"x": rng.standard_normal(n), "flag": rng.random(n) < 0.5})
    df["flag_again"] = np.where(df["flag"], "yes", "no")
    df["y"] = df["x"] + rng.standard_normal(n)
    ours = run("info.redundancy", df, task="regression", target="y")
    assert ours.evidence["groups"] == [["flag", "flag_again"]]
    written = run(
        "info.redundancy",
        df,
        task="regression",
        target="y",
        config={"information": {"discrete_strength": "linfoot"}},
    )
    assert written.evidence["groups"] == []
    assert written.evidence["strongest_pairs"][0]["strength"] == pytest.approx(0.866, abs=0.01)


@pytest.mark.req("R-04.2")
def test_independent_features_do_not_repeat_each_other() -> None:
    base, target = synth.make_tabular(n=2000, n_numeric=5, n_categorical=2, seed=5)
    result = run("info.redundancy", base, task="classification", target=target)
    assert result.score == 1.0 and result.evidence["groups"] == []
    assert result.summary == "None of the 7 features repeats another one."
    unsupervised = run_as("info.redundancy", base.drop(columns=target), "clustering")
    assert unsupervised.evidence["selected_by"] == "spread"
    assert "mrmr_ranking" not in unsupervised.evidence


# info.target_information


@pytest.mark.req("R-04.2", "R-04.4")
def test_target_information_uses_the_predictions_of_target_signal() -> None:
    strong, target = synth.make_tabular(n=2000, n_numeric=5, signal=6.0, seed=6)
    result = run("info.target_information", strong, task="classification", target=target)
    evidence = result.evidence
    assert evidence["fraction_explained"] >= 0.5 and result.score == 1.0
    assert evidence["target_entropy_bits"] == pytest.approx(1.0, abs=0.01)
    assert evidence["information_lower_bound_bits"] == pytest.approx(
        evidence["target_entropy_bits"] - evidence["cross_entropy_bits"], abs=1e-5
    )
    assert "bits of uncertainty in the target" in result.summary

    random = synth.with_random_labels(strong, target)
    nothing = run("info.target_information", random, task="classification", target=target)
    assert nothing.evidence["fraction_explained"] < 0.03
    assert nothing.score is not None and nothing.score <= 0.2

    alone = survey(
        strong,
        task="classification",
        target=target,
        config={"enabled": ["info.target_information"]},
    ).results[0]
    assert alone.skipped_reason is not None and "target.signal" in alone.skipped_reason


@pytest.mark.req("R-04.2")
def test_calibration_takes_out_a_model_that_is_too_sure() -> None:
    """Proposal 0034: a few confident misses must not hide what the model knows."""
    df, target = synth.make_tabular(n=600, n_numeric=5, signal=2.0, seed=11)
    ours = run("info.target_information", df, task="classification", target=target).evidence
    written = run(
        "info.target_information",
        df,
        task="classification",
        target=target,
        config={"information": {"calibrate_predictions": False}},
    ).evidence
    assert ours["calibrated"] is True and written["calibrated"] is False
    assert ours["cross_entropy_as_predicted_bits"] == pytest.approx(written["cross_entropy_bits"])
    assert ours["temperature"] > 1.2
    assert ours["fraction_explained"] > written["fraction_explained"] + 0.03
    assert "temperature" not in written


@pytest.mark.req("R-04.2")
def test_tempering_goes_from_the_prediction_to_the_baseline() -> None:
    from surveyor.checks.information.target_information import tempered

    p = np.array([[0.99, 0.01], [0.2, 0.8]])
    b = np.array([[0.7, 0.3], [0.7, 0.3]])
    np.testing.assert_allclose(tempered(p, b, 1.0), p, atol=1e-12)
    np.testing.assert_allclose(tempered(p, b, 1e9), b, atol=1e-6)
    middle = tempered(p, b, 3.0)
    assert 0.7 < middle[0, 0] < 0.99 and 0.3 < middle[1, 1] < 0.8
    np.testing.assert_allclose(middle.sum(axis=1), 1.0)


@pytest.mark.req("R-04.4")
def test_target_information_fits_no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    df, target = synth.make_tabular(n=800, n_numeric=4, seed=7)
    calls = []
    from surveyor.models import cv

    original = cv.cross_validate

    def counted(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(cv, "cross_validate", counted)
    survey(
        df,
        task="classification",
        target=target,
        config={"enabled": ["target.signal", "info.target_information"]},
    )
    assert len(calls) == 1


@pytest.mark.req("R-04.2")
def test_target_information_for_a_number() -> None:
    df, target = synth.make_tabular(n=2000, n_numeric=5, task="regression", signal=3.0, seed=8)
    result = run("info.target_information", df, task="regression", target=target)
    evidence = result.evidence
    r2 = 1 - evidence["mse_out_of_fold"] / evidence["target_variance"]
    assert evidence["fraction_explained"] == pytest.approx(r2, abs=1e-5) and r2 > 0.5
    bits = 0.5 * np.log2(evidence["target_variance"] / evidence["mse_out_of_fold"])
    assert evidence["information_lower_bound_bits"] == pytest.approx(bits, abs=1e-4)


# The whole family


@pytest.mark.req("R-04.2")
def test_the_information_category_counts_in_the_overall_score() -> None:
    df, target = synth.make_tabular(n=1500, n_numeric=5, seed=9)
    report = survey(df, task="classification", target=target)
    found = {r.check_id: r for r in report.results if r.check_id.startswith("info.")}
    assert sorted(found) == CHECKS and not any(r.error for r in found.values())
    category = report.category_scores["information"]
    assert category.weight == 0.20 and category.n_checks == 5  # the noise floor only informs
    assert report.rubric is not None
    weights = {name: report.rubric.checks[name] for name in CHECKS}
    assert weights["info.conditioning"] == weights["info.spectrum"] == 0.5
    assert weights["info.redundancy"] == 0.5 and weights["info.relevance"] == 1.0
    assert report.rubric_version == "1.4.0"


@pytest.mark.req("R-04.2")
def test_results_repeat_exactly() -> None:
    df, target = synth.make_tabular(n=1200, n_numeric=5, seed=10)
    df = synth.with_redundant(df, 2)
    config = {"enabled": [*CHECKS, "target.signal"]}
    first = survey(df, task="classification", target=target, config=config)
    second = survey(df, task="classification", target=target, config=config)
    for a, b in zip(first.results, second.results, strict=True):
        assert (a.score, a.summary, a.evidence) == (b.score, b.summary, b.evidence), a.check_id


@pytest.mark.slow
@pytest.mark.req("R-04.5")
@pytest.mark.parametrize("task", ["classification", "regression"])
def test_fifty_thousand_rows_by_a_hundred_features_take_under_a_minute(task: str) -> None:
    df, target = synth.make_tabular(n=50_000, n_numeric=80, n_categorical=20, task=task, seed=0)
    config = {"enabled": [*CHECKS, "target.signal"]}
    start = time.perf_counter()
    report = survey(df, task=task, target=target, config=config)
    assert time.perf_counter() - start < 600  # the whole run, with the model of target.signal
    spent = sum(r.runtime_s for r in report.results if r.category == "information")
    assert not any(r.error for r in report.results)
    assert spent < 60, {r.check_id: round(r.runtime_s, 1) for r in report.results}
