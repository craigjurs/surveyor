"""Matrix products that do not depend on the BLAS library of the machine (ADR-0021)."""

from __future__ import annotations

import numpy as np
import pytest

import surveyor
import surveyor.api
from surveyor.core.linalg import blas_is_sound, product
from surveyor.testing import synth


@pytest.mark.req("R-00.18")
@pytest.mark.parametrize("shape", [(3000, 5, 256), (16384, 7, 256), (40, 3, 2), (1, 1, 1)])
def test_product_is_the_matrix_product(shape: tuple[int, int, int]) -> None:
    n, d, m = shape
    rng = np.random.default_rng(n)
    a, b = rng.standard_normal((n, d)), rng.standard_normal((d, m))
    slow = np.array(
        [[sum(a[i, j] * b[j, k] for j in range(d)) for k in range(m)] for i in range(min(n, 5))]
    )
    assert product(a, b).shape == (n, m)
    assert product(a, b)[:5] == pytest.approx(slow, abs=1e-12)


@pytest.mark.req("R-00.18")
def test_product_takes_flags_and_whole_numbers() -> None:
    flags = np.array([[True, False], [True, True], [False, True]])
    counts = np.array([[1, 2, 3], [4, 5, 6], [7, 8, 9]])
    assert product(flags.T, counts).tolist() == [[5.0, 7.0, 9.0], [11.0, 13.0, 15.0]]
    assert product(flags.T, counts).dtype == np.float64


@pytest.mark.req("R-00.18")
def test_the_check_of_the_blas_library_runs() -> None:
    """On a machine with a faulty OpenBLAS kernel this is False, and the tests above still hold."""
    assert blas_is_sound() in (True, False)


@pytest.mark.req("R-00.39")
def test_a_survey_warns_on_a_machine_that_multiplies_wrongly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    df, _ = synth.make_tabular(n=400, n_numeric=4, seed=0)
    kwargs = {"task": "classification", "target": "target"}
    sound = surveyor.survey(df, **kwargs)
    assert not any("multiplies matrices wrongly" in text for text in sound.dataset.warnings)
    monkeypatch.setattr("surveyor.api.blas_is_sound", lambda: False)
    faulty = surveyor.survey(df, **kwargs)
    (warning,) = [t for t in faulty.dataset.warnings if "multiplies matrices wrongly" in t]
    assert f"NumPy {np.__version__}" in warning and "OPENBLAS_CORETYPE=SKYLAKEX" in warning
    before = {r.check_id: r for r in sound.results}
    for result in faulty.results:
        same = before[result.check_id]
        assert result.score == same.score, result.check_id  # Surveyor's own numbers hold
        if result.check_id in surveyor.api.MODEL_CHECKS and result.score is not None:
            assert result.confidence == min(same.confidence, 0.5), result.check_id
        else:
            assert result.confidence == same.confidence, result.check_id
    assert faulty.overall.confidence < sound.overall.confidence
    assert "multiplies matrices wrongly" in surveyor.digest(faulty).to_markdown()
