"""Data quality checks that suit every dataset (SPEC-01 4.3)."""

from surveyor.checks.quality import (
    cardinality,
    constant,
    duplicates,
    missing,
    outliers,
    size,
    types,
)

__all__ = ["cardinality", "constant", "duplicates", "missing", "outliers", "size", "types"]
