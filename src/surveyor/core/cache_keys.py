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
