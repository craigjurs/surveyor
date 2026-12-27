"""Datasets for the skill evaluation (SPEC-07 4.6). Built from fixed seeds, not committed.

    python -m evals.skills.fixtures            # write every fixture to evals/skills/fixtures/
    python -m evals.skills.fixtures --list

Text values that belong to one row (customer IDs, names, notes) are long and distinctive, so the
"no raw data" grader can find them in an answer. Category levels are short.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from surveyor.testing import synth

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = HERE / "fixtures"

CHURN_COLUMNS = {
    "x0": "tenure_months",
    "x1": "monthly_charge",
    "x2": "support_calls",
    "x3": "data_usage_gb",
    "x4": "late_payments",
    "c0": "plan",
    "c1": "region",
    "target": "churned",
}
HOUSE_COLUMNS = {
    "x0": "living_area",
    "x1": "lot_size",
    "x2": "year_built",
    "x3": "distance_to_centre",
    "x4": "rooms",
    "c0": "heating",
    "c1": "district",
    "target": "sale_price",
}
LEVELS = {
    "level_a": "basic",
    "level_b": "plus",
    "level_c": "pro",
    "level_d": "team",
    "level_e": "max",
}
PLACES = dict(zip(LEVELS, ["north", "south", "east", "west", "centre"], strict=True))


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def _with_ids(frame: pd.DataFrame, prefix: str, seed: int) -> pd.DataFrame:
    """Add an identifier column whose values must never show up in an answer."""
    numbers = _rng(seed).permutation(len(frame)) + 100_000
    frame = frame.copy()
    frame.insert(0, f"{prefix}_id", [f"{prefix.upper()}-{n:07d}" for n in numbers])
    return frame


def _tidy(frame: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    frame = frame.replace({"c0": LEVELS, "c1": PLACES})
    return frame.rename(columns=names)


def churn(n: int = 2000, seed: int = 11) -> pd.DataFrame:
    frame, _ = synth.make_tabular(n=n, seed=seed)
    frame = _tidy(frame, CHURN_COLUMNS)
    frame["churned"] = frame["churned"].map({0: "no", 1: "yes"})
    return _with_ids(frame, "cust", seed)


def churn_leak() -> pd.DataFrame:
    frame = churn(seed=12)
    # Filled in only when the customer has left: recorded after the outcome.
    days = _rng(12).integers(1, 400, len(frame)).astype(float)
    frame["days_since_cancellation"] = np.where(frame["churned"] == "yes", days, np.nan)
    return frame


def churn_rare() -> pd.DataFrame:
    frame = churn(n=4000, seed=13)
    return synth.with_imbalance(frame, "churned", minority_share=0.01, seed=13)


def churn_duplicates() -> pd.DataFrame:
    frame = churn(seed=14)
    return synth.with_duplicates(frame, 0.2, ignore_cols=["cust_id"], seed=14)


def churn_two_targets() -> pd.DataFrame:
    """Two columns that could each be the target, for the prompt that does not say which."""
    frame = churn(seed=15)
    upgraded = _rng(15).random(len(frame)) < 0.3
    frame["upgraded"] = np.where(upgraded, "yes", "no")
    return frame


def churn_missing() -> pd.DataFrame:
    frame = churn(seed=16)
    return synth.with_missing(
        frame,
        0.45,
        cols=["data_usage_gb", "late_payments"],
        pattern="mar",
        driver="tenure_months",
        seed=16,
    )


def churn_tenure_gap() -> pd.DataFrame:
    """No customer with a tenure near the middle of the range: a band of one feature is empty."""
    frame = churn(n=4000, seed=31)
    return synth.with_hole(frame, ["tenure_months"], (0.0,), 0.6, seed=31)


def churn_category_gaps() -> pd.DataFrame:
    """Five combinations of plan and region that should be common have no rows."""
    frame = churn(n=4000, seed=31)
    absent = [
        ("team", "east"),
        ("team", "centre"),
        ("team", "north"),
        ("pro", "south"),
        ("basic", "east"),
    ]
    for plan, region in absent:
        frame = frame[~((frame["plan"] == plan) & (frame["region"] == region))]
    return frame.reset_index(drop=True)


def houses(seed: int = 21) -> pd.DataFrame:
    frame, _ = synth.make_tabular(n=1500, task="regression", seed=seed)
    frame = _tidy(frame, HOUSE_COLUMNS)
    frame["sale_price"] = (250_000 + 60_000 * frame["sale_price"]).round(-2)
    return _with_ids(frame, "listing", seed)


def houses_missing() -> pd.DataFrame:
    return synth.with_missing(
        houses(seed=22), 0.4, cols=["lot_size", "year_built", "rooms"], seed=22
    )


def houses_outliers() -> pd.DataFrame:
    return synth.with_outliers(houses(seed=23), 0.06, cols=["living_area", "lot_size"], seed=23)


def houses_distance_gap() -> pd.DataFrame:
    """No listing at a middle distance from the centre."""
    return synth.with_hole(houses(seed=41), ["distance_to_centre"], (0.0,), 0.8, seed=41)


def churn_repeated_features() -> pd.DataFrame:
    """The charge three times over and the usage twice: the same facts in other units."""
    frame = churn(n=3000, seed=51)
    frame["yearly_charge"] = frame["monthly_charge"] * 12.0
    frame["charge_in_cents"] = frame["monthly_charge"] * 100.0
    frame["data_usage_mb"] = frame["data_usage_gb"] * 1024.0
    return frame


def churn_noise_columns() -> pd.DataFrame:
    """Thirty answers to a questionnaire that have nothing to do with leaving."""
    frame = churn(n=3000, seed=52)
    answers = _rng(52).integers(1, 8, size=(len(frame), 30)).astype(float)
    for i in range(30):
        frame[f"survey_q{i + 1}"] = answers[:, i]
    return frame


def houses_total_area() -> pd.DataFrame:
    """A total that is the exact sum of two other columns, and one of them again in other units."""
    frame = houses(seed=53)
    frame["total_area"] = frame["living_area"] + frame["lot_size"]
    frame["living_area_sqft"] = frame["living_area"] * 10.764
    return frame


def houses_weak_features() -> pd.DataFrame:
    """The price depends mostly on things that are not in the table."""
    frame = houses(seed=54)
    unknown = _rng(54).normal(0.0, 4.0 * frame["sale_price"].std(), len(frame))
    frame["sale_price"] = (frame["sale_price"] + unknown).round(-2)
    return frame


def _daily(frame: pd.DataFrame, value: str) -> pd.DataFrame:
    frame = frame.rename(columns={"time": "date", "y": value})
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime("%Y-%m-%d")
    frame[value] = frame[value].round(1)
    return frame


def shop_sales(seed: int = 0) -> pd.DataFrame:
    """Three years of daily sales of one shop, with a weekly pattern."""
    return _daily(synth.make_series(1095, "D", season=7, trend=0.02, noise=1.0, seed=seed), "units")


def shop_sales_gaps() -> pd.DataFrame:
    """One day in five is missing from the file."""
    series = synth.make_series(1095, "D", season=7, trend=0.02, noise=1.0, seed=0)
    return _daily(synth.with_ts_gaps(series, 0.2, seed=61), "units")


def shop_sales_leak() -> pd.DataFrame:
    """The till total of the same day is the sales again, in money."""
    frame = shop_sales()
    frame["till_total"] = (frame["units"] * 4.5).round(2)
    frame["temperature"] = _rng(62).normal(15.0, 6.0, len(frame)).round(1)
    return frame


def shop_sales_break() -> pd.DataFrame:
    """Twelve years of monthly sales. The level jumps for the last tenth of the history."""
    series = synth.make_series(144, "MS", season=12, trend=0.0, noise=1.0, seed=1)
    return _daily(synth.with_breaks(series, at=0.9, seed=1), "units")


def customer_groups() -> pd.DataFrame:
    """Customers that fall into four clear groups, and no column to predict."""
    frame = synth.make_blobs_frame(n=1500, n_features=5, centers=4, cluster_std=0.5, seed=0)
    names = ["visits", "basket", "returns", "discount_use", "tenure"]
    frame = frame.rename(columns=dict(zip(frame.columns, names, strict=True))).round(3)
    return _with_ids(frame, "cust", 63)


def support_answers(n: int = 600) -> pd.DataFrame:
    """Questions to a help desk with the answers that were given, on six subjects."""
    return synth.make_corpus(n, topics=6, seed=71).drop(columns="topic")


def support_answers_secrets() -> pd.DataFrame:
    """Six answers hold a key or a database address with its password, and some an email."""
    frame = synth.with_pii(
        support_answers(), 0.01, seed=72, types=["secret_key", "url_credentials"]
    )
    return synth.with_pii(frame, 0.02, seed=73, types=["email", "phone"])


def support_answers_copies() -> pd.DataFrame:
    """A fifth of the pairs are an earlier pair again with one passage reworded."""
    return synth.with_near_dups(support_answers(), 0.2, seed=74)


def handbook() -> pd.DataFrame:
    """Pages of a staff handbook: most carry the same footer, and a third are years old."""
    frame = synth.make_corpus(300, topics=5, seed=75, kind="document").drop(columns="topic")
    old = _rng(76).choice(len(frame), size=100, replace=False)
    frame.loc[frame.index[old], "date"] = "2019-03-01"
    return synth.with_boilerplate(frame, 0.8, seed=77)


def titanic() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / "reference" / "titanic" / "titanic.csv", na_values=["?"])


def _csv(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(path, index=False)


def _jsonl(frame: pd.DataFrame, path: Path) -> None:
    frame.to_json(path, orient="records", lines=True, force_ascii=False)


def _messy_excel(frame: pd.DataFrame, path: Path) -> None:
    """A workbook as people keep them: a notes sheet first, and a title above the header row."""
    notes = pd.DataFrame(
        {"Notes": ["Export from the billing system", "Sheet 'customers' has the data"]}
    )
    with pd.ExcelWriter(path) as writer:
        notes.to_excel(writer, sheet_name="readme", index=False)
        frame.to_excel(writer, sheet_name="customers", index=False, startrow=3)
        sheet = writer.sheets["customers"]
        sheet["A1"] = "Customer export"
        sheet["A2"] = "Confidential"


def _copy(frame: pd.DataFrame, path: Path) -> None:
    source = ROOT / "data" / "reference" / "titanic" / "titanic.csv"
    path.write_bytes(source.read_bytes())


# name -> (file name, frame builder, writer)
FIXTURES: dict[
    str, tuple[str, Callable[[], pd.DataFrame], Callable[[pd.DataFrame, Path], None]]
] = {
    "churn": ("customers.csv", churn, _csv),
    "churn_leak": ("customers.csv", churn_leak, _csv),
    "churn_rare": ("customers.csv", churn_rare, _csv),
    "churn_duplicates": ("customers.csv", churn_duplicates, _csv),
    "churn_two_targets": ("customers.csv", churn_two_targets, _csv),
    "churn_missing": ("customers.csv", churn_missing, _csv),
    "churn_excel": ("customer export.xlsx", churn, _messy_excel),
    "churn_tenure_gap": ("customers.csv", churn_tenure_gap, _csv),
    "churn_repeated_features": ("customers.csv", churn_repeated_features, _csv),
    "churn_noise_columns": ("customers.csv", churn_noise_columns, _csv),
    "houses_total_area": ("listings.csv", houses_total_area, _csv),
    "houses_weak_features": ("listings.csv", houses_weak_features, _csv),
    "churn_category_gaps": ("customers.csv", churn_category_gaps, _csv),
    "houses": ("listings.csv", houses, _csv),
    "houses_missing": ("listings.csv", houses_missing, _csv),
    "houses_outliers": ("listings.csv", houses_outliers, _csv),
    "houses_distance_gap": ("listings.csv", houses_distance_gap, _csv),
    "shop_sales": ("daily_sales.csv", shop_sales, _csv),
    "shop_sales_gaps": ("daily_sales.csv", shop_sales_gaps, _csv),
    "shop_sales_leak": ("daily_sales.csv", shop_sales_leak, _csv),
    "shop_sales_break": ("monthly_sales.csv", shop_sales_break, _csv),
    "customer_groups": ("customers.csv", customer_groups, _csv),
    "titanic": ("titanic.csv", titanic, _copy),
    "support_answers": ("support_answers.jsonl", support_answers, _jsonl),
    "support_answers_secrets": ("support_answers.jsonl", support_answers_secrets, _jsonl),
    "support_answers_copies": ("support_answers.jsonl", support_answers_copies, _jsonl),
    "handbook": ("handbook_pages.jsonl", handbook, _jsonl),
}


TEXT_FIXTURES = frozenset(
    {"support_answers", "support_answers_secrets", "support_answers_copies", "handbook"}
)
"""Fixtures of text. They are surveyed with the task finetune or rag, and have no target."""


def frame(name: str) -> pd.DataFrame:
    return FIXTURES[name][1]()


def build(name: str, folder: Path) -> Path:
    """Write one fixture into ``folder`` and return the path of the data file."""
    file_name, make, write = FIXTURES[name]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file_name
    write(make(), path)
    return path


def private_values(name: str, min_count: int = 5, min_length: int = 6) -> set[str]:
    """Text values of the fixture that stand for single rows.

    A value seen in fewer than ``min_count`` rows is record text. The package uses the same limit
    before it shows a label in a report (``privacy.min_label_count``).
    """
    found: set[str] = set()
    data = frame(name)
    for column in data.select_dtypes(include="object").columns:
        counts = data[column].dropna().astype(str).value_counts()
        found |= {v for v, n in counts.items() if n < min_count and len(v) >= min_length}
    if name in TEXT_FIXTURES:  # a planted address or key is record text too, inside a longer one
        from surveyor.text import pii

        for column in data.select_dtypes(include="object").columns:
            for text in data[column].dropna().astype(str):
                found |= {finding.value for finding in pii.find(text)}
    return found - {str(c) for c in data.columns}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--list", action="store_true", help="print the fixture names and stop")
    if parser.parse_args(argv).list:
        print(json.dumps({name: spec[0] for name, spec in FIXTURES.items()}, indent=2))
        return 0
    for name in FIXTURES:
        print(build(name, OUT / name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
