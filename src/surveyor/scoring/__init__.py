"""Rubric files: how much each category and check counts for each task (SPEC-02 4.3)."""

from __future__ import annotations

import math
import sys
from collections.abc import Iterable
from importlib.resources import files
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from surveyor.config import unknown_key_error
from surveyor.core.check import CATEGORIES
from surveyor.core.errors import ConfigError
from surveyor.core.scoring import Rubric
from surveyor.core.task import TaskType

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


class TaskWeights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categories: dict[str, float]
    checks: dict[str, float] = {}


class RubricFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rubric_version: str = Field(min_length=1)
    tasks: dict[TaskType, TaskWeights]

    def for_task(self, task: TaskType) -> Rubric:
        weights = self.tasks.get(task)
        if weights is None:
            raise ConfigError(
                f"The rubric has no weights for the task {task.value!r}.",
                hint=f"Add a [tasks.{task.value}.categories] table to the rubric file.",
            )
        return Rubric(
            rubric_version=self.rubric_version,
            categories=weights.categories,
            checks=weights.checks,
        )


def load_rubric(path: str | Path | None = None, check_ids: Iterable[str] = ()) -> RubricFile:
    """Read a rubric file, or the built-in one without ``path``.

    ``check_ids`` are the checks that exist. When given, a weight for any other check is an error.
    """
    if not path:
        text = files("surveyor.scoring").joinpath("rubrics.toml").read_text(encoding="utf-8")
        return RubricFile.model_validate(tomllib.loads(text))
    try:
        rubric = RubricFile.model_validate(tomllib.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(
            f"Could not read the rubric {path}: {exc}", hint="Check the path and the TOML syntax."
        ) from None
    except ValidationError as exc:
        first = exc.errors()[0]
        key = ".".join(str(part) for part in first["loc"])
        raise ConfigError(
            f"Bad value for {key!r} in the rubric {path}: {first['msg']}.",
            hint="Use the layout of surveyor/scoring/rubrics.toml.",
            details={"key": key},
        ) from None
    known = set(check_ids)
    for task, weights in rubric.tasks.items():
        for name in weights.categories:
            if name not in CATEGORIES:
                raise unknown_key_error(name, CATEGORIES, "category in the rubric")
        for name in weights.checks:
            if known and name not in known:
                raise unknown_key_error(name, known, "check ID in the rubric")
        values = [*weights.categories.values(), *weights.checks.values()]
        if any(v < 0 or not math.isfinite(v) for v in values) or not sum(
            weights.categories.values()
        ):
            raise ConfigError(
                f"The rubric weights for {task.value!r} are not usable.",
                hint="Use weights of 0 or more, with at least one category above 0.",
            )
    return rubric
