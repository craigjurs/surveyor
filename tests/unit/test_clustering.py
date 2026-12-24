"""The matrix that is clustered and the three clustering checks (SPEC-05 4.1 and section 7)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.datasets import load_iris

from surveyor import survey
from surveyor.clustering import matrix as cluster_matrix
from surveyor.clustering import structure
from surveyor.config import SurveyConfig
from surveyor.core.check import CheckResult, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import get_registry
from surveyor.core.rng import make_rng_for
from surveyor.core.scoring import Verdict
from surveyor.core.task import TaskSpec, TaskType
from surveyor.profile import infer_schema
from surveyor.report.models import Report
from surveyor.testing import synth
from surveyor.testing.asserts import assert_monotone

CHECKS = ["cluster.stability", "cluster.structure", "cluster.tendency"]
CLUSTERING = TaskSpec(type=TaskType.CLUSTERING)


def scan(df: pd.DataFrame, task: str = "clustering", **config: Any) -> Report:
    return survey(df, task={"type": task}, config={"enabled": CHECKS, **config})


def results(report: Report) -> dict[str, CheckResult]:
    found = {r.check_id: r for r in report.results}
    for check in CHECKS:
        assert found[check].error is None, (check, found[check].error)
    return found


def context(df: pd.DataFrame, **config: Any) -> SurveyContext:
    settings = SurveyConfig.model_validate(config)
    return SurveyContext(
        data=df,
        task=CLUSTERING,
        config=settings,
        schema=infer_schema(df, config=settings),
        rng_for=make_rng_for(settings.seed),
    )


@pytest.mark.req("R-05.1", "R-05.2")
def test_registered_checks() -> None:
    found = {c.id: c for c in get_registry() if c.id.startswith("cluster.")}
    assert sorted(found) == CHECKS
    for check in found.values():
        assert check.category == "information"
        assert check.applies_to == frozenset({TaskType.CLUSTERING, TaskType.REPRESENTATION})
        assert not check.blocking
        assert check.investigate == ("cluster-validity",)


@pytest.mark.req("R-05.1")
def test_clear_groups_are_found_in_every_seed() -> None:
    fours = 0
    for seed in range(5):
        found = results(scan(synth.make_blobs_frame(centers=4, cluster_std=0.5, seed=seed)))
        assert found["cluster.tendency"].evidence["hopkins"] >= 0.8
        assert found["cluster.stability"].evidence["mean_ari"] >= 0.8
        assert found["cluster.stability"].evidence["k"] == 4
        assert {found[check].score for check in CHECKS} == {1.0}
        fours += found["cluster.structure"].evidence["k_gap"] == 4
    assert fours >= 4


@pytest.mark.req("R-05.1")
@pytest.mark.parametrize("seed", range(3))
def test_data_without_groups_is_called_that(seed: int) -> None:
    report = scan(synth.make_uniform_frame(seed=seed))
    found = results(report)
    assert 0.4 <= found["cluster.tendency"].evidence["hopkins"] <= 0.6
    assert found["cluster.tendency"].score == 0.0
    shape = found["cluster.structure"]
    assert shape.evidence["k_gap"] == 1
    assert shape.score is not None
    assert shape.score <= 0.4
    assert "finds one group" in shape.summary
    steady = found["cluster.stability"]
    assert steady.score is not None
    assert steady.score <= 0.4  # a split of data without groups is not a finding, however steady
    assert steady.evidence["capped_for_one_group"] is True
    assert steady.evidence["k_from"] == "silhouette"
    assert report.overall.verdict is not Verdict.GO


@pytest.mark.req("R-05.1")
def test_blurrier_groups_score_lower() -> None:
    ladder = [synth.make_blobs_frame(cluster_std=std) for std in (0.3, 1.2, 1.8, 2.4, 3.0)]
    assert_monotone("cluster.structure", ladder, task=CLUSTERING)
    assert_monotone("cluster.tendency", ladder, task=CLUSTERING, min_spearman=0.8)


@pytest.mark.req("R-05.1")
def test_the_three_counts_and_how_far_they_agree() -> None:
    found = results(scan(synth.make_blobs_frame(seed=0)))["cluster.structure"]
    evidence = found.evidence
    assert (evidence["k_gap"], evidence["k_silhouette"], evidence["k_bic"]) == (4, 4, 4)
    assert evidence["methods_agreeing"] == 3
    assert found.confidence == 1.0
    assert "4 groups" in found.summary
    table = evidence["per_k"]
    assert [row["k"] for row in table] == list(range(1, 11))
    assert table[0]["silhouette"] is None  # one group has no silhouette
    assert max(table[1:], key=lambda row: row["silhouette"])["k"] == 4
    assert min(table, key=lambda row: row["bic"])["k"] == 4
    assert evidence["n_reference_sets"] == 10
    assert evidence["_figures"][0]["kind"] == "line"
    fewer = results(scan(synth.make_blobs_frame(seed=0), clustering={"k_max": 5}))
    assert len(fewer["cluster.structure"].evidence["per_k"]) == 5


@pytest.mark.req("R-05.1")
def test_iris_has_two_or_three_groups() -> None:
    iris = load_iris(as_frame=True).data
    report = scan(iris)
    found = results(report)
    assert found["cluster.structure"].evidence["k_gap"] in (2, 3)
    assert found["cluster.tendency"].evidence["hopkins"] > 0.75
    assert found["cluster.stability"].evidence["mean_ari"] > 0.7
    assert report.task.type is TaskType.CLUSTERING


@pytest.mark.req("R-05.1", "R-05.2")
def test_the_representation_task_runs_the_same_checks() -> None:
    found = results(scan(synth.make_blobs_frame(seed=1), task="representation"))
    assert {found[check].severity for check in CHECKS} == {Severity.PASS}


@pytest.mark.req("R-05.2")
def test_other_tasks_skip_the_checks_and_the_rubrics_weigh_them_as_information() -> None:
    frame, _ = synth.make_tabular(n=300, seed=0)
    report = survey(frame, task="classification", target="target")
    assert {results(report)[check].severity for check in CHECKS} == {Severity.SKIPPED}
    groups = scan(synth.make_blobs_frame(n=400, seed=1))
    assert groups.category_scores["information"].weight > 0
    assert groups.category_scores["information"].n_checks >= 3


@pytest.mark.req("R-05.1")
def test_text_categories_take_part() -> None:
    frame = synth.make_blobs_frame(n=900, n_features=3, centers=3, seed=0)
    rng = np.random.default_rng(0)
    side = frame["x0"] > frame["x0"].median()
    words = np.where(side, "north", "south")
    flip = rng.random(len(frame)) < 0.02
    frame["region"] = np.where(flip, np.where(side, "south", "north"), words)
    numbers_only = context(frame.drop(columns="region"))
    mixed = context(frame)
    assert cluster_matrix.build(numbers_only).source == "coverage_space"
    built = cluster_matrix.build(mixed)
    assert built.source == "famd"
    assert built.x.shape[0] == len(frame)
    found = results(scan(frame))
    assert found["cluster.tendency"].evidence["matrix"] == "famd"
    assert found["cluster.structure"].evidence["k_gap"] >= 2
    assert found["cluster.tendency"].evidence["hopkins"] >= 0.8


@pytest.mark.req("R-05.1")
def test_too_little_to_cluster_is_skipped_with_a_reason() -> None:
    small = scan(synth.make_blobs_frame(n=30))
    assert {r.severity for r in small.results if r.check_id in CHECKS} == {Severity.SKIPPED}
    words = pd.DataFrame({"note": [f"text {i} about something" for i in range(300)]})
    for found in scan(words).results:
        if found.check_id in CHECKS:
            assert found.severity is Severity.SKIPPED
            assert found.skipped_reason


def test_hopkins_by_hand() -> None:
    ctx = context(synth.make_uniform_frame(n=2000, n_features=3))
    built = cluster_matrix.build(ctx)
    flat = structure.hopkins(built, np.random.default_rng(0))
    assert flat is not None
    assert flat["hopkins"] == pytest.approx(0.5, abs=0.05)
    assert flat["n_repeats"] == 10
    assert flat["n_probes"] == 200  # a tenth of the rows, 500 at most
    again = structure.hopkins(built, np.random.default_rng(0))
    assert again == flat
    tight = cluster_matrix.build(context(synth.make_blobs_frame(n=2000, n_features=3)))
    assert structure.hopkins(tight, np.random.default_rng(0))["hopkins"] > 0.95
    inside = structure.probes_inside(built, 64, np.random.default_rng(0))
    assert inside.shape == (64, built.x.shape[1])
    assert ((inside >= built.lo) & (inside <= built.hi)).all()


def test_the_gap_statistic_can_say_one_group() -> None:
    built = cluster_matrix.build(context(synth.make_uniform_frame(n=600, n_features=2)))
    found = structure.find_structure(built, k_max=6, n_reference=10, rng=np.random.default_rng(0))
    assert found.k_gap == 1
    assert found.ks == [1, 2, 3, 4, 5, 6]
    assert len(found.gap) == len(found.gap_se) == 6
    assert all(a > b for a, b in zip(found.inertia, found.inertia[1:], strict=False))
    reference = structure.uniform_in_envelope(built, 500, np.random.default_rng(0))
    assert reference.shape == (500, 2)
    assert built.envelope.contains(reference).all()


def test_stability_by_hand() -> None:
    tight = cluster_matrix.build(context(synth.make_blobs_frame(n=800, centers=3, seed=2)))
    steady = structure.stability(tight, k=3, pairs=10, rng=np.random.default_rng(0))
    assert steady["mean_ari"] > 0.99
    assert steady["n_pairs"] == 10
    flat = cluster_matrix.build(context(synth.make_uniform_frame(n=800, n_features=5)))
    loose = structure.stability(flat, k=7, pairs=10, rng=np.random.default_rng(0))
    assert loose["mean_ari"] < 0.6
    assert loose["min_ari"] <= loose["mean_ari"]


@pytest.mark.req("R-05.1")
def test_results_repeat_with_the_same_seed() -> None:
    frame = synth.make_blobs_frame(cluster_std=2.0, seed=3)
    first, second = results(scan(frame)), results(scan(frame))
    for check in CHECKS:
        assert first[check].score == second[check].score
        assert first[check].evidence == second[check].evidence


@pytest.mark.slow
def test_a_large_table_is_clustered_on_a_sample_in_reasonable_time() -> None:
    import time

    frame = synth.make_blobs_frame(n=200_000, n_features=8, seed=0)
    start = time.perf_counter()
    found = results(scan(frame))
    assert time.perf_counter() - start < 120
    assert found["cluster.structure"].evidence["k_gap"] == 4
    assert found["cluster.stability"].evidence["n_rows_clustered"] == 10_000
