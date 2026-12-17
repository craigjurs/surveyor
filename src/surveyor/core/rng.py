"""Deterministic randomness (SPEC-00 R-00.17).

``SeedSequence(seed).spawn(n)`` gives children whose ``spawn_key`` is their position, so adding a
check would shift every later stream. Here the position is replaced by a stable hash of the
stream's name. Each call returns a fresh generator at the start of that stream.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable

import numpy as np


def stable_key(name: str) -> tuple[int, ...]:
    """Four 32-bit words from the SHA-256 of ``name``. Never use ``hash()``: it is salted."""
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    return tuple(int.from_bytes(digest[i : i + 4], "big") for i in range(0, 16, 4))


def child_generator(seed: int, name: str) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=stable_key(name)))


def make_rng_for(seed: int) -> Callable[[str], np.random.Generator]:
    """The ``rng_for`` function stored on the survey context."""

    def rng_for(name: str) -> np.random.Generator:
        return child_generator(seed, name)

    return rng_for
