"""Documented keys for ``SharedCache`` so phases can share computed artefacts (SPEC-00 4.4).

Each later phase adds its keys here with a comment saying what the value is.
"""

from __future__ import annotations

SAMPLE = "sample"
"""Prefix for row positions drawn by ``SurveyContext.sample``: ``sample:<max_rows>:<key>``."""

NUMERIC = "numeric"
"""Prefix for one column as float64, from ``surveyor.checks._values``: ``numeric:<column>``."""

MODEL_MATRIX = "model_matrix"
"""The rows and features that models are fitted on: a ``surveyor.models.prep.ModelData``."""

CV_PREDICTIONS = "cv_predictions"
"""Out-of-fold predictions and folds of ``target.signal``: a ``surveyor.models.cv.CVResult``."""

COVERAGE_SPACE = "coverage_space"
"""The numeric features as points in the unit cube: a ``surveyor.coverage.space.CoverageSpace``,
or None when the data has fewer than two usable numeric columns."""

COVERAGE_HOLES = "coverage_holes"
"""The hole analysis of all rows: a ``surveyor.coverage.geometry.HoleAnalysis``."""

FAMD_MATRIX = "famd_matrix"
"""The features as one weighted matrix with its spectrum: a ``surveyor.information.famd.Famd``,
or None when no column can be used."""

MI_RELEVANCE = "mi_relevance"
"""Mutual information of each feature with the target: a
``surveyor.information.mi.Relevance``, or None without a usable target."""

TS_PANEL = "ts_panel"
"""The time column and the target as series on a regular grid: a
``surveyor.timeseries.panel.Panel``."""

CLUSTER_MATRIX = "cluster_matrix"
"""The points that the clustering checks group: a ``surveyor.clustering.matrix.ClusterMatrix``,
or None when no feature column can be used."""

TEXT_CORPUS = "text_corpus"
"""Reserved by SPEC-06 for the corpus. The corpus itself is ``SurveyContext.text_corpus``."""

TEXT_EMBEDDINGS = "text_embeddings"
"""The records as points, with the embedder that made them: a
``surveyor.checks.text._shared.Embedded``."""

TEXT_SIGNATURES = "text_signatures"
"""The MinHash signatures of the records and their groups of near copies: a
``surveyor.checks.text._shared.NearCopies``."""

CLUSTER_STRUCTURE = "cluster_structure"
"""The clusterings of ``cluster.structure`` for every k: a
``surveyor.clustering.structure.Structure``."""
