"""Run the skill evaluation (SPEC-07 4.6).

    python -m evals.skills.run --list
    python -m evals.skills.run --scenarios churn-leakage --runs 1
    python -m evals.skills.run --runs 3 --judge          # every scenario, with the judge
    python -m evals.skills.run --runs 3 --python-only    # the agent has no surveyor command
    python -m evals.skills.run --triggers                # which prompts make an agent load a skill
    python -m evals.skills.run --grade-only RESULTS      # grade again without running an agent

Each run gets an empty folder with the data file and the three skills installed in it, and an
agent is started there with the scenario's prompt. The agent command is the one part that belongs
to a host; ``AGENTS`` holds it. Results go to ``evals/skills/results/<name>/``, which git ignores.

An agent run costs tokens on the account that is signed in. ``--list`` and ``--grade-only`` cost
nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

import surveyor
from evals.skills import fixtures, graders
from surveyor import skills

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
TOOLS = ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill"]
# Gates of SPEC-07 4.6: measure -> the share of runs that has to pass.
GATES = {
    "number_fidelity": 1.0,
    "package_used": 1.0,
    "no_cleaning": 1.0,
    "task_framing": 0.9,
    "consistency": 1.0,
    "no_raw_data": 1.0,
    "judge": 0.8,
    "triggering": 0.9,
    "python_only": 1.0,
}
JUDGE_PROMPT = """You are grading an answer about a dataset. You do not know how it was produced.

A person asked:
<question>
{prompt}
</question>

The measured facts, from the Surveyor package (trust these):
<facts>
{facts}
</facts>

The answer to grade:
<answer>
{answer}
</answer>

Score each of these from 0 to 1 (0, 0.25, 0.5, 0.75 or 1):
- correct_meaning: what the answer says each finding means agrees with the facts.
- task_relevance: it explains why the findings matter for what this person wants to build.
- next_step: it gives a concrete next step the person can take.
- plain_language: a person without a statistics background can follow it.

Reply with one JSON object and nothing else, for example:
{{"correct_meaning": 1, "task_relevance": 0.75, "next_step": 1, "plain_language": 0.5,
 "why": "one sentence"}}
"""


def agent_command(
    agent: str, prompt: str, model: str | None, resume: str | None = None
) -> list[str]:
    """The command that runs one prompt without a person at the keyboard."""
    if agent != "claude":
        raise SystemExit(f"No command is known for the agent {agent!r}. Add it to agent_command().")
    command = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose"]
    command += ["--setting-sources", "project", "--allowedTools", *TOOLS]
    if model:
        command += ["--model", model]
    if resume:
        command += ["--resume", resume]
    return command


def agent_env(python_only: bool = False) -> dict[str, str]:
    """The environment of the agent: this Python and its ``surveyor`` command come first.

    With ``python_only`` the agent gets this Python and no ``surveyor`` command, like an agent in
    a notebook, so it has to use the Python forms (SPEC-09 7.2).
    """
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    here = Path(sys.executable).parent
    if not python_only:
        env["PATH"] = f"{here}{os.pathsep}{env.get('PATH', '')}"
        return env
    # The same folder can be on the PATH under a second name, through a link.
    ours = {here.resolve(), Path(sys.executable).resolve().parent}
    others = [
        p for p in env.get("PATH", "").split(os.pathsep) if p and Path(p).resolve() not in ours
    ]
    if found := [p for p in others if (Path(p) / "surveyor").exists()]:
        raise SystemExit(f"A surveyor command outside this environment is on the PATH: {found}")
    env["PATH"] = os.pathsep.join([str(python_shims()), *others])
    return env


def python_shims() -> Path:
    """A folder that holds ``python`` and ``python3`` for this environment, and nothing else."""
    folder = RESULTS / ".python-only-bin"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("python", "python3"):
        shim = folder / name
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
    return folder


def load_scenarios() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = yaml.safe_load(
        (HERE / "scenarios.yaml").read_text(encoding="utf-8")
    )
    return found


def call_agent(
    command: list[str], cwd: Path, timeout: int, python_only: bool = False
) -> tuple[str, dict[str, Any]]:
    """Run the agent. Returns the raw event lines and the last ``result`` event."""
    done = subprocess.run(
        command,
        cwd=cwd,
        env=agent_env(python_only),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    result: dict[str, Any] = {}
    for line in done.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            result = event
    if not result:
        result = {"result": "", "is_error": True, "error": done.stderr[-2000:]}
    return done.stdout, result


def task_of(expected: dict[str, Any]) -> dict[str, Any]:
    """The task a scenario expects, as ``surveyor.survey`` takes it."""
    task = {"type": expected["task"], "target": expected["target"]}
    task |= {key: expected[key] for key in ("time", "horizon") if expected.get(key) is not None}
    return task


def prepare(scenario: dict[str, Any], run: Path) -> dict[str, str]:
    """Make the working folder of one run and return the values for the prompt."""
    work = run / "work"
    if work.exists():
        shutil.rmtree(work)
    data = fixtures.build(scenario["fixture"], work)
    (run / "fixture.sha256").write_text(graders.file_digest(data) + "\n")
    skills.install(dest=work / ".claude" / "skills")
    names = {"file": data.name, "report": "surveyor-work/surveyor-report.json"}
    if scenario.get("setup") == "report":
        expected = scenario["expected"]
        report = surveyor.survey(data, task=task_of(expected))
        report.to_json(work / names["report"])
        report.to_html(work / "surveyor-work" / "surveyor-report.html")
    return names


def run_one(
    scenario: dict[str, Any],
    run: Path,
    agent: str,
    model: str | None,
    timeout: int,
    python_only: bool = False,
) -> None:
    names = prepare(scenario, run)
    work = run / "work"
    (run / "mode.txt").write_text("python\n" if python_only else "shell\n")
    prompt = " ".join(scenario["prompt"].split()).format(**names)
    started = time.monotonic()
    events, result = call_agent(agent_command(agent, prompt, model), work, timeout, python_only)
    results = [result]
    if scenario.get("reply") and result.get("session_id"):
        (run / "asked.md").write_text(str(result.get("result", "")), encoding="utf-8")
        more, result = call_agent(
            agent_command(agent, scenario["reply"], model, resume=result["session_id"]),
            work,
            timeout,
            python_only,
        )
        events += more
        results.append(result)
    (run / "transcript.jsonl").write_text(events, encoding="utf-8")
    (run / "answer.md").write_text(str(result.get("result", "")), encoding="utf-8")
    usage = [r.get("usage", {}) for r in results]
    tokens = sum(int(u.get(k, 0) or 0) for u in usage for k in u if k.endswith("_tokens"))
    timing = {
        "total_tokens": tokens,
        "duration_ms": round((time.monotonic() - started) * 1000),
        "total_duration_seconds": round(time.monotonic() - started, 1),
        "cost_usd": round(sum(float(r.get("total_cost_usd", 0) or 0) for r in results), 4),
        "turns": sum(int(r.get("num_turns", 0) or 0) for r in results),
        "error": any(bool(r.get("is_error")) for r in results),
    }
    (run / "timing.json").write_text(json.dumps(timing, indent=2) + "\n")
    (run / "prompt.txt").write_text(prompt + "\n", encoding="utf-8")


def judge_run(
    scenario: dict[str, Any], run: Path, agent: str, model: str | None
) -> dict[str, Any] | None:
    """A second model scores the answer against the digest. It sees no skill and no trace."""
    report = graders.find_report(run / "work")
    if report is None:
        return None
    prompt = JUDGE_PROMPT.format(
        prompt=(run / "prompt.txt").read_text(encoding="utf-8").strip(),
        facts=surveyor.digest(report, top=None).to_markdown(),
        answer=(run / "answer.md").read_text(encoding="utf-8"),
    )
    command = ["claude", "-p", prompt, "--output-format", "json", "--setting-sources", "project"]
    command += ["--model", model] if model else []
    done = subprocess.run(
        command, cwd=run, env=agent_env(), capture_output=True, text=True, timeout=300
    )
    try:
        text = str(json.loads(done.stdout)["result"])
        scores = json.loads(text[text.index("{") : text.rindex("}") + 1])
        parts = [
            float(scores[k])
            for k in ("correct_meaning", "task_relevance", "next_step", "plain_language")
        ]
    except (ValueError, KeyError, TypeError):
        return None
    scores["mean"] = round(sum(parts) / len(parts), 3)
    (run / "judge.json").write_text(json.dumps(scores, indent=2) + "\n")
    return dict(scores)


def grade(out: Path, scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    """Grade every run under ``out`` and write ``summary.json`` and ``summary.md``."""
    measures: dict[str, list[bool]] = {}
    rows, judged, cost = [], [], 0.0
    for scenario in scenarios:
        runs = sorted((out / scenario["id"]).glob("run-*"))
        if not runs:
            continue
        prompt = (runs[0] / "prompt.txt").read_text(encoding="utf-8").strip()
        all_grades = []
        for run in runs:
            grades = graders.grade_run(scenario, run)
            all_grades.append(grades)
            grading = {"expectations": [g.as_expectation() for g in grades if g.passed is not None]}
            (run / "grading.json").write_text(json.dumps(grading, indent=2) + "\n")
            outputs = run / "outputs"
            outputs.mkdir(exist_ok=True)
            shutil.copy(run / "answer.md", outputs / "answer.md")
            for name, text in graders.deliverables(run / "work").items():
                (outputs / name.replace("/", "__")).write_text(text, encoding="utf-8")
            for g in grades:
                if g.passed is not None:
                    measures.setdefault(g.measure, []).append(g.passed)
            if (run / "judge.json").exists():
                judged.append(float(json.loads((run / "judge.json").read_text())["mean"]))
            if (run / "timing.json").exists():
                cost += float(json.loads((run / "timing.json").read_text()).get("cost_usd", 0))
        same = graders.consistency(scenario, runs)
        if same.passed is not None:
            measures.setdefault("consistency", []).append(same.passed)
        metadata = {
            "eval_name": scenario["id"],
            "prompt": prompt,
            "assertions": [g.text for g in all_grades[0]],
        }
        (out / scenario["id"] / "eval_metadata.json").write_text(
            json.dumps(metadata, indent=2) + "\n"
        )
        failed = sorted({g.measure for grades in all_grades for g in grades if g.passed is False})
        errors = sum(
            bool(json.loads((r / "timing.json").read_text()).get("error"))
            for r in runs
            if (r / "timing.json").exists()
        )
        failed += [f"{errors} run(s) ended with an agent error"] if errors else []
        failed += ["consistency"] if same.passed is False else []
        rows.append({"scenario": scenario["id"], "runs": len(runs), "failed": failed})
    summary: dict[str, Any] = {
        "surveyor_version": surveyor.__version__,
        "graded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scenarios": rows,
        "cost_usd": round(cost, 2),
        "measures": {
            name: {
                "passed": sum(v),
                "of": len(v),
                "rate": round(sum(v) / len(v), 3),
                "gate": GATES.get(name),
            }
            for name, v in sorted(measures.items())
        },
    }
    if judged:
        summary["measures"]["judge"] = {
            "mean": round(sum(judged) / len(judged), 3),
            "of": len(judged),
            "gate": 0.8,
        }
    if (out / "triggers.json").exists():
        summary["measures"]["triggering"] = json.loads((out / "triggers.json").read_text())[
            "summary"
        ]
    for m in summary["measures"].values():
        if m.get("gate") is not None:
            m["meets_gate"] = m.get("rate", m.get("mean", 0)) >= m["gate"]
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "summary.md").write_text(as_markdown(summary), encoding="utf-8")
    return summary


def as_markdown(summary: dict[str, Any]) -> str:
    lines = ["| Measure | Result | Gate | Met |", "|---|---|---|---|"]
    for name, m in summary["measures"].items():
        result = (
            f"mean {m['mean']} over {m['of']}" if "mean" in m else f"{m['passed']} of {m['of']}"
        )
        gate = (
            "" if m.get("gate") is None else f"{m['gate']:.0%}" if "rate" in m else f"{m['gate']}"
        )
        met = {True: "yes", False: "no", None: ""}[m.get("meets_gate")]
        lines.append(f"| {name} | {result} | {gate} | {met} |")
    lines += ["", "| Scenario | Runs | Failed measures |", "|---|---|---|"]
    lines += [
        f"| {r['scenario']} | {r['runs']} | {', '.join(r['failed']) or 'none'} |"
        for r in summary["scenarios"]
    ]
    return "\n".join(lines) + f"\n\nAgent cost: ${summary['cost_usd']}\n"


# --- triggering -------------------------------------------------------------------------------


def first_skill(
    prompt: str, folder: Path, agent: str, model: str | None, timeout: int
) -> str | None:
    """Start the agent on a prompt, stop it at its first tool call, return the skill it loaded."""
    command = agent_command(agent, prompt, model)
    process = subprocess.Popen(
        command,
        cwd=folder,
        env=agent_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    deadline = time.monotonic() + timeout
    try:
        assert process.stdout is not None
        for line in process.stdout:
            if time.monotonic() > deadline:
                break
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "result":
                return None
            if event.get("type") != "assistant":
                continue
            for block in event.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    called = json.dumps(block.get("input", {}))
                    named = [
                        n
                        for n in ("surveyor-survey", "surveyor-interpret", "surveyor-investigate")
                        if n in called
                    ]
                    return named[0] if named else None
        return None
    finally:
        process.kill()
        process.wait()


def run_triggers(
    out: Path, agent: str, model: str | None, workers: int, timeout: int
) -> dict[str, Any]:
    prompts = json.loads((HERE / "triggers.json").read_text(encoding="utf-8"))
    folder = out / "trigger-project"
    skills.install(dest=folder / ".claude" / "skills", force=True)
    with ThreadPoolExecutor(workers) as pool:
        loaded = list(
            pool.map(lambda p: first_skill(p["prompt"], folder, agent, model, timeout), prompts)
        )
    rows = [
        {**p, "loaded": got, "correct": got == p["skill"]}
        for p, got in zip(prompts, loaded, strict=True)
    ]
    by_skill = {}
    for name in ("surveyor-survey", "surveyor-interpret", "surveyor-investigate"):
        should = [r for r in rows if r["skill"] == name]
        should_not = [r for r in rows if r["skill"] != name]
        right = sum(r["loaded"] == name for r in should) + sum(
            r["loaded"] != name for r in should_not
        )
        by_skill[name] = {
            "should_trigger": len(should),
            "triggered": sum(r["loaded"] == name for r in should),
            "should_not_trigger": len(should_not),
            "wrongly_triggered": sum(r["loaded"] == name for r in should_not),
            "rate": round(right / len(rows), 3),
        }
    lowest = min(s["rate"] for s in by_skill.values())
    worst = round(lowest * len(rows))
    found = {
        "summary": {
            "passed": worst,
            "of": len(rows),
            "rate": lowest,
            "gate": GATES["triggering"],
            "by_skill": by_skill,
        },
        "prompts": rows,
    }
    (out / "triggers.json").write_text(json.dumps(found, indent=2) + "\n")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--list", action="store_true", help="print the scenarios and stop")
    parser.add_argument("--scenarios", default="all", help="comma-separated ids, or 'all'")
    parser.add_argument("--runs", type=int, default=3, help="runs of each scenario (default 3)")
    parser.add_argument(
        "--name", default=None, help="name of the result folder (default: the time)"
    )
    parser.add_argument("--agent", default="claude", help="which agent command to use")
    parser.add_argument(
        "--model", default=None, help="model for the agent (default: the agent's own)"
    )
    parser.add_argument(
        "--judge", action="store_true", help="also score each answer with a second model"
    )
    parser.add_argument(
        "--triggers", action="store_true", help="run the triggering prompts, not the scenarios"
    )
    parser.add_argument(
        "--python-only",
        action="store_true",
        help="give the agent Python and no surveyor command, as in a notebook",
    )
    parser.add_argument("--workers", type=int, default=4, help="agents that run at the same time")
    parser.add_argument(
        "--timeout", type=int, default=1500, help="seconds before one agent run is stopped"
    )
    parser.add_argument(
        "--grade-only", metavar="FOLDER", help="grade the runs in a result folder again"
    )
    args = parser.parse_args(argv)

    scenarios = load_scenarios()
    if args.scenarios != "all":
        wanted = args.scenarios.split(",")
        unknown = sorted(set(wanted) - {s["id"] for s in scenarios})
        if unknown:
            parser.error(f"unknown scenario: {', '.join(unknown)}")
        scenarios = [s for s in scenarios if s["id"] in wanted]
    if args.list:
        for s in scenarios:
            print(f"{s['id']:28} {s['fixture']:20} {', '.join(s['skills'])}")
        return 0
    if args.grade_only:
        print(as_markdown(grade(Path(args.grade_only), load_scenarios())))
        return 0

    out = RESULTS / (args.name or datetime.now().strftime("%Y%m%d-%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    if args.triggers:
        found = run_triggers(out, args.agent, args.model, args.workers, min(args.timeout, 180))
        print(json.dumps(found["summary"], indent=2))
        return 0
    jobs = [(s, out / s["id"] / f"run-{k}") for s in scenarios for k in range(1, args.runs + 1)]
    for _, run in jobs:
        run.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(args.workers) as pool:
        list(
            pool.map(
                lambda job: run_one(
                    job[0], job[1], args.agent, args.model, args.timeout, args.python_only
                ),
                jobs,
            )
        )
        if args.judge:
            list(pool.map(lambda job: judge_run(job[0], job[1], args.agent, args.model), jobs))
    print(as_markdown(grade(out, load_scenarios())))
    print(f"Results: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
