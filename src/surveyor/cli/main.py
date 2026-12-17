"""The ``surveyor`` command (SPEC-00 R-00.25 to R-00.28 and R-00.32 to R-00.37).

With ``--json`` a command writes exactly one JSON document to stdout. Everything else (progress,
logs) goes to stderr. ``SurveyorGroup.main`` turns every failure into the right exit code and, with
``--json``, into an error document. That includes usage errors raised before any command runs.
"""

# typer 0.9 needs real annotations (no "from __future__ import annotations") and Optional[...].

import json
import logging
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any, Optional

import typer
from typer.core import TyperGroup

from surveyor.api import run_survey
from surveyor.config import load_config
from surveyor.core.check import CheckResult
from surveyor.core.errors import ErrorCode, InputError, SurveyorError, error_document
from surveyor.describe import CheckInfo, explain_check, list_checks, list_tasks, version_info
from surveyor.report.json_io import dumps
from surveyor.report.models import SCHEMA_VERSION, Report, report_schema

EXIT_OK = 0
EXIT_BELOW_THRESHOLD = 1
EXIT_USAGE = 2
EXIT_INTERNAL = 3

REPORT_STEM = "surveyor-report"
FORMATS = ("json", "html")

logger = logging.getLogger("surveyor")

# typer bundles its own copy of click in some versions, so find the class through typer.
_ClickException: type[Exception] = next(
    c for c in typer.BadParameter.__mro__ if c.__name__ == "ClickException"
)


class SurveyorGroup(TyperGroup):
    def main(self, args: Sequence[str] | None = None, *rest: Any, **extra: Any) -> Any:
        argv = list(sys.argv[1:] if args is None else args)
        as_json = "--json" in argv
        extra["standalone_mode"] = False
        try:
            code = super().main(argv, *rest, **extra)
        except SurveyorError as exc:
            _fail(as_json, exc.code, exc.message, exc.hint, exc.details)
            code = exc.exit_code
        except _ClickException as exc:
            message = exc.format_message()  # type: ignore[attr-defined]
            _fail(as_json, ErrorCode.USAGE, message, "Run the command with --help to see its use.")
            code = EXIT_USAGE
        except typer.Abort:
            _fail(as_json, ErrorCode.USAGE, "Stopped by the user.")
            code = EXIT_USAGE
        except Exception as exc:
            # The message can hold data, so show only the type. -vv logs where it happened.
            frames = "".join(traceback.format_tb(exc.__traceback__))
            logger.debug("%s raised at\n%s", type(exc).__name__, frames)
            _fail(
                as_json,
                ErrorCode.INTERNAL,
                f"Surveyor failed with an internal error ({type(exc).__name__}).",
                "Run again with -vv and report the problem to the maintainers.",
            )
            code = EXIT_INTERNAL
        sys.exit(code if isinstance(code, int) else EXIT_OK)


app = typer.Typer(
    cls=SurveyorGroup,
    help="Survey a dataset before you build a model on it.",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,
    pretty_exceptions_enable=False,
)
checks_app = typer.Typer(help="List the checks.", no_args_is_help=True, rich_markup_mode=None)
app.add_typer(checks_app, name="checks")

JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document to stdout.")]
VerboseOption = Annotated[
    int, typer.Option("--verbose", "-v", count=True, help="-v shows INFO logs, -vv shows DEBUG.")
]


@app.callback()
def _root(verbose: VerboseOption = 0) -> None:
    _set_up_logging(verbose)


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="The CSV file to survey.")],
    out: Annotated[Optional[Path], typer.Option(help="Folder for the report files.")] = None,
    format_: Annotated[
        Optional[str], typer.Option("--format", help="Report files to write: json, html or both.")
    ] = None,
    config: Annotated[Optional[Path], typer.Option(help="A TOML configuration file.")] = None,
    seed: Annotated[Optional[int], typer.Option(min=0, help="Random seed.")] = None,
    fail_under: Annotated[
        Optional[float],
        typer.Option(min=0.0, max=1.0, help="Exit with 1 if the overall score is below this."),
    ] = None,
    quiet: Annotated[bool, typer.Option("--quiet", "-q", help="Do not show progress.")] = False,
    as_json: JsonOption = False,
    verbose: VerboseOption = 0,
) -> None:
    """Survey a dataset and write a report."""
    if verbose:
        _set_up_logging(verbose)
    overrides: dict[str, Any] = {}
    if seed is not None:
        overrides["seed"] = seed
    if format_ is not None:
        overrides["report"] = {"formats": _parse_formats(format_)}
    settings = load_config(config, overrides)

    def on_start(check_id: str) -> None:
        typer.echo(f"Running {check_id} ...", err=True)

    def on_end(result: CheckResult) -> None:
        typer.echo(f"  {result.severity.value} ({result.runtime_s:.2f} s)", err=True)

    report = run_survey(
        path,
        task="any",
        target=None,
        time=None,
        config=settings,
        reference=None,
        on_check_start=None if quiet else on_start,
        on_check_end=None if quiet else on_end,
    )
    # With --json, files are written only when asked for (R-00.33).
    files: list[Path] = []
    if not as_json or out is not None or format_ is not None:
        files = _write_reports(report, out or Path(), settings.report.formats)
    if as_json:
        typer.echo(dumps(report), nl=False)
    else:
        _print_summary(report, files)
    score = report.overall.score
    if fail_under is not None and (score is None or score < fail_under):
        raise typer.Exit(EXIT_BELOW_THRESHOLD)


@checks_app.command("list")
def checks_list(as_json: JsonOption = False) -> None:
    """Print every check with its version, category and tasks."""
    found = list_checks()
    if as_json:
        _print_json(found.model_dump(mode="json"))
        return
    rows = [["ID", "VERSION", "CATEGORY", "APPLIES TO"]]
    rows += [[c.id, c.version, c.category, ", ".join(c.applies_to)] for c in found.checks]
    widths = [max(len(row[i]) for row in rows) for i in range(4)]
    for row in rows:
        typer.echo("  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip())


@app.command()
def explain(
    check_id: Annotated[str, typer.Argument(help="A check ID, such as meta.row_count.")],
    as_json: JsonOption = False,
) -> None:
    """Explain one check in plain language."""
    info = explain_check(check_id)
    if as_json:
        _print_json(info.model_dump(mode="json"))
    else:
        _print_explanation(info)


@app.command()
def tasks(as_json: JsonOption = False) -> None:
    """Print the task types with their fields and category weights."""
    found = list_tasks()
    if as_json:
        _print_json(found.model_dump(mode="json"))
        return
    for task in found.tasks:
        typer.echo(f"{task.type}: {task.description}")
        typer.echo(f"  required: {', '.join(task.required) or 'none'}")
        typer.echo(f"  optional: {', '.join(task.optional) or 'none'}")
        weights = ", ".join(f"{name} {w:g}" for name, w in task.category_weights.items())
        typer.echo(f"  weights:  {weights}")


@app.command()
def schema(as_json: JsonOption = False) -> None:
    """Print the JSON Schema of the report."""
    document = report_schema()
    if as_json:
        _print_json(document)
        return
    typer.echo(f"Report schema {SCHEMA_VERSION}. Use --json for the full JSON Schema. Fields:")
    for name, field in document["properties"].items():
        typer.echo(f"  {name}: {field.get('type') or field.get('$ref', '').rsplit('/', 1)[-1]}")


@app.command()
def version(as_json: JsonOption = False) -> None:
    """Print the package, rubric and report schema versions."""
    info = version_info()
    if as_json:
        _print_json(info.model_dump(mode="json"))
    else:
        typer.echo(
            f"surveyor {info.surveyor_version} "
            f"(rubric {info.rubric_version}, report schema {info.report_schema_version})"
        )


def _parse_formats(value: str) -> list[str]:
    formats = [part.strip().lower() for part in value.split(",") if part.strip()]
    if not formats or any(f not in FORMATS for f in formats):
        raise typer.BadParameter(
            f"{value!r} is not a list of {' or '.join(FORMATS)}", param_hint="--format"
        )
    return list(dict.fromkeys(formats))


def _write_reports(report: Report, folder: Path, formats: Sequence[str]) -> list[Path]:
    writers = {"json": report.to_json, "html": report.to_html}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        return [writers[f](folder / f"{REPORT_STEM}.{f}") for f in formats]
    except OSError as exc:
        raise InputError(
            f"Could not write the report to {folder}: {exc.strerror}.",
            code=ErrorCode.OUTPUT_ERROR,
            hint="Choose a folder you can write to with --out.",
        ) from None


def _print_summary(report: Report, files: Sequence[Path]) -> None:
    overall = report.overall
    score = "n/a" if overall.score is None else f"{overall.score:.2f}"
    typer.echo(
        f"{overall.verdict.value}  score {score}  grade {overall.grade or 'none'}  "
        f"confidence {overall.confidence:.2f}"
    )
    for result in report.results:
        shown = "   -" if result.score is None else f"{result.score:.2f}"
        detail = result.error or result.summary
        typer.echo(f"  {result.severity.value:<7} {shown}  {result.check_id}: {detail}")
    for path in files:
        typer.echo(f"Wrote {path}")


def _print_explanation(info: CheckInfo) -> None:
    text = info.explanation
    typer.echo(f"{info.title} ({info.id} {info.version}, category {info.category})")
    for heading, body in (
        ("What it measures", text.what),
        ("Why it matters", text.why),
        ("What a low score means", text.bad_means),
        ("Think of it like this", text.analogy),
    ):
        typer.echo(f"\n{heading}\n  {body}")
    if info.config:
        typer.echo("\nSettings")
        for key, value in info.config.items():
            typer.echo(f"  {key} = {json.dumps(value)}")
    if text.learn_more:
        typer.echo(f"\nLearn more: {', '.join(text.learn_more)}")


def _print_json(document: Any) -> None:
    typer.echo(json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False))


def _fail(
    as_json: bool,
    code: ErrorCode,
    message: str,
    hint: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    if as_json:
        _print_json(error_document(code, message, hint, details))
    else:
        typer.echo(f"Error: {message}", err=True)
        if hint:
            typer.echo(hint, err=True)


def _set_up_logging(verbose: int) -> None:
    level = {0: logging.WARNING, 1: logging.INFO}.get(verbose, logging.DEBUG)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(level)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
