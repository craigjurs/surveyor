"""The ``surveyor`` command (SPEC-00 R-00.25 to R-00.28 and R-00.32 to R-00.37).

With ``--json`` a command writes exactly one JSON document to stdout. Everything else (progress,
logs) goes to stderr. ``SurveyorGroup.main`` turns every failure into the right exit code and, with
``--json``, into an error document. That includes usage errors raised before any command runs.
"""

from __future__ import annotations

import json
import logging
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any

import typer
from typer.core import TyperGroup

from surveyor import skills
from surveyor.api import run_survey
from surveyor.config import load_config
from surveyor.core.check import CheckResult
from surveyor.core.errors import ErrorCode, InputError, SurveyorError, error_document
from surveyor.core.runner import OTHER_TASK
from surveyor.core.scoring import Verdict
from surveyor.describe import CheckInfo, explain_check, list_checks, list_tasks, version_info
from surveyor.profile import DataProfile, profile_data
from surveyor.report.diff import diff as make_diff
from surveyor.report.digest import DEFAULT_TOP
from surveyor.report.digest import digest as make_digest
from surveyor.report.json_io import dumps
from surveyor.report.models import SCHEMA_VERSION, Report, report_schema
from surveyor.skills import SHARED_SCOPE
from surveyor.task_setup import build_task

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
skills_app = typer.Typer(
    help="The agent skills that come with the package.",
    no_args_is_help=True,
    rich_markup_mode=None,
)
app.add_typer(skills_app, name="skills")

DATA_HELP = (
    "The data: a file (CSV, TSV, text, Parquet, Excel, JSON or JSON Lines), a table reference "
    "such as uc://catalog.schema.table, or for a text task a folder of documents."
)
TableVersionOption = Annotated[
    int | None,
    typer.Option(min=0, help="Read this version of a table that keeps a history."),
]
JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document to stdout.")]
VerboseOption = Annotated[
    int, typer.Option("--verbose", "-v", count=True, help="-v shows INFO logs, -vv shows DEBUG.")
]


@app.callback()
def _root(verbose: VerboseOption = 0) -> None:
    _set_up_logging(verbose)


@app.command()
def scan(
    path: Annotated[str, typer.Argument(help=DATA_HELP)],
    task: Annotated[
        str, typer.Option(help="What you plan to build. 'surveyor tasks' lists the choices.")
    ] = "any",
    target: Annotated[str | None, typer.Option(help="The column to predict.")] = None,
    time: Annotated[str | None, typer.Option(help="The column with dates or times.")] = None,
    groups: Annotated[
        list[str] | None,
        typer.Option(help="A column that says which rows belong together. Repeat for more."),
    ] = None,
    horizon: Annotated[int | None, typer.Option(help="Forecasting: steps ahead.")] = None,
    text: Annotated[
        list[str] | None,
        typer.Option("--text", "--text-field", help="A column with text. Repeat for more."),
    ] = None,
    prompt_field: Annotated[
        str | None, typer.Option(help="Fine-tuning: the field with the prompt of a pair.")
    ] = None,
    response_field: Annotated[
        str | None, typer.Option(help="Fine-tuning: the field with the response of a pair.")
    ] = None,
    queries: Annotated[
        Path | None,
        typer.Option(help="Text tasks: a file with the questions you expect, one on each line."),
    ] = None,
    topics: Annotated[
        Path | None,
        typer.Option(help="Text tasks: a file with the topics you expect, one on each line."),
    ] = None,
    eval_data: Annotated[
        str | None,
        typer.Option(
            "--eval",
            help="Text tasks: the set you will test the model with. With it, "
            "text.contamination runs.",
        ),
    ] = None,
    positive_label: Annotated[
        str | None, typer.Option(help="The class you look for, when there are two.")
    ] = None,
    rubric: Annotated[Path | None, typer.Option(help="A TOML file with your own weights.")] = None,
    checked_columns: Annotated[
        list[str] | None,
        typer.Option(
            help="Strong features that you checked for leakage, separated by commas. They stop "
            "counting as suspects."
        ),
    ] = None,
    reference: Annotated[
        str | None,
        typer.Option(
            help="A second dataset that shows where the model will be used: a file or a table "
            "reference. With it, coverage.reference runs."
        ),
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Folder for the report files.")] = None,
    format_: Annotated[
        str | None, typer.Option("--format", help="Report files to write: json, html or both.")
    ] = None,
    config: Annotated[Path | None, typer.Option(help="A TOML configuration file.")] = None,
    seed: Annotated[int | None, typer.Option(min=0, help="Random seed.")] = None,
    fail_under: Annotated[
        float | None,
        typer.Option(min=0.0, max=1.0, help="Exit with 1 if the overall score is below this."),
    ] = None,
    table_version: TableVersionOption = None,
    write_to: Annotated[
        str | None,
        typer.Option(
            help="Also add the result to the report tables in uc://catalog.schema or a folder."
        ),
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
    if rubric is not None:
        overrides["rubric"] = str(rubric)
    if checked_columns:
        names = [name.strip() for value in checked_columns for name in value.split(",")]
        overrides["target"] = {"checked_columns": [name for name in names if name]}
    spec = build_task(
        task,
        target=target,
        time=time,
        groups=groups or None,
        horizon=horizon,
        text=text or None,
        prompt=prompt_field,
        response=response_field,
        positive_label=positive_label,
    )
    settings = load_config(config, overrides)

    def on_start(check_id: str) -> None:
        typer.echo(f"Running {check_id} ...", err=True)

    def on_end(result: CheckResult) -> None:
        typer.echo(f"  {result.severity.value} ({result.runtime_s:.2f} s)", err=True)

    report = run_survey(
        path,
        task=spec,
        config=settings,
        reference=reference,
        on_check_start=None if quiet else on_start,
        on_check_end=None if quiet else on_end,
        table_version=table_version,
        queries=queries,
        topics=topics,
        eval_data=eval_data,
    )
    stored = report.write_to(write_to) if write_to is not None else None
    # With --json, files are written only when asked for (R-00.33).
    files: list[Path] = []
    if not as_json or out is not None or format_ is not None:
        files = _write_reports(report, out or Path(), settings.report.formats)
    if as_json:
        typer.echo(dumps(report), nl=False)
    else:
        _print_summary(report, files)
    if stored is not None:
        already = " (it was there already)" if stored.already_stored else ""
        typer.echo(f"Stored run {stored.run_id} in {stored.sink}{already}", err=as_json)
    overall = report.overall
    if fail_under is not None and (
        overall.score is None or overall.score < fail_under or overall.verdict is Verdict.INCOMPLETE
    ):
        raise typer.Exit(EXIT_BELOW_THRESHOLD)


@app.command()
def profile(
    path: Annotated[str, typer.Argument(help=DATA_HELP)],
    schema_override: Annotated[
        list[str] | None,
        typer.Option(help="Set a column's type, as COLUMN=TYPE. Repeat for more columns."),
    ] = None,
    config: Annotated[Path | None, typer.Option(help="A TOML configuration file.")] = None,
    table_version: TableVersionOption = None,
    as_json: JsonOption = False,
) -> None:
    """Show each column's type and likely role, without running any check."""
    found = profile_data(
        path,
        schema=_parse_overrides(schema_override or []),
        config=config,
        table_version=table_version,
    )
    if as_json:
        _print_json(found.model_dump(mode="json"))
    else:
        _print_profile(found)


@app.command()
def digest(
    report: Annotated[Path, typer.Argument(help="A report file written by 'surveyor scan'.")],
    top: Annotated[
        int, typer.Option(min=0, help="How many checks the priority list shows. 0 shows all.")
    ] = DEFAULT_TOP,
    as_json: JsonOption = False,
) -> None:
    """Print the short summary of a report that the skills read."""
    found = make_digest(report, top or None)
    if as_json:
        _print_json(found.model_dump(mode="json"))
    else:
        typer.echo(found.to_markdown(), nl=False)


@app.command()
def diff(
    a: Annotated[str, typer.Argument(help="The first report file, or a run ID with --from.")],
    b: Annotated[str, typer.Argument(help="The second report file, or a run ID with --from.")],
    from_: Annotated[
        str | None,
        typer.Option(
            "--from",
            help="Read both runs from the report tables in uc://catalog.schema or a folder.",
        ),
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Compare two reports: what changed, and whether the data or the tool changed."""
    found = make_diff(a, b, sink=from_)
    if as_json:
        _print_json(found.model_dump(mode="json"))
    else:
        typer.echo(found.to_text(), nl=False)


@checks_app.command("list")
def checks_list(as_json: JsonOption = False) -> None:
    """Print every check with its version, category and tasks."""
    found = list_checks()
    if as_json:
        _print_json(found.model_dump(mode="json"))
        return
    rows = [["ID", "VERSION", "CATEGORY", "APPLIES TO"]]
    rows += [[c.id, c.version, c.category, ", ".join(c.applies_to)] for c in found.checks]
    _print_table(rows)


@skills_app.command("list")
def skills_list(as_json: JsonOption = False) -> None:
    """Print the skills with their versions."""
    found = skills.list_skills()
    if as_json:
        _print_json(found.model_dump(mode="json"))
        return
    for skill in found.skills:
        typer.echo(f"{skill.name} {skill.version} ({len(skill.files)} files)")
        typer.echo(f"  {skill.description}")


@skills_app.command("path")
def skills_path(as_json: JsonOption = False) -> None:
    """Print the folder that holds the packaged skills."""
    found = skills.SkillsPath(path=str(skills.path()))
    if as_json:
        _print_json(found.model_dump(mode="json"))
    else:
        typer.echo(found.path)


@skills_app.command("install")
def skills_install(
    host: Annotated[
        str | None,
        typer.Option(help="The agent host: claude-code, codex, genie-code or generic."),
    ] = None,
    scope: Annotated[
        str, typer.Option(help="user (you), project (this folder) or workspace (everyone).")
    ] = "user",
    dest: Annotated[
        Path | None, typer.Option(help="Any folder. Use it for a host that is not listed.")
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Replace another version, or a skill you changed.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be written. Write nothing.")
    ] = False,
    yes: Annotated[
        bool, typer.Option("--yes", help="Do not ask before writing to a shared workspace.")
    ] = False,
    profile: Annotated[
        str | None, typer.Option(help="The sign-in profile of a host reached over the network.")
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Copy the skills to where an agent host looks for them."""

    def run(confirmed: bool, trial: bool) -> skills.InstallResult:
        return skills.install(
            host=host,
            scope=scope,
            dest=dest,
            force=force,
            dry_run=trial,
            yes=confirmed,
            profile=profile,
        )

    if scope == SHARED_SCOPE and dest is None and not (yes or dry_run or as_json):
        planned = run(False, True)
        if planned.remote:
            names = ", ".join(s.name for s in planned.skills)
            typer.echo(f"This writes {names} to {planned.target}.", err=True)
            typer.echo("Everyone in that workspace will see these skills.", err=True)
            typer.confirm("Go on?", abort=True, err=True)
            yes = True
    found = run(yes, dry_run)
    if as_json:
        _print_json(found.model_dump(mode="json"))
        return
    for skill in found.skills:
        action = f"would be {skill.action}" if found.dry_run else skill.action
        if skill.action == "unchanged":
            action = "is already there"
        typer.echo(f"{skill.name} {skill.version}: {action} ({len(skill.files)} files)")
    typer.echo(f"Target: {found.target}")


@skills_app.command("instructions")
def skills_instructions(
    out: Annotated[Path | None, typer.Option(help="Write the text to this file.")] = None,
    as_json: JsonOption = False,
) -> None:
    """Print one instruction file for a host that cannot load skills."""
    found = skills.instructions()
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(found.text, encoding="utf-8", newline="\n")
    if as_json:
        _print_json(found.model_dump(mode="json"))
    elif out is None:
        typer.echo(found.text, nl=False)
    else:
        typer.echo(f"Wrote {out}")


@app.command()
def explain(
    check_id: Annotated[str, typer.Argument(help="A check ID, such as quality.missing.")],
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


def _parse_overrides(pairs: Sequence[str]) -> dict[str, str]:
    out = {}
    for pair in pairs:
        name, equals, kind = pair.rpartition("=")
        if not (name and equals and kind):
            raise typer.BadParameter(f"{pair!r} is not COLUMN=TYPE", param_hint="--schema-override")
        out[name] = kind.strip()
    return out


def _print_profile(found: DataProfile) -> None:
    encoding = f", {found.encoding}" if found.encoding else ""
    typer.echo(
        f"{found.source or 'data'}: {found.n_rows:,} rows, {found.n_columns:,} columns "
        f"({found.loader}{encoding})"
    )
    rows = [["COLUMN", "TYPE", "MISSING", "DISTINCT", "NOTES"]]
    rows += [
        [
            c.name,
            c.inferred.value + ("*" if c.overridden else ""),
            f"{c.missing_rate:.1%}",
            f"{c.n_unique:,}",
            "; ".join(c.notes),
        ]
        for c in found.columns
    ]
    _print_table(rows)
    if any(c.overridden for c in found.columns):
        typer.echo("* set by you")
    for role, candidates in found.candidates:
        for c in candidates:
            typer.echo(f"Possible {role}: {c.name}. {c.reason}")
    for warning in found.warnings:
        typer.echo(f"Warning: {warning}")


def _print_table(rows: Sequence[Sequence[str]]) -> None:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    for row in rows:
        typer.echo("  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip())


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
    if overall.held_back_by:
        typer.echo(f"  Not GO, because of a very low score in {', '.join(overall.held_back_by)}.")
    elsewhere = [r for r in report.results if (r.skipped_reason or "").startswith(OTHER_TASK)]
    for result in report.results:
        if result in elsewhere:
            continue
        shown = "   -" if result.score is None else f"{result.score:.2f}"
        detail = result.error or result.summary
        typer.echo(f"  {result.severity.value:<7} {shown}  {result.check_id}: {detail}")
    if elsewhere:
        typer.echo(f"  {len(elsewhere)} more for other tasks: see 'surveyor tasks' and --task.")
    for warning in report.dataset.warnings:
        typer.echo(f"Warning: {warning}")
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
