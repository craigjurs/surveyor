"""Matrix products that do not go through the BLAS library (ADR-0021).

NumPy hands ``a @ b`` to OpenBLAS. The OpenBLAS inside the NumPy 1.23.5 wheel returns wrong
products on processors it takes for Cooper Lake (measured on an Intel Xeon 6973P), and Surveyor
allows that NumPy. ``np.einsum`` without ``optimize`` uses NumPy's own loops.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray


def product(a: NDArray[Any], b: NDArray[Any]) -> NDArray[np.float64]:
    """``a @ b`` for two matrices, as float64."""
    left = np.ascontiguousarray(a, dtype=np.float64)
    right = np.ascontiguousarray(b, dtype=np.float64)
    out: NDArray[np.float64] = np.einsum("ij,jk->ik", left, right, optimize=False)
    return out


_sound: bool | None = None


def matmul(a: NDArray[Any], b: NDArray[Any]) -> NDArray[np.float64]:
    """``a @ b`` through the fast library where that library is right, and through
    :func:`product` where it is not. For products too large for the slow way."""
    global _sound
    if _sound is None:
        _sound = blas_is_sound()
    if not _sound:
        return product(a, b)
    out: NDArray[np.float64] = np.asarray(a, dtype=np.float64) @ np.asarray(b, dtype=np.float64)
    return out


def blas_is_sound() -> bool:
    """Whether ``a @ b`` of this NumPy agrees with :func:`product` on a small example."""
    rng = np.random.default_rng(0)
    a, b = rng.standard_normal((3000, 5)), rng.standard_normal((5, 256))
    return bool(np.abs(a @ b - product(a, b)).max() < 1e-9)
