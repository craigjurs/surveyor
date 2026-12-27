"""Texts as points: the embedders (SPEC-06 4.3)."""

from __future__ import annotations

from collections.abc import Sequence
from importlib.util import find_spec
from typing import Any, Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import (
    ENGLISH_STOP_WORDS,
    CountVectorizer,
    TfidfVectorizer,
)

from surveyor.core.errors import ConfigError, ErrorCode

Matrix = npt.NDArray[np.float64]
LSA = "lsa"
SENTENCE_TRANSFORMERS = "sentence-transformers:"
FIT_RECORDS = 50_000
COMPONENTS = 256
_BATCH = 20_000


@runtime_checkable
class Embedder(Protocol):
    name: str

    def fit(self, texts: Sequence[str]) -> None: ...

    def embed(self, texts: Sequence[str]) -> Matrix:
        """One row for each text, each of length 1 (or 0 for a text without any known word)."""
        ...


def unit_rows(matrix: npt.NDArray[Any]) -> Matrix:
    out = np.asarray(matrix, dtype=np.float64)
    norms = np.sqrt(np.einsum("ij,ij->i", out, out))
    return out / np.where(norms > 0, norms, 1.0)[:, None]


class LsaEmbedder:
    """Latent semantic analysis: word and word-pair weights (TF-IDF), reduced to at most 256
    directions. It needs nothing but scikit-learn, and gives the same points on every run."""

    name = LSA

    def __init__(self, seed: int = 0) -> None:
        self.seed = seed
        self.vectorizer: TfidfVectorizer | None = None
        self.svd: TruncatedSVD | None = None
        self._words: Any = None
        self._in_records: npt.NDArray[np.int64] = np.zeros(0, dtype=np.int64)
        self._n_fit = 0

    def fit(self, texts: Sequence[str]) -> None:
        rng = np.random.default_rng(self.seed)
        sample = list(texts)
        if len(sample) > FIT_RECORDS:
            picked = np.sort(rng.choice(len(sample), size=FIT_RECORDS, replace=False))
            sample = [sample[i] for i in picked]
        self._n_fit = len(sample)
        try:
            self._words = CountVectorizer(binary=True, strip_accents="unicode")
            self._in_records = np.asarray(self._words.fit_transform(sample).sum(axis=0)).ravel()
        except ValueError:
            self._words = None
        options: dict[str, Any] = {
            "sublinear_tf": True,
            "ngram_range": (1, 2),
            "max_features": 50_000,
            "strip_accents": "unicode",
            # Without this, records group by their grammar ("what is", "list of") and not by
            # their subject. A corpus in another language keeps all its words.
            "stop_words": "english",
        }
        try:
            self.vectorizer = TfidfVectorizer(min_df=2, max_df=0.95, **options)
            weights = self.vectorizer.fit_transform(sample)
        except ValueError:
            # A handful of texts: no word is in two of them, or every word is in all of them.
            self.vectorizer = TfidfVectorizer(min_df=1, max_df=1.0, **options)
            try:
                weights = self.vectorizer.fit_transform(sample)
            except ValueError:  # no words at all
                self.vectorizer, self.svd = None, None
                return
        components = min(COMPONENTS, weights.shape[1] - 1, weights.shape[0] - 1)
        if components < 1:
            self.svd = None
            return
        self.svd = TruncatedSVD(n_components=components, random_state=self.seed)
        with np.errstate(invalid="ignore", divide="ignore"):  # texts that are all the same
            self.svd.fit(weights)

    def weights(self, texts: Sequence[str]) -> Any:
        """The TF-IDF rows of some texts, as a sparse matrix."""
        if self.vectorizer is None:
            raise RuntimeError("the embedder has not been fitted")
        return self.vectorizer.transform(list(texts))

    def embed(self, texts: Sequence[str]) -> Matrix:
        texts = list(texts)
        if self.vectorizer is None:
            return np.zeros((len(texts), 1))
        parts = []
        for start in range(0, len(texts), _BATCH):
            weights = self.vectorizer.transform(texts[start : start + _BATCH])
            # The product of a sparse matrix with a dense one is SciPy's own loop, not BLAS.
            reduced = (
                weights @ self.svd.components_.T if self.svd is not None else weights.toarray()
            )
            parts.append(np.asarray(reduced, dtype=np.float64))
        return unit_rows(np.vstack(parts) if parts else np.zeros((0, 1)))

    def known_share(self, texts: Sequence[str]) -> npt.NDArray[np.float64]:
        """For each text, how much of it is made of words that the corpus uses: 1 when every
        word is known, 0 when none is. Rare words count for more than common ones.

        ``embed`` can only place a text by the words it shares with the corpus. A question
        about bread, put to a corpus about statistics, is placed by its "how", "do" and "the"
        alone, and so lands near everything. Multiplying a similarity by this share takes
        that false closeness away (proposal 0051).
        """
        out = np.zeros(len(texts))
        if self._words is None:
            return out
        analyse, places = self._words.build_analyzer(), self._words.vocabulary_
        for i, text in enumerate(texts):
            known = total = 0.0
            for word in set(analyse(text)):
                place = places.get(word)
                seen = 0 if place is None else int(self._in_records[place])
                if not seen and word in ENGLISH_STOP_WORDS:
                    continue  # "how" and "does" name no subject, in a corpus or out of it
                weight = (np.log((1 + self._n_fit) / (1 + seen)) + 1.0) ** 2
                total += weight
                known += weight if seen else 0.0
            out[i] = np.sqrt(known / total) if total else 0.0
        return out

    def terms(self) -> list[str]:
        return [] if self.vectorizer is None else list(self.vectorizer.get_feature_names_out())


class SentenceTransformerEmbedder:
    """A model of the ``sentence-transformers`` package. Naming one in the configuration is the
    user's yes to a download when the model is not on the machine yet (R-06.1)."""

    def __init__(self, model: str) -> None:
        if find_spec("sentence_transformers") is None:
            raise ConfigError(
                "The embedder needs the package sentence-transformers.",
                code=ErrorCode.MISSING_EXTRA,
                hint='Run: pip install "data-surveyor[genai]", or set embedder = "lsa".',
            )
        self.name = f"{SENTENCE_TRANSFORMERS}{model}"
        self._model_name = model
        self._model: Any = None

    def fit(self, texts: Sequence[str]) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(self._model_name)

    def embed(self, texts: Sequence[str]) -> Matrix:
        found = self._model.encode(
            list(texts), batch_size=64, normalize_embeddings=True, show_progress_bar=False
        )
        return unit_rows(found)


def make_embedder(name: str, seed: int) -> Embedder:
    if name == LSA:
        return LsaEmbedder(seed)
    if name.startswith(SENTENCE_TRANSFORMERS) and len(name) > len(SENTENCE_TRANSFORMERS):
        return SentenceTransformerEmbedder(name[len(SENTENCE_TRANSFORMERS) :])
    raise ConfigError(
        f"Unknown embedder {name!r}.",
        hint='Use "lsa" or "sentence-transformers:<model name>".',
        details={"key": "genai.embedder"},
    )
