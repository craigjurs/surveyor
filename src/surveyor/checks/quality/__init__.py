"""Data quality checks that suit every dataset (SPEC-01 4.3)."""

from surveyor.checks.quality import (
    balance,
    cardinality,
    constant,
    duplicates,
    missing,
    outliers,
    size,
    types,
)

__all__ = [
    "balance",
    "cardinality",
    "constant",
    "duplicates",
    "missing",
    "outliers",
    "size",
    "types",
]
