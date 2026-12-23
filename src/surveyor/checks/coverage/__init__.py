"""Checks on how well the rows cover the space of the features (SPEC-03 4.5)."""

from surveyor.checks.coverage import (
    categorical,
    density,
    discrepancy,
    holes,
    pairwise,
    reference,
    stratified,
)

__all__ = [
    "categorical",
    "density",
    "discrepancy",
    "holes",
    "pairwise",
    "reference",
    "stratified",
]
