"""Checks on the column to predict (SPEC-02 4.4)."""

from surveyor.checks.target import (
    balance,
    distribution,
    label_consistency,
    leakage,
    learning_curve,
    sample_sufficiency,
    signal,
    validity,
)

__all__ = [
    "balance",
    "distribution",
    "label_consistency",
    "leakage",
    "learning_curve",
    "sample_sufficiency",
    "signal",
    "validity",
]
