"""Built-in checks. Importing this package registers them."""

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
