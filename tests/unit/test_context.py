from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from surveyor.config import SurveyConfig
from surveyor.core.context import SharedCache, SurveyContext
from surveyor.core.rng import child_generator, make_rng_for
from surveyor.core.task import TaskSpec
from surveyor.profile import infer_schema


def context(df: pd.DataFrame, task: TaskSpec | None = None, seed: int = 0) -> SurveyContext:
    return SurveyContext(
        data=df,
        task=task or TaskSpec(),
        config=SurveyConfig(),
        schema=infer_schema(df),
        rng_for=make_rng_for(seed),
    )


@pytest.mark.req("R-00.12")
def test_requirements(small: pd.DataFrame) -> None:
    df = small.assign(flag=[True, False] * 2, when=pd.Timestamp("2026-01-01"))
    ctx = context(df, TaskSpec(target="c", text=["c"]))
    met = ["numeric>=2", "categorical>=2", "rows>=4", "target", "text"]
    assert [r for r in met if not ctx.meets(r)] == []
    unmet = ["numeric>=3", "categorical>=3", "rows>=5", "time"]
    assert [r for r in unmet if ctx.meets(r)] == []
    assert not context(df, TaskSpec(target="gone")).meets("target")
    with pytest.raises(ValueError, match="unknown requirement"):
        ctx.meets("numeric>2")


def test_sample_is_repeatable_and_keeps_row_order() -> None:
    df = pd.DataFrame({"x": range(100)})
    ctx = context(df)
    assert ctx.sample(100, "k") is df
    first = ctx.sample(20, "k")
    assert len(first) == first["x"].nunique() == 20
    assert first["x"].is_monotonic_increasing
    pd.testing.assert_frame_equal(first, ctx.sample(20, "k"))
    pd.testing.assert_frame_equal(first, context(df).sample(20, "k"))
    assert not first.equals(ctx.sample(20, "other"))
    assert not first.equals(context(df, seed=1).sample(20, "k"))


def test_cache_computes_once() -> None:
    cache, calls = SharedCache(), []
    for _ in range(2):
        assert cache.get_or_compute("k", lambda: calls.append(1) or "v") == "v"
    assert calls == [1]
    assert "k" in cache


@pytest.mark.req("R-00.17")
def test_streams_depend_only_on_seed_and_name() -> None:
    draws = child_generator(0, "quality.a").random(3)
    np.testing.assert_array_equal(draws, child_generator(0, "quality.a").random(3))
    assert not np.array_equal(draws, child_generator(0, "quality.b").random(3))
    assert not np.array_equal(draws, child_generator(1, "quality.a").random(3))
    # Pinned: a change here silently changes every sampled score.
    assert child_generator(0, "quality.a").integers(0, 10**9, 2).tolist() == PINNED


PINNED = [889860397, 519383380]
