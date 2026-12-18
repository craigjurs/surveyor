"""Check registration and discovery (SPEC-00 4.5)."""

from __future__ import annotations

import importlib
import inspect
import logging
import re
import threading
from collections.abc import Collection, Iterator
from importlib.metadata import entry_points
from typing import Any, TypeVar, cast

from surveyor.core.check import CATEGORIES, FAMILIES, Check, Explanation
from surveyor.core.context import is_valid_requirement
from surveyor.core.errors import RegistryError
from surveyor.core.task import TaskType

logger = logging.getLogger("surveyor.registry")

ENTRY_POINT_GROUP = "surveyor.checks"
_ID_PATTERN = re.compile(r"^[a-z]+(\.[a-z0-9_]+)+$")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_REQUIRED = (
    "id",
    "version",
    "category",
    "title",
    "applies_to",
    "requires",
    "explanation",
    "blocking",
)

C = TypeVar("C", bound=type[Check])


class Registry:
    def __init__(self) -> None:
        self._checks: dict[str, type[Check]] = {}

    def register(self, cls: type[Check]) -> None:
        validate_check(cls)
        if cls.id in self._checks:
            raise RegistryError(f"a check with ID {cls.id!r} is already registered")
        self._checks[cls.id] = cls

    def get(self, check_id: str) -> type[Check] | None:
        return self._checks.get(check_id)

    def __contains__(self, check_id: object) -> bool:
        return check_id in self._checks

    def __len__(self) -> int:
        return len(self._checks)

    def __iter__(self) -> Iterator[type[Check]]:
        """Checks in run order: category order, then ID (R-00.16)."""
        return iter(
            sorted(self._checks.values(), key=lambda c: (CATEGORIES.index(c.category), c.id))
        )

    def enabled(
        self, enabled: Collection[str] = (), disabled: Collection[str] = ()
    ) -> list[type[Check]]:
        """Checks the configuration leaves on, whatever the task."""
        return [c for c in self if (not enabled or c.id in enabled) and c.id not in disabled]

    def select(
        self, task: TaskType, enabled: Collection[str] = (), disabled: Collection[str] = ()
    ) -> list[type[Check]]:
        """Enabled checks that apply to ``task``, in run order."""
        return [c for c in self.enabled(enabled, disabled) if applies(c, task)]

    def snapshot(self) -> dict[str, type[Check]]:
        return dict(self._checks)

    def restore(self, snapshot: dict[str, type[Check]]) -> None:
        self._checks = dict(snapshot)


def applies(check: type[Check], task: TaskType) -> bool:
    return TaskType.ANY in check.applies_to or task in check.applies_to


def validate_check(cls: type[Check]) -> None:
    """Raise ``RegistryError`` unless ``cls`` keeps the check contract (R-00.8, R-00.11)."""
    if not (inspect.isclass(cls) and issubclass(cls, Check)):
        raise RegistryError(f"{cls!r} is not a subclass of Check")
    name = cls.__name__
    missing = [attr for attr in _REQUIRED if not hasattr(cls, attr)]
    if missing:
        raise RegistryError(f"{name} does not define: {', '.join(missing)}")
    if inspect.isabstract(cls):
        raise RegistryError(f"{name} does not implement run()")
    if not (isinstance(cls.id, str) and _ID_PATTERN.match(cls.id)):
        raise RegistryError(f"{name} has a bad check ID {cls.id!r}; use '<family>.<name>'")
    family = cls.id.split(".", 1)[0]
    if family not in FAMILIES:
        raise RegistryError(f"{cls.id}: unknown family {family!r}; use one of {list(FAMILIES)}")
    if not (isinstance(cls.version, str) and _SEMVER.match(cls.version)):
        raise RegistryError(f"{cls.id}: version {cls.version!r} is not MAJOR.MINOR.PATCH")
    if cls.category not in CATEGORIES:
        raise RegistryError(f"{cls.id}: unknown category {cls.category!r}")
    if not (isinstance(cls.title, str) and cls.title.strip()):
        raise RegistryError(f"{cls.id}: title is empty")
    if not (
        isinstance(cls.applies_to, frozenset)
        and cls.applies_to
        and all(isinstance(t, TaskType) for t in cls.applies_to)
    ):
        raise RegistryError(f"{cls.id}: applies_to must be a non-empty frozenset of TaskType")
    if not isinstance(cls.requires, frozenset):
        raise RegistryError(f"{cls.id}: requires must be a frozenset")
    bad = sorted(str(r) for r in cls.requires if not is_valid_requirement(str(r)))
    if bad:
        raise RegistryError(f"{cls.id}: unknown requirement {', '.join(bad)}")
    if not isinstance(cls.blocking, bool):
        raise RegistryError(f"{cls.id}: blocking must be True or False")
    if not isinstance(cls.explanation, Explanation):
        raise RegistryError(f"{cls.id}: explanation must be an Explanation")
    empty = [
        part
        for part in ("what", "why", "bad_means", "analogy")
        if not getattr(cls.explanation, part).strip()
    ]
    if empty:
        raise RegistryError(f"{cls.id}: explanation is missing {', '.join(empty)}")


_registry = Registry()
_loaded = False  # loading has started
_ready = False  # loading has finished
_loading = threading.RLock()


def register_check(cls: C) -> C:
    """Class decorator that adds a check to the registry."""
    _registry.register(cls)
    return cls


def get_registry() -> Registry:
    """The registry with built-in checks and, once per process, third-party checks."""
    global _loaded, _ready
    if _ready:
        return _registry
    # Two threads that start a survey at the same moment must not see half of the checks. The
    # lock can be taken again by the thread that holds it, for a check module that asks for the
    # registry while it is being imported.
    with _loading:
        if not _loaded:
            _loaded = True
            importlib.import_module("surveyor.checks")
            load_plugins(_registry)
            _ready = True
    return _registry


def load_plugins(registry: Registry) -> None:
    """Load entry points. Each may name a check class or a module that registers checks."""
    for entry_point in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda e: e.name):
        before = registry.snapshot()
        try:
            loaded: Any = entry_point.load()
            if inspect.isclass(loaded) and registry.get(getattr(loaded, "id", "")) is not loaded:
                registry.register(cast("type[Check]", loaded))
        except Exception as exc:
            registry.restore(before)
            logger.warning(
                "Skipped check plugin %r: %s: %s", entry_point.name, type(exc).__name__, exc
            )
