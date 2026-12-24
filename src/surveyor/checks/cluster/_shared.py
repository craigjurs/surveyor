"""What the clustering checks have in common (SPEC-05 R-05.2)."""

from __future__ import annotations

from surveyor.clustering.matrix import MIN_ROWS, ClusterMatrix, build
from surveyor.clustering.structure import Structure, find_structure
from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.task import TaskType

TASKS = frozenset({TaskType.CLUSTERING, TaskType.REPRESENTATION})
NO_MATRIX = f"needs at least {MIN_ROWS} rows and two numeric feature columns, or a categorical one"


def structure(ctx: SurveyContext, matrix: ClusterMatrix) -> Structure | None:
    """K-means for every number of groups, computed once per survey."""
    return ctx.cache.get_or_compute(
        cache_keys.CLUSTER_STRUCTURE,
        lambda: find_structure(
            matrix,
            ctx.config.clustering.k_max,
            ctx.config.clustering.bootstrap,
            ctx.rng_for("cluster.structure"),
        ),
    )


__all__ = ["NO_MATRIX", "TASKS", "build", "structure"]
