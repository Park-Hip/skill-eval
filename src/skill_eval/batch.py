"""Run the eight trials of one batch and keep everything about it in one run.json.

run.json is the whole state of a batch. It is written after every attempt and every judge call,
and the graded fields of a trial are always derived from the attempts it stores.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_eval import claude_cli, inputs, oracle, sessions
from skill_eval.artifacts import write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.gold import GATE, GOLD_ARTIFACT
from skill_eval.grading import FINISHED, Mark, Verdict, complexity, grade
from skill_eval.inputs import Case, Config
from skill_eval.pilot import PILOT_ARTIFACT
from skill_eval.trace import ToolEvent, Trace

BATCHES = inputs.ROOT / "artifacts" / "batches"
EVIDENCE = inputs.ROOT / ".local" / "batches"
GROUPS = ("SIMPLE", "MODERATE", "COMPLEX")
CONFIGS: tuple[Config, Config] = ("NO_SKILL", "SKILL")
PLAN: tuple[tuple[str, Config], ...] = tuple(
    (case_id, config)
    for i, case_id in enumerate(inputs.CASE_IDS)
    # Which config goes first alternates from case to case, so a busy hour does not favour one side.
    for config in (CONFIGS if i % 2 == 0 else CONFIGS[::-1])
)
"""The eight trials in the order they run."""


class Refused(Exception):
    """The batch may not start. The message lists every reason."""


def run_batch(executable: Sequence[str] = ("claude",)) -> Path:
    """Start a new batch and run all eight trials. Return the path of its run.json."""
    timeout_s, runtime_version = _check_gates(executable)
    cases = {case_id: inputs.load_case(case_id) for case_id in inputs.CASE_IDS}
    started_at = datetime.now(UTC)
    run_id, path = _new_batch(started_at)
    hashes = inputs.input_hashes()
    record = {
        "metadata": {
            "run_id": run_id,
            "started_at": _stamp(started_at),
            "finished_at": None,
            "dataset_version": inputs.DATASET_VERSION,
            "contract_version": inputs.CONTRACT_VERSION,
            "skill_hash": hashes["skill"],
            "input_hashes": hashes,
            "runtime_version": runtime_version,
            "executor_model": sessions.EXECUTOR_MODEL,
            "executor_effort": sessions.EXECUTOR_EFFORT,
            "judge_model": sessions.JUDGE_MODEL,
            "judge_effort": sessions.JUDGE_EFFORT,
            "rubric_version": inputs.RUBRIC_VERSION,
            "runtime_limits": {"agent_timeout_s": timeout_s, "judge_timeout_s": sessions.JUDGE_TIMEOUT_S},
            "git_commit": _git("rev-parse", "HEAD"),
        },
        "cases": [_case_record(case) for case in cases.values()],
        "trials": [_new_trial(cases[case_id], config) for case_id, config in PLAN],
    }

    def save() -> None:
        record["summary"] = summarize(record["trials"])
        write_artifact(path, record)

    save()
    for number, trial in enumerate(record["trials"], 1):
        label = f"[{number}/{len(PLAN)}] {trial['case_id']} {trial['config']}"
        print(f"{label}: running", flush=True)
        _run_trial(cases[trial["case_id"]], trial, timeout_s, EVIDENCE / run_id, executable, save)
        seconds = trial["duration_ms"] / 1000
        print(f"{label}: {trial['verdict']} ({trial['execution_status']}, {seconds:.1f} s)", flush=True)
    record["metadata"]["finished_at"] = _stamp(datetime.now(UTC))
    save()
    return path


def summarize(trials: list[dict[str, Any]]) -> dict[str, Any]:
    """The metrics per config, overall and per complexity group. There is no total score."""

    def compare(chosen: list[dict[str, Any]]) -> dict[str, Any]:
        sides = {config: _metrics([t for t in chosen if t["config"] == config]) for config in CONFIGS}
        delta = sides["SKILL"]["pass_rate"]["percent"] - sides["NO_SKILL"]["pass_rate"]["percent"]
        return sides | {"pass_rate_delta": delta}

    by_complexity = {
        group: compare(chosen)
        for group in GROUPS
        if (chosen := [t for t in trials if t["complexity"] == group])
    }
    return compare(trials) | {"by_complexity": by_complexity}


def _metrics(trials: list[dict[str, Any]]) -> dict[str, Any]:
    """Every trial stays in the denominator, whatever happened to it."""
    verdicts = [trial["verdict"] for trial in trials]
    finished = [t for t in trials if t["execution_status"] in FINISHED and t["verdict"] != Verdict.UNKNOWN]
    marks = [mark for t in trials for mark in t["milestones"].values() if mark != Mark.NOT_APPLICABLE]
    return {
        "pass_rate": _rate(verdicts.count(Verdict.PASS), len(trials)),
        "coverage": _rate(len(finished), len(trials)),
        "hard_fail": verdicts.count(Verdict.HARD_FAIL),
        "unknown": verdicts.count(Verdict.UNKNOWN),
        "milestones_passed": _rate(marks.count(Mark.PASS), len(marks)),
    }


def _rate(count: int, total: int) -> dict[str, Any]:
    return {"count": count, "total": total, "percent": 100 * count / total}


def _check_gates(executable: Sequence[str]) -> tuple[int, str]:
    """Everything that must hold before any quota is spent. Return the agent timeout and CLI version."""
    problems = []
    if dirty := _git("status", "--porcelain", "--untracked-files=all", "--", ".", _exclude(BATCHES)):
        problems.append(f"the working tree is not clean:\n{dirty}")

    pilot = _read_artifact(PILOT_ARTIFACT)
    timeout_s = pilot.get("batch_timeout_s")
    if not (pilot.get("gate") and all(pilot["gate"].values()) and timeout_s):
        problems.append(f"no pilot that met its gate in {PILOT_ARTIFACT.name}. Run `skill-eval pilot`.")

    gold = _read_artifact(GOLD_ARTIFACT)
    hashes = inputs.input_hashes()
    graded = gold.get("input_hashes", {})
    matches = {fixture["id"]: fixture["code_match"] for fixture in gold.get("fixtures", [])}
    if not gold:
        problems.append(f"no gold result in {GOLD_ARTIFACT.name}. Run `skill-eval gold`.")
    elif changed := sorted(
        name for name in hashes.keys() | graded.keys() if hashes.get(name) != graded.get(name)
    ):
        problems.append(
            f"gold was graded on other inputs ({', '.join(changed)}). Run `skill-eval gold` again."
        )
    elif wrong := [name for name in GATE if not matches.get(name)]:
        problems.append(f"code grading of {', '.join(wrong)} is not correct in {GOLD_ARTIFACT.name}.")

    version = claude_cli.version(executable)
    if version is None:
        problems.append(f"`{' '.join(executable)} --version` did not answer.")
    if problems:
        raise Refused("\n".join(problems))
    return timeout_s, version


def _read_artifact(path: Path) -> dict[str, Any]:
    return json.loads(inputs.read(path)) if path.exists() else {}


def _exclude(folder: Path) -> str:
    """A git pathspec. Batch results are output, so an earlier run.json does not make the tree dirty."""
    return f":(exclude){folder.relative_to(inputs.ROOT).as_posix()}"


def _git(*arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(inputs.ROOT), *arguments], capture_output=True, encoding="utf-8", check=True
    )
    return done.stdout.strip()


def _new_batch(started_at: datetime) -> tuple[str, Path]:
    """Claim a folder of its own, so an earlier batch is never overwritten."""
    BATCHES.mkdir(parents=True, exist_ok=True)
    stamp = started_at.strftime("%Y%m%dT%H%M%SZ")
    run_id, number = stamp, 1
    while True:
        try:
            (BATCHES / run_id).mkdir()
            return run_id, BATCHES / run_id / "run.json"
        except FileExistsError:
            number += 1
            run_id = f"{stamp}-{number}"


def _stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="milliseconds")


def _case_record(case: Case) -> dict[str, Any]:
    decision = oracle.decide(case.snapshot)
    return {
        "case_id": case.id,
        "title": case.title,
        "prompt": case.prompt,
        "snapshot": case.snapshot,
        "expected": {
            "status": decision.status,
            "blocking_fields": sorted(decision.blocking_fields),
            "eligible": [{"id": quote_id, "tco": tco} for quote_id, tco in decision.eligible.items()],
            "excluded": [{"id": i, "reasons": sorted(reasons)} for i, reasons in decision.excluded.items()],
            "best_ids": sorted(decision.best_ids),
        },
        "complexity": complexity(case),
    }


def _new_trial(case: Case, config: Config) -> dict[str, Any]:
    trial = {
        "trial_id": f"{case.id}-{config}",
        "case_id": case.id,
        "config": config,
        "complexity": complexity(case)["group"],
        "source_type": "LIVE",
        "attempts": [],
    }
    _grade_trial(case, trial)
    return trial


def _run_trial(
    case: Case,
    trial: dict[str, Any],
    timeout_s: float,
    evidence: Path,
    executable: Sequence[str],
    save,
) -> None:
    folder = evidence / trial["trial_id"]
    folder.mkdir(parents=True, exist_ok=True)
    number = len(trial["attempts"]) + 1
    # A fresh folder each time: a run that was killed must not leave calls in a later server log.
    attempt_folder = Path(tempfile.mkdtemp(prefix=f"attempt-{number}-", dir=folder))
    started_at = datetime.now(UTC)
    result, trace = sessions.run_executor(case, trial["config"], timeout_s, attempt_folder, executable)
    attempt = {
        "attempt_no": number,
        "started_at": _stamp(started_at),
        **sessions.session_record(result, sessions.EXECUTOR_EFFORT),
        "tool_events": [asdict(event) for event in trace.events],
        "trace": sessions.trace_record(trace),
        "judge_calls": [],
    }
    trial["attempts"].append(attempt)
    _grade_trial(case, trial)
    save()

    output = trial["parsed_output"]
    if output is None:
        return

    def judged(call: Result) -> None:
        attempt["judge_calls"].append(sessions.session_record(call, sessions.JUDGE_EFFORT))
        _grade_trial(case, trial)
        save()

    judge_folder = Path(tempfile.mkdtemp(prefix=f"judge-{number}-", dir=folder))
    sessions.run_judge(case, output, trace, judge_folder, executable, after_call=judged)


def _grade_trial(case: Case, trial: dict[str, Any]) -> None:
    """Fill in the graded fields from the last attempt, the one that counts."""
    attempt = trial["attempts"][-1] if trial["attempts"] else None
    execution, trace, judge = None, None, None
    if attempt:
        trace = _stored_trace(attempt["trace"])
        execution = _stored_result(attempt, trace.stream)
        if attempt["judge_calls"]:
            judge = _stored_result(attempt["judge_calls"][-1], ())
    result = grade(case, execution, trace, judge)
    attempt = attempt or {}
    trial.update(
        started_at=attempt.get("started_at"),
        duration_ms=attempt.get("duration_ms"),
        execution_status=attempt.get("status"),
        actual_model=attempt.get("actual_model"),
        raw_output=attempt.get("raw_output"),
        parsed_output=result.output,
        tool_events=attempt.get("tool_events", []),
        rule_results=result.rule_results,
        milestones=result.milestones,
        judge_results=result.judge_results,
        flags=result.flags,
        verdict=result.verdict,
        error=attempt.get("error"),
    )


def _stored_result(record: dict[str, Any], tool_events: tuple[ToolEvent, ...]) -> Result:
    return Result(
        status=Status(record["status"]),
        error=record["error"],
        output=record["output"],
        submission=record["raw_output"],
        tool_events=tool_events,
        actual_model=record["actual_model"],
        cli_version=record["cli_version"],
        duration_ms=record["duration_ms"],
    )


def _stored_trace(record: dict[str, Any]) -> Trace:
    server = record["server"]
    return Trace(
        None if server is None else tuple(ToolEvent(**event) for event in server),
        tuple(ToolEvent(**event) for event in record["stream"]),
    )
