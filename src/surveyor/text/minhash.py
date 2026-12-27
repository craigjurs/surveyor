"""Near copies with MinHash and locality-sensitive hashing (SPEC-06 4.4)."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

PERMUTATIONS = 128
BANDS = 32
ROWS = 4
SHINGLE_WORDS = 5
PRIME = (1 << 61) - 1
_MASK31 = np.uint64((1 << 31) - 1)
_MASK30 = np.uint64((1 << 30) - 1)
_MASK61 = np.uint64(PRIME)
_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)
_SPACE = re.compile(r"\s+")
_CHUNK = 20_000
"""Shingles whose 128 values are worked out at one time: about 20 MB."""

Signatures = npt.NDArray[np.uint64]


def normalise(text: str) -> str:
    """Lower case, one Unicode form, single spaces and no punctuation."""
    folded = unicodedata.normalize("NFKC", text).lower()
    return _SPACE.sub(" ", _PUNCTUATION.sub(" ", folded)).strip()


def text_hash(text: str) -> bytes:
    """The same bytes for two texts that differ only in case, spacing or punctuation."""
    return hashlib.blake2b(normalise(text).encode("utf-8", "replace"), digest_size=16).digest()


def stable_hash(shingle: str) -> int:
    """64 bits that are the same in every process. Python's own ``hash`` is not."""
    digest = hashlib.blake2b(shingle.encode("utf-8", "replace"), digest_size=8).digest()
    return int.from_bytes(digest, "little")


def shingles(text: str) -> set[int]:
    """The hashes of the runs of five words, or of five characters for a text of fewer words."""
    clean = normalise(text)
    words = clean.split(" ") if clean else []
    if len(words) >= SHINGLE_WORDS:
        return {
            stable_hash(" ".join(words[i : i + SHINGLE_WORDS]))
            for i in range(len(words) - SHINGLE_WORDS + 1)
        }
    if len(clean) >= SHINGLE_WORDS:
        return {
            stable_hash(clean[i : i + SHINGLE_WORDS]) for i in range(len(clean) - SHINGLE_WORDS + 1)
        }
    return {stable_hash(clean)} if clean else set()


def _mod(x: npt.NDArray[np.uint64]) -> npt.NDArray[np.uint64]:
    """``x mod (2^61 - 1)`` for ``x`` below 2^64."""
    x = (x & _MASK61) + (x >> np.uint64(61))
    return np.where(x >= _MASK61, x - _MASK61, x)


def _multiply(a: npt.NDArray[np.uint64], x: npt.NDArray[np.uint64]) -> npt.NDArray[np.uint64]:
    """``a * x mod (2^61 - 1)`` without leaving 64 bits. Both are below the prime.

    With ``a = a1 2^31 + a0`` and ``x = x1 2^31 + x0``, and because 2^61 is 1 modulo the prime:
    ``a x = 2 a1 x1 + (a1 x0 + a0 x1) 2^31 + a0 x0``.
    """
    a1, a0 = a >> np.uint64(31), a & _MASK31
    x1, x0 = x >> np.uint64(31), x & _MASK31
    middle = a1 * x0 + a0 * x1  # below 2^62
    # middle * 2^31 = (middle >> 30) * 2^61 + (middle & mask30) * 2^31
    shifted = (middle >> np.uint64(30)) + ((middle & _MASK30) << np.uint64(31))
    return _mod(_mod(np.uint64(2) * (a1 * x1)) + _mod(shifted) + _mod(a0 * x0))


def signatures(
    texts: Sequence[str], rng: np.random.Generator
) -> tuple[Signatures, npt.NDArray[np.bool_]]:
    """One row of 128 minimum values for each text, and which texts have no words at all."""
    a = rng.integers(1, PRIME, size=PERMUTATIONS, dtype=np.uint64)
    b = rng.integers(0, PRIME, size=PERMUTATIONS, dtype=np.uint64)
    out = np.full((len(texts), PERMUTATIONS), np.iinfo(np.uint64).max, dtype=np.uint64)
    empty = np.zeros(len(texts), dtype=bool)
    values: list[int] = []
    owners: list[int] = []

    def flush() -> None:
        if not values:
            return
        x = _mod(np.asarray(values, dtype=np.uint64))[:, None]
        hashed = _mod(_multiply(a[None, :], x) + b[None, :])
        owner = np.asarray(owners, dtype=np.intp)
        starts = np.flatnonzero(np.r_[True, owner[1:] != owner[:-1]])
        out[owner[starts]] = np.minimum(out[owner[starts]], np.minimum.reduceat(hashed, starts))
        values.clear()
        owners.clear()

    for i, text in enumerate(texts):
        found = shingles(text)
        if not found:
            empty[i] = True
            continue
        # One text can be longer than a chunk. Its pieces follow each other, so the minimum
        # of each piece is folded into the same row.
        ordered = sorted(found)
        for start in range(0, len(ordered), _CHUNK):
            piece = ordered[start : start + _CHUNK]
            values.extend(piece)
            owners.extend([i] * len(piece))
            if len(values) >= _CHUNK:
                flush()
    flush()
    return out, empty


def agreement(first: npt.NDArray[np.uint64], second: npt.NDArray[np.uint64]) -> float:
    """The share of the 128 values that two signatures share: an estimate of how much of their
    shingles two texts share (their Jaccard similarity)."""
    return float(np.mean(first == second))


class _Sets:
    """Union-find."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        root = i
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[i] != root:
            self.parent[i], i = root, self.parent[i]
        return root

    def union(self, i: int, j: int) -> None:
        a, b = self.find(i), self.find(j)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


@dataclass(frozen=True)
class Clusters:
    label: npt.NDArray[np.intp]
    """For each text the position of the first member of its group. Its own position when it
    has no near copy."""

    @property
    def extra(self) -> npt.NDArray[np.bool_]:
        """Texts that are a near copy of an earlier one."""
        out: npt.NDArray[np.bool_] = self.label != np.arange(len(self.label))
        return out

    def groups(self) -> dict[int, list[int]]:
        """First member -> all members, for groups of two or more, largest first."""
        found: dict[int, list[int]] = {}
        for position, first in enumerate(self.label.tolist()):
            found.setdefault(first, []).append(position)
        many = {first: members for first, members in found.items() if len(members) > 1}
        return dict(sorted(many.items(), key=lambda item: (-len(item[1]), item[0])))


_ALL_PAIRS = 50
"""A bucket of more texts than this is compared with its first members only."""


def _buckets(sig: Signatures, skip: npt.NDArray[np.bool_]) -> list[dict[bytes, list[int]]]:
    tables: list[dict[bytes, list[int]]] = []
    kept = np.flatnonzero(~skip)
    for band in range(BANDS):
        rows = np.ascontiguousarray(sig[kept, band * ROWS : (band + 1) * ROWS])
        table: dict[bytes, list[int]] = {}
        view = rows.view(np.dtype((np.void, rows.dtype.itemsize * ROWS))).ravel()
        for position, key in zip(kept.tolist(), view.tolist(), strict=True):
            table.setdefault(bytes(key), []).append(position)
        tables.append(table)
    return tables


def cluster(sig: Signatures, empty: npt.NDArray[np.bool_], threshold: float) -> Clusters:
    """Groups of texts whose signatures agree on at least ``threshold`` of their values.

    Two texts are compared only when 4 values in a row agree in one of 32 bands, which finds a
    pair that shares 80% of its shingles with a chance above 99.9%.
    """
    sets = _Sets(len(sig))
    for table in _buckets(sig, empty):
        for members in table.values():
            if len(members) < 2:
                continue
            if len(members) <= _ALL_PAIRS:
                block = sig[members]
                same = (block[:, None, :] == block[None, :, :]).mean(axis=2) >= threshold
                for i, j in zip(*np.nonzero(np.triu(same, 1)), strict=True):
                    sets.union(members[i], members[j])
            else:
                heads = members[:_ALL_PAIRS]
                same = (sig[members][:, None, :] == sig[heads][None, :, :]).mean(
                    axis=2
                ) >= threshold
                for i, j in zip(*np.nonzero(same), strict=True):
                    sets.union(members[i], heads[j])
    return Clusters(np.asarray([sets.find(i) for i in range(len(sig))], dtype=np.intp))


def matches(
    sig: Signatures,
    empty: npt.NDArray[np.bool_],
    other: Signatures,
    other_empty: npt.NDArray[np.bool_],
    threshold: float,
) -> npt.NDArray[np.bool_]:
    """For each row of ``other``, whether some row of ``sig`` agrees with it on ``threshold``."""
    found = np.zeros(len(other), dtype=bool)
    tables = _buckets(sig, empty)
    for position in np.flatnonzero(~other_empty).tolist():
        row = other[position]
        seen: set[int] = set()
        for band, table in enumerate(tables):
            key = np.ascontiguousarray(row[band * ROWS : (band + 1) * ROWS]).tobytes()
            for candidate in table.get(key, ())[:_ALL_PAIRS]:
                if candidate not in seen:
                    seen.add(candidate)
                    if agreement(sig[candidate], row) >= threshold:
                        found[position] = True
                        break
            if found[position]:
                break
    return found
