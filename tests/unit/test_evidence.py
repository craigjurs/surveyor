from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from surveyor.core.evidence import clean_evidence, mask_rare_labels, redact_message


def test_numbers_are_rounded_and_numpy_types_converted() -> None:
    out = clean_evidence(
        {
            "f": 0.123456789,
            "big": 123456789.0,
            "i": np.int64(7),
            "b": np.bool_(True),
            "a": np.array([1.00000001, 2.0]),
            "t": (1, "x", None),
            "d": {"n": np.float64(1 / 3)},
        }
    )
    assert out == {
        "f": 0.123457,
        "big": 123457000.0,
        "i": 7,
        "b": True,
        "a": [1.0, 2.0],
        "t": [1, "x", None],
        "d": {"n": 0.333333},
    }
    json.dumps(out, allow_nan=False)


def test_non_finite_numbers_become_null_with_a_note() -> None:
    out = clean_evidence({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": -float("inf")}})
    assert (out["a"], out["a_note"]) == (None, "value was not a number")
    assert out["b"] == [1.0, None]
    assert "[1] was infinite" in str(out["b_note"])
    assert out["c"] == {"d": None, "d_note": "value was infinite"}
    assert clean_evidence(out) == out


def test_other_types_are_refused() -> None:
    with pytest.raises(TypeError, match="DataFrame"):
        clean_evidence({"rows": pd.DataFrame({"a": [1]})})


@pytest.mark.req("R-00.23")
def test_rare_labels_are_merged() -> None:
    counts = {"common": 50, "edge": 5, "Jane Doe": 1, "John Roe": 4}
    assert mask_rare_labels(counts, 5) == {"common": 50, "edge": 5, "<rare>": 5}


@pytest.mark.req("R-00.23")
@pytest.mark.parametrize(
    "message",
    [
        "could not convert string to float: 'Jane Doe'",
        'bad value "Jane Doe" here',
        "Unknown string format: Jane Doe, at position 0",
        "no match for account 90210377",
    ],
)
def test_messages_lose_cell_values(message: str) -> None:
    df = pd.DataFrame({"name": ["Jane Doe", "Al"], "account": [90210377, 1]})
    out = redact_message(message, df)
    assert "Jane" not in out
    assert "90210377" not in out
    assert "<redacted>" in out


def test_messages_keep_column_names_and_ordinary_numbers() -> None:
    df = pd.DataFrame({"name": ["Jane Doe"], "n": [5]})
    message = "column 'name' has 1234 rows"
    assert redact_message(message, df) == message
