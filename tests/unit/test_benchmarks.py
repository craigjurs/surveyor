from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from benchmarks import harness, reference_series
from benchmarks import run as run_module
from benchmarks.harness import load_manifest, markdown, run, summarise
from benchmarks.reference import REFERENCE_DIR, answer_key, reference_file, registry
from benchmarks.reference import main as reference_main
from benchmarks.sources import HashMismatchError, cached, load_source
from surveyor import survey
from surveyor.testing import synth
from tests.conftest import ROOT, make_check

MANIFEST = """
[[dataset]]
name = "good"
source = "fake:good"
offline = true
expect.verdict = ["GO"]
expect.min_overall = 0.7
expect.checks."quality.fake".max_score = {max_score}

[[dataset]]
name = "remote"
source = "fake:remote"

[[variant]]
name = "good+missing"
base = "good"
transform = "with_missing"
args = {{ rate = 0.5 }}

[[ladder]]
name = "missing"
base = "good"
transform = "with_missing"
param = "rate"
values = [0.0, 0.2, 0.4]
checks = ["quality.fake"]
also_overall = true

[[ladder]]
name = "backwards"
base = "good"
transform = "with_missing"
param = "rate"
values = [0.4, 0.2, 0.0]
checks = ["quality.fake"]

[[ordering]]
name = "right_way"
better = "good"
worse = "good+missing"
metric = "quality.fake"

[[ordering]]
name = "wrong_way"
better = "good+missing"
worse = "good"
phase = 3
"""


@pytest.fixture
def manifest_path(tmp_path: Path) -> Path:
    # A fake check with a known score: the share of cells that are present.
    make_check(
        lambda self, ctx: self.result(
            score=float(ctx.data.notna().to_numpy().mean()), summary="", evidence={}
        )
    )
    path = tmp_path / "manifest.toml"
    path.write_text(MANIFEST.format(max_score=1.0))
    return path


def fake_load(source: str, **_: Any) -> pd.DataFrame:
    # Two unrelated measured columns, so that the coverage checks have nothing to say.
    values = np.random.default_rng(0).standard_normal((1000, 2))
    return pd.DataFrame(values, columns=["a", "b"]) + (source == "fake:remote")


def execute(path: Path, **kwargs: Any) -> Any:
    return run(load_manifest(path), load_fn=fake_load, **kwargs)


@pytest.mark.req("R-CAL.1")
def test_manifest_parsing(manifest_path: Path) -> None:
    manifest = load_manifest(manifest_path)
    assert [d.name for d in manifest.dataset] == ["good", "remote"]
    assert manifest.dataset[0].expect.checks["quality.fake"].max_score == 1.0
    assert manifest.variant[0].args == {"rate": 0.5}
    shipped = load_manifest(ROOT / "benchmarks" / "manifest.toml")
    assert "iris" in [d.name for d in shipped.dataset]


@pytest.mark.req("R-CAL.1")
@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ('[[dataset]]\nname="good"\nsource="x"', "used twice"),
        ('[[variant]]\nname="v"\nbase="gone"\ntransform="t"', "unknown base"),
        ('[[ordering]]\nname="o"\nbetter="good"\nworse="gone"', "unknown dataset"),
        ('[[dataset]]\nname="n"\nsource="x"\nofline=true', "ofline"),
    ],
)
def test_bad_manifests(manifest_path: Path, extra: str, message: str) -> None:
    manifest_path.write_text(manifest_path.read_text() + "\n" + extra)
    with pytest.raises(ValueError, match=message):
        load_manifest(manifest_path)


@pytest.mark.req("R-CAL.3")
def test_each_kind_of_test_can_pass_and_fail(manifest_path: Path) -> None:
    outcome = execute(manifest_path)
    assert outcome.tests == {
        "good:no_errors": True,
        "good:verdict": True,
        "good:overall": True,
        "good:quality.fake": True,
        "remote:no_errors": True,
        "good+missing:no_errors": True,
        "missing:quality.fake": True,
        "missing:overall": True,
        "backwards:quality.fake": False,
        "right_way": True,
        "wrong_way": False,
    }
    assert outcome.ladders["missing"]["quality.fake"] == [1.0, 0.8, 0.6]
    manifest_path.write_text(MANIFEST.format(max_score=0.5))
    assert execute(manifest_path).tests["good:quality.fake"] is False


@pytest.mark.req("R-CAL.3")
def test_errors_fail_the_run(manifest_path: Path) -> None:
    make_check(lambda self, ctx: 1 / 0, id="quality.broken")
    assert execute(manifest_path).tests["good:no_errors"] is False


@pytest.mark.req("R-CAL.2")
def test_filters(manifest_path: Path) -> None:
    offline = execute(manifest_path, offline=True)
    assert offline.skipped == ["remote"]
    assert "wrong_way" not in execute(manifest_path, phase=2).tests
    assert list(execute(manifest_path, only="good").reports) == ["good"]
    assert set(execute(manifest_path, only="right_way").reports) == {"good", "good+missing"}
    with pytest.raises(ValueError, match="nothing in the manifest"):
        execute(manifest_path, only="gone")


@pytest.mark.req("R-CAL.2")
def test_command_writes_the_results(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Phase 0 is one dataset. CI runs the whole benchmark in a job of its own.
    assert run_module.main(["--offline", "--phase", "0", "--update-summary"], tmp_path) == 0
    [folder] = [p for p in tmp_path.iterdir() if p.is_dir()]
    names = {p.name for p in folder.iterdir()}
    assert {"iris.json", "iris.html", "calibration.md", "summary.json"} <= names
    latest = json.loads((tmp_path / "latest-summary.json").read_text())
    assert set(latest) == {"git_sha", "surveyor_version", "rubric_version", "results", "tests"}
    assert set(latest["results"]["iris"]) == {"overall", "verdict", "categories", "checks"}
    assert set(latest["tests"].values()) == {"pass"}
    assert "Calibration report" in capsys.readouterr().out


@pytest.mark.req("R-CAL.6")
def test_report_has_a_summary_and_the_changes(manifest_path: Path) -> None:
    before = summarise(execute(manifest_path, only="good"), "aaa")
    make_check(
        lambda self, ctx: self.result(score=0.2, summary="", evidence={}),
        id="quality.low",
        blocking=True,
    )
    outcome = execute(manifest_path, offline=True)
    after = summarise(outcome, "bbb")
    text = markdown(outcome, after, before)
    assert "| good | 0.490 | NO-GO |" in text
    assert "- good verdict: GO -> NO-GO" in text
    assert "- good quality.low: n/a -> 0.200" in text
    assert "- test good:verdict: pass -> fail" in text
    assert "- good+missing: new" in text
    assert "## Ladder: missing" in text
    assert "No changes." in markdown(outcome, after, after)


@pytest.mark.req("R-CAL.5")
def test_cache_checks_the_hash(tmp_path: Path) -> None:
    calls: list[int] = []

    def fetch() -> pd.DataFrame:
        calls.append(1)
        return pd.DataFrame({"a": [1, 2]})

    for _ in range(2):
        assert cached("d", fetch, cache_dir=tmp_path)["a"].tolist() == [1, 2]
    assert calls == [1]
    with pytest.raises(HashMismatchError, match="expected 00"):
        cached("d", fetch, sha256="00", cache_dir=tmp_path)
    (tmp_path / "d.csv").write_text("a\n1\n3\n")
    with pytest.raises(HashMismatchError, match="expected"):
        cached("d", fetch, cache_dir=tmp_path)
    (tmp_path / "d.sha256").unlink()
    with pytest.raises(HashMismatchError, match="no recorded"):
        cached("d", fetch, cache_dir=tmp_path)


def test_sources(tmp_path: Path) -> None:
    assert load_source("sklearn:load_iris").shape == (150, 5)
    assert load_source("synth:make_tabular").shape == (1000, 8)
    with pytest.raises(ValueError, match="unknown source"):
        load_source("ftp:x")


@pytest.mark.network
def test_openml_source(tmp_path: Path) -> None:
    assert load_source("openml:31", cache_dir=tmp_path).shape == (1000, 21)


@pytest.mark.req("R-00.30")
def test_committed_summary_matches_this_version() -> None:
    summary = json.loads((ROOT / "benchmarks/results/latest-summary.json").read_text())
    iris = survey(load_source("sklearn:load_iris"), task="classification", target="target")
    assert summary["surveyor_version"] == iris.surveyor_version
    assert summary["results"]["iris"]["overall"] == pytest.approx(iris.overall.score)
    assert set(summary["tests"].values()) == {"pass"}


REFERENCE = """
[pair]
url = "https://example.org/{file}"
[pair.sha256]
"dirty.csv" = "%s"
"clean.csv" = "%s"

[zipped]
url = "https://example.org/data.zip"
member = "rows.data"
header = "a,b"
[zipped.sha256]
"rows.csv" = "%s"
"""


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@pytest.fixture
def reference(tmp_path: Path) -> tuple[Path, dict[str, bytes]]:
    """A registry of one dirty and clean pair and one zipped file, with what each address serves."""
    n = 200
    plain = pd.DataFrame(
        {"size": [i % 37 + 0.5 for i in range(n)], "city": ["Bend", "Gary"] * (n // 2)}
    )
    flawed = plain.astype({"size": str})
    flawed.loc[0, "size"] = "x.5"
    flawed.loc[1, "city"] = " gary"
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("rows.data", "1,2\n")
    served = {
        "https://example.org/dirty.csv": flawed.to_csv(index=False).encode(),
        "https://example.org/clean.csv": plain.to_csv(index=False).encode(),
        "https://example.org/data.zip": archive.getvalue(),
    }
    hashes = [digest(body) for body in list(served.values())[:2]]
    (tmp_path / "datasets.toml").write_text(REFERENCE % (*hashes, digest(b"a,b\n1,2\n")))
    return tmp_path, served


def test_reference_files_are_downloaded_once_and_checked(
    reference: tuple[Path, dict[str, bytes]],
) -> None:
    folder, served = reference
    path = reference_file("zipped/rows.csv", folder, served.__getitem__)
    assert path.read_bytes() == b"a,b\n1,2\n"
    assert reference_file("zipped/rows.csv", folder, {}.__getitem__) == path
    path.write_bytes(b"a,b\n1,3\n")
    with pytest.raises(HashMismatchError, match="expected"):
        reference_file("zipped/rows.csv", folder, {}.__getitem__)
    with pytest.raises(ValueError, match="unknown reference file"):
        reference_file("pair/other.csv", folder)


def test_answer_key_counts_errors_and_holds_no_values(
    reference: tuple[Path, dict[str, bytes]],
) -> None:
    folder, served = reference
    for file in ("dirty.csv", "clean.csv"):
        reference_file(f"pair/{file}", folder, served.__getitem__)
    key = answer_key("pair", folder).set_index("column")
    assert key["wrong cells"].to_dict() == {"size": 1, "city": 1}
    assert "inconsistent spelling" in key.loc["city", "findings in dirty.csv"]
    assert key.loc["city", "findings in clean.csv"] == ""
    assert "x.5" not in key.to_string() and "gary" not in key.to_string()


def test_committed_reference_data_matches_its_hash() -> None:
    entries = registry()
    ignored = (ROOT / ".gitignore").read_text()
    for name, entry in entries.items():
        assert (f"/data/reference/{name}/" in ignored) is not entry["committed"]
        if entry["committed"]:
            for file in entry["sha256"]:
                assert (REFERENCE_DIR / name / file).exists()
                reference_file(f"{name}/{file}")
    assert len(load_source("reference:hospital/dirty.csv")) == 1000


def test_reference_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert reference_main(["hospital"]) == 0
    assert "numbers stored as text" in capsys.readouterr().out


@pytest.mark.req("R-09.7")
def test_sampling_ladder_passes_and_fails(manifest_path: Path) -> None:
    """SPEC-09 section 8: the score from a sample must stay close to the score of the whole."""
    entry = '\n[[sampling]]\nname = "sampled"\nrows = 3000\nfractions = [1.0, 0.5]\n'
    manifest_path.write_text(manifest_path.read_text() + entry)
    few = ["quality.missing", "quality.duplicates"]

    def quick(data: Any, **options: Any) -> Any:
        return survey(data, **{**options, "config": {**options["config"], "enabled": few}})

    outcome = run(load_manifest(manifest_path), only="sampled", survey_fn=quick)
    assert outcome.tests == {"sampled:overall": True}
    ladder = outcome.ladders["sampled"]
    assert ladder["value"] == [1.0, 0.5] and ladder["loaded_fraction"][0] == 1.0
    assert ladder["loaded_fraction"][1] == pytest.approx(0.5, rel=0.1)
    assert harness.sampling_table(3000, 0)["target"].value_counts(normalize=True).min() < 0.1

    def drifting(data: Any, **options: Any) -> Any:
        sampled = options["config"]["connectors"]["max_load_rows"] < 3000
        frame = data.toPandas()
        return quick(synth.with_missing(frame, 0.6) if sampled else frame, **options)

    failed = run(load_manifest(manifest_path), only="sampled", survey_fn=drifting)
    assert failed.tests == {"sampled:overall": False}
    assert "largest shift" in failed.details["sampled:overall"]


def workbook(rows: list[list[Any]]) -> bytes:
    """An .xlsx file with one sheet, text as shared strings and numbers as they are."""
    strings: list[str] = []
    lines = []
    for r, row in enumerate(rows, start=1):
        cells = []
        for c, value in enumerate(row):
            ref = f"{chr(ord('A') + c)}{r}"
            if isinstance(value, str):
                strings.append(value)
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
            else:
                cells.append(f'<c r="{ref}"><v>{value!r}</v></c>')
        lines.append(f'<row r="{r}">{"".join(cells)}</row>')
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    shared = "".join(f"<si><t>{text}</t></si>" for text in strings)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {space}>{shared}</sst>")
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f"<worksheet {space}><sheetData>{''.join(lines)}</sheetData></worksheet>",
        )
    return archive.getvalue()


def test_walmart_units_are_added_up_by_store_and_category() -> None:
    items = pd.DataFrame(
        {
            "id": ["a", "b", "c", "d"],
            "item_id": ["F1", "F2", "H1", "F1"],
            "dept_id": ["FOODS_1", "FOODS_2", "HOBBIES_1", "FOODS_1"],
            "cat_id": ["FOODS", "FOODS", "HOBBIES", "FOODS"],
            "store_id": ["CA_1", "CA_1", "CA_1", "TX_1"],
            "state_id": ["CA", "CA", "CA", "TX"],
            "d_1": [1, 2, 4, 8],
            "d_2": [0, 3, 0, 5],
        }
    )
    calendar = pd.DataFrame(
        {
            "date": ["2011-01-29", "2011-01-30", "2011-01-31"],
            "weekday": ["Saturday", "Sunday", "Monday"],
            "d": ["d_1", "d_2", "d_3"],
            "event_name_1": [None, "SuperBowl", None],
            "event_type_1": [None, "Sporting", None],
            "event_name_2": [None, None, None],
            "event_type_2": [None, None, None],
            "snap_CA": [0, 1, 0],
            "snap_TX": [1, 0, 0],
        }
    )
    sales = reference_series.walmart_sales(items, calendar)
    assert list(sales.columns) == ["date", "state", "store", "category", "units"]
    assert len(sales) == 3 * 2  # three series, two days
    units = sales.set_index(["store", "category", "date"])["units"].to_dict()
    assert units[("CA_1", "FOODS", "2011-01-29")] == 3
    assert units[("CA_1", "FOODS", "2011-01-30")] == 3
    assert units[("CA_1", "HOBBIES", "2011-01-30")] == 0
    assert units[("TX_1", "FOODS", "2011-01-29")] == 8
    assert sales["units"].sum() == items[["d_1", "d_2"]].to_numpy().sum()
    days = reference_series.walmart_calendar(calendar)
    assert list(days.columns)[:4] == ["date", "weekday", "event", "event_type"]
    assert len(days) == 3 and days.loc[1, "event"] == "SuperBowl"


def test_a_sheet_is_read_cell_by_cell() -> None:
    book = workbook(
        [
            ["Quarter", "Region", "State", "Purpose", "Trips"],
            ["1998-01-01", "Adelaide", "South Australia", "Business", 135.0776903],
            ["1998-04-01", "Adelaide", "South Australia", "Business", 0],
        ]
    )
    assert reference_series.sheet_rows(book)[1][:2] == ["1998-01-01", "Adelaide"]
    trips = reference_series.tourism_trips(book)
    assert list(trips.columns) == ["quarter", "region", "state", "purpose", "trips"]
    assert trips["trips"].tolist() == [135.0776903, 0.0]


def test_a_built_table_is_checked_against_its_hash(tmp_path: Path) -> None:
    book = workbook([["Quarter", "Trips"], ["1998-01-01", 2.5]])
    built = b"quarter,trips\n1998-01-01,2.5\n"
    registry_text = (
        '[tourism]\nurl = "https://example.org/t.xlsx"\nsource_sha256 = "%s"\n'
        'committed = true\nbuilt = true\n[tourism.sha256]\n"tourism.csv" = "%s"\n'
    )
    (tmp_path / "datasets.toml").write_text(registry_text % (digest(book), digest(built)))
    with pytest.raises(FileNotFoundError, match="reference_series tourism"):
        reference_file("tourism/tourism.csv", tmp_path)
    served = {"https://example.org/t.xlsx": book}
    (path,) = reference_series.build("tourism", tmp_path, served.__getitem__)
    assert path.read_bytes() == built
    assert reference_file("tourism/tourism.csv", tmp_path) == path
    with pytest.raises(HashMismatchError, match=r"t\.xlsx"):
        reference_series.build(
            "tourism", tmp_path, {"https://example.org/t.xlsx": b"x"}.__getitem__
        )
    (tmp_path / "datasets.toml").write_text(registry_text % (digest(book), digest(b"other")))
    with pytest.raises(HashMismatchError, match=r"tourism/tourism\.csv"):
        reference_series.build("tourism", tmp_path, served.__getitem__)


@pytest.mark.req("R-05.13")
def test_the_walmart_series_is_closed_on_christmas_day() -> None:
    """The answer key of ``data/reference/walmart``: the shops are shut on each 25 December."""
    sales = pd.read_csv(reference_file("walmart/sales.csv"))
    assert sales.groupby(["store", "category"]).ngroups == 30
    assert sales["date"].nunique() == 1941
    total = sales.groupby("date", as_index=False)["units"].sum()
    report = survey(total, task="forecasting", target="units", time="date", horizon=28)
    found = {result.check_id: result for result in report.results}
    assert found["ts.index_integrity"].evidence["season_length"] == 7
    assert found["ts.gaps"].score == 1.0
    closed = [f"{year}-12-25" for year in range(2011, 2016)]
    assert sorted(found["ts.outliers"].evidence["largest_outlier_dates"]) == closed


@pytest.mark.req("R-05.11")
def test_the_tourism_table_has_304_quarterly_series() -> None:
    """The answer key of ``data/reference/tourism``: 76 regions, 4 purposes, 80 quarters."""
    trips = pd.read_csv(reference_file("tourism/tourism.csv"))
    assert trips.groupby(["region", "purpose"]).ngroups == 304
    assert trips.groupby(["region", "purpose"]).size().eq(80).all()
    total = trips.groupby("quarter", as_index=False)["trips"].sum()
    report = survey(total, task="forecasting", target="trips", time="quarter", horizon=4)
    found = {result.check_id: result for result in report.results}
    assert found["ts.index_integrity"].evidence["season_length"] == 4
    assert found["ts.gaps"].score == 1.0
    assert report.overall.verdict.value == "GO"
