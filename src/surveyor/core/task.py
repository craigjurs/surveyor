"""Task types and the Phase 0 task declaration (SPEC-00 4.3, 4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel, ConfigDict


class TaskType(str, Enum):
    ANY = "any"
    CLASSIFICATION = "classification"
    REGRESSION = "regression"
    CLUSTERING = "clustering"
    REPRESENTATION = "representation"
    FORECASTING = "forecasting"
    FINETUNE = "finetune"
    RAG = "rag"


class TaskSpec(BaseModel):
    """What the user plans to build.

    Phase 0 holds only the fields that the requirement strings ``target``, ``time`` and ``text``
    need. SPEC-02 adds the rest.
    """

    model_config = ConfigDict(frozen=True)

    type: TaskType = TaskType.ANY
    target: str | None = None
    time: str | None = None
    text: str | list[str] | None = None


@dataclass(frozen=True)
class TaskInfo:
    description: str
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()


# Fields follow SPEC-02 4.1. `surveyor tasks` prints this table.
TASKS: dict[TaskType, TaskInfo] = {
    TaskType.ANY: TaskInfo(
        "No task declared: only checks that suit every dataset run.",
        optional=("target", "time", "text"),
    ),
    TaskType.CLASSIFICATION: TaskInfo(
        "Predict which class a row belongs to.",
        required=("target",),
        optional=("time", "groups", "positive_label", "notes"),
    ),
    TaskType.REGRESSION: TaskInfo(
        "Predict a number for each row.",
        required=("target",),
        optional=("time", "groups", "notes"),
    ),
    TaskType.CLUSTERING: TaskInfo(
        "Find natural groups of similar rows without a target.",
        optional=("time", "groups", "notes"),
    ),
    TaskType.REPRESENTATION: TaskInfo(
        "Learn a compact description of the rows, such as components or embeddings.",
        optional=("time", "groups", "notes"),
    ),
    TaskType.FORECASTING: TaskInfo(
        "Predict future values of one or more time series.",
        required=("target", "time", "horizon"),
        optional=("groups", "frequency", "notes"),
    ),
    TaskType.FINETUNE: TaskInfo(
        "Fine-tune a language model on text examples.",
        required=("text",),
        optional=("groups", "time", "notes"),
    ),
    TaskType.RAG: TaskInfo(
        "Search a set of documents to ground a language model's answers.",
        required=("text",),
        optional=("groups", "time", "notes"),
    ),
}

SUPPORTED_TASKS: frozenset[TaskType] = frozenset({TaskType.ANY})
"""Task types that `survey()` accepts in this version. SPEC-02 onward widens this."""
