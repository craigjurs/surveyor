from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from surveyor import SurveyConfig, survey
from surveyor.config import load_config
from surveyor.core.errors import ConfigError


def test_defaults() -> None:
    config = load_config()
    assert (config.seed, config.max_rows, config.pass_at, config.warn_at) == (0, 200_000, 0.8, 0.5)
    assert config.privacy.min_label_count == 5
    assert config.report.formats == ["json", "html"]


def test_precedence(tmp_path: Path) -> None:
    def write(name: str, text: str) -> Path:
        (tmp_path / name).write_text(text)
        return tmp_path / name

    write(
        "pyproject.toml",
        "[tool.surveyor]\nseed=1\nmax_rows=1\npass_at=0.6\n[tool.surveyor.privacy]\nmin_label_count=9\n",
    )
    assert load_config().seed == 1
    write("surveyor.toml", "seed=2\nmax_rows=2\n")
    assert (load_config().seed, load_config().max_rows) == (2, 2)
    path = write("mine.toml", "seed=3\n")
    for source in (path, str(path), {"seed": 3}, SurveyConfig(seed=3)):
        config = load_config(source)
        assert (config.seed, config.max_rows, config.pass_at) == (3, 2, 0.6)
        assert config.privacy.min_label_count == 9
    assert load_config(path, {"seed": 4}).seed == 4


@pytest.mark.parametrize(
    ("config", "key", "closest"),
    [
        ({"sead": 1}, "sead", "seed"),
        ({"privacy": {"min_label": 1}}, "min_label", "min_label_count"),
        ({"enabled": ["quality.sise"]}, "quality.sise", "quality.size"),
        ({"checks": {"quality.duplicate": {}}}, "quality.duplicate", "quality.duplicates"),
        ({"checks": {"quality.duplicates": {"good_rat": 1}}}, "good_rat", "good_rate"),
    ],
)
def test_unknown_keys_name_the_closest(
    config: dict[str, object], key: str, closest: str, small: pd.DataFrame
) -> None:
    with pytest.raises(ConfigError) as caught:
        survey(small, config=config)
    assert key in caught.value.message
    assert closest in caught.value.hint


@pytest.mark.parametrize(
    "config",
    [
        {"seed": -1},
        {"seed": "many"},
        {"pass_at": 0.4},
        {"report": {"formats": ["pdf"]}},
        {"checks": {"quality.duplicates": {"good_rate": "many"}}},
        "absent.toml",
    ],
)
def test_bad_values(config: object, small: pd.DataFrame) -> None:
    with pytest.raises(ConfigError):
        survey(small, config=config)  # type: ignore[arg-type]


def test_bad_toml(tmp_path: Path) -> None:
    (tmp_path / "surveyor.toml").write_text("seed = = 1")
    with pytest.raises(ConfigError, match="Could not read"):
        load_config()


def test_per_check_settings_reach_the_check(small: pd.DataFrame) -> None:
    half = pd.concat([small, small])
    for settings, score in (({}, 0.0), ({"good_rate": 0.5, "bad_rate": 0.9}, 1.0)):
        config = {"enabled": ["quality.duplicates"], "checks": {"quality.duplicates": settings}}
        assert survey(half, config=config).results[0].score == score


def test_digest_follows_the_effective_configuration() -> None:
    assert load_config().digest() == SurveyConfig(seed=0).digest()
    assert load_config({"seed": 1}).digest() != load_config().digest()
