"""Token counts (SPEC-06 4.2)."""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Sequence
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import numpy.typing as npt

ESTIMATE = "estimate"
TIKTOKEN = "tiktoken:cl100k_base"
_ENCODING_URL = "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"


def estimate(text: str) -> int:
    """``max(words x 1.3, characters / 4)``, rounded."""
    return round(max(len(text.split()) * 1.3, len(text) / 4))


def encoding_is_local() -> bool:
    """Whether tiktoken has its vocabulary on this machine already.

    tiktoken fetches the vocabulary the first time it is asked for an encoding, and no check may
    use the network (R-06.1). So Surveyor asks only when the file is in tiktoken's cache.
    """
    if find_spec("tiktoken") is None:
        return False
    folder = os.environ.get("TIKTOKEN_CACHE_DIR") or os.environ.get("DATA_GYM_CACHE_DIR")
    cache = Path(folder) if folder else Path(tempfile.gettempdir()) / "data-gym-cache"
    key = hashlib.sha1(_ENCODING_URL.encode(), usedforsecurity=False).hexdigest()
    return (cache / key).is_file()


def count_tokens(texts: Sequence[str]) -> tuple[npt.NDArray[np.int64], str]:
    """Tokens of each text, and how they were counted."""
    if encoding_is_local():
        try:
            import tiktoken

            encoding = tiktoken.get_encoding("cl100k_base")
            counts = [len(tokens) for tokens in encoding.encode_ordinary_batch(list(texts))]
            return np.asarray(counts, dtype=np.int64), TIKTOKEN
        except Exception:  # a damaged cache file: fall back and say so in the evidence
            pass
    return np.asarray([estimate(t) for t in texts], dtype=np.int64), ESTIMATE
