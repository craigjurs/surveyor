"""Built-in checks. Importing this package registers them."""

from surveyor.checks import cluster, coverage, information, quality, target, ts

__all__ = ["cluster", "coverage", "information", "quality", "target", "ts"]
