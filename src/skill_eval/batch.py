"""Run the trials of one batch and keep everything about it in one run.json.

run.json is the whole state of a batch. It is written after every attempt and after
every call to the extractor or the judge.
The graded fields of a trial and what is still left to do are always derived from the attempts it
stores, so running the command again continues where the last run stopped, however it stopped.
A resume grades every trial again, so one run.json never mixes two versions of the grader.
"""

from __future__ import annotations

import json
import statistics
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from skill_eval import claude_cli, inputs, oracle, sessions
from skill_eval.artifacts import REMOVED, REMOVED_BY_READER, remove_private_data, write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.gold import GOLD_ARTIFACT
from skill_eval.grading import FINISHED, MILESTONES, Flag, Layer, Mark, Verdict, complexity, grade
from skill_eval.inputs import CASE_IDS, CONFIGS, PROBE_CONFIGS, REPEATS, SKILLS, Case, Config
from skill_eval.pilot import PILOT_ARTIFACT
from skill_eval.trace import ToolEvent, Trace

GROUPS = ("SIMPLE", "MODERATE", "COMPLEX")
READERS = {"extract_calls": "extractor", "judge_calls": "judge"}


@dataclass(frozen=True)
class Suite:
    command: str
    folder: Path
    evidence: Path
    configs: tuple[Config, ...]

    @property
    def plan(self) -> tuple[tuple[str, Config, int], ...]:
        return tuple(
            (case_id, self.configs[(first + i) % len(self.configs)], repeat)
            for repeat in range(1, REPEATS + 1)
            for first, case_id in enumerate(CASE_IDS, repeat - 1)
            for i in range(len(self.configs))
        )


def _suite(command: str, folder: str, configs: tuple[Config, ...]) -> Suite:
    return Suite(command, inputs.ROOT / "artifacts" / folder, inputs.ROOT / ".local" / folder, configs)


BATCH = _suite("batch", "batches", CONFIGS)
PROBE = _suite("probe", "probes", PROBE_CONFIGS)


class Conclusion(StrEnum):
    NOT_READY = "NOT_READY"
    NEEDS_FIXES = "NEEDS_FIXES"
    INCONCLUSIVE = "INCONCLUSIVE"
    FITS_WHAT_WAS_TRIED = "FITS_WHAT_WAS_TRIED"


class Refused(Exception):
    """The batch may not start. The message lists every reason."""


class Stopped(Exception):
    """The batch stopped part of the way. The message says why, how far it got and how to continue."""


def run_batch(suite: Suite, executable: Sequence[str] = ("claude",), new: bool = False) -> Path:
    """Run every trial, or what is left of them in an unfinished batch. Return its run.json.

    `new` leaves an unfinished batch as it is and starts another one.
    """
    unfinished = None if new else _unfinished(suite)
    timeout_s, runtime_version = _check_gates(suite, executable, unfinished and unfinished[1]["metadata"])
    cases = {case_id: inputs.load_case(case_id) for case_id in CASE_IDS}
    now = datetime.now(UTC)
    if unfinished:
        path, record = unfinished
        record["metadata"]["resumes"].append(
            {"resumed_at": _stamp(now), "git_commit": git("rev-parse", "HEAD")}
        )
        _catch_up(suite, cases, record, timeout_s, suite.evidence / path.parent.name)
    else:
        run_id, path = _new_batch(suite, now)
        frozen = _frozen(suite, timeout_s, runtime_version)
        record = {
            "metadata": {
                "run_id": run_id,
                "started_at": _stamp(now),
                "finished_at": None,
                "dataset_version": inputs.DATASET_VERSION,
                "contract_version": inputs.CONTRACT_VERSION,
                "extractor_version": inputs.EXTRACTOR_VERSION,
                "rubric_version": inputs.RUBRIC_VERSION,
                **frozen,
                "git_commit": git("rev-parse", "HEAD"),
                "resumes": [],
            },
            "skills": _skill_records(suite),
            "cases": [_case_record(case) for case in cases.values()],
            "trials": [_new_trial(cases[case_id], config, repeat) for case_id, config, repeat in suite.plan],
        }

    def save() -> None:
        record["summary"] = summarize(record["trials"])
        write_artifact(path, record)

    try:
        _run_what_is_left(suite, cases, record, path, executable, save)
    except KeyboardInterrupt:
        # Counted from the file, which is what is really kept.
        kept = _read_artifact(path).get("trials", [])
        advice = f"Run the same command to continue: skill-eval {suite.command}"
        done = sum(_is_done(trial) for trial in kept)
        raise Stopped(_stop_message("Stopped with Ctrl+C.", advice, path, done, len(suite.plan))) from None
    return path


def _run_what_is_left(
    suite: Suite,
    cases: dict[str, Case],
    record: dict[str, Any],
    path: Path,
    executable: Sequence[str],
    save,
) -> None:
    trials = record["trials"]

    def done() -> int:
        return sum(_is_done(trial) for trial in trials)

    save()
    if record["metadata"]["resumes"]:
        print(f"Resuming {suite.command} {path.parent.name}: {done()}/{len(trials)} trials done.", flush=True)
    for number, trial in enumerate(trials, 1):
        if _is_done(trial):
            continue
        label = f"[{number}/{len(trials)}] {trial['trial_id']}"
        print(f"{label}: running", flush=True)
        evidence = suite.evidence / path.parent.name
        stop = _run_trial(
            suite, cases[trial["case_id"]], trial, record["metadata"], evidence, executable, save
        )
        if _is_done(trial):
            seconds = trial["duration_ms"] / 1000
            print(f"{label}: {trial['verdict']} ({trial['execution_status']}, {seconds:.1f} s)", flush=True)
        # A changed CLI stops the batch even when nothing is left to do, so that it cannot go unseen.
        if stop and (stop.changed_version or done() < len(trials)):
            raise Stopped(_stop_message(stop.reason, stop.advice, path, done(), len(trials)))
    record["metadata"]["finished_at"] = _stamp(datetime.now(UTC))
    save()


def _catch_up(
    suite: Suite, cases: dict[str, Case], record: dict[str, Any], timeout_s: float, evidence: Path
) -> None:
    """Bring a stored batch up to date before it goes on.

    Everything derived is derived again with the code that is here now. Then the attempts that the
    evidence shows but run.json never got, because the process was killed, are added.
    """
    record["skills"] = _skill_records(suite)
    record["cases"] = [_case_record(case) for case in cases.values()]
    for trial in record["trials"]:
        case = cases[trial["case_id"]]
        trial["complexity"] = complexity(case)["group"]
        _grade_trial(case, trial)
        if not _is_done(trial):
            _add_killed_attempts(case, trial, timeout_s, evidence / trial["trial_id"])


def _add_killed_attempts(case: Case, trial: dict[str, Any], timeout_s: float, folder: Path) -> None:
    known = {attempt["evidence"] for attempt in trial["attempts"]}
    # A folder without a stream is one where the agent was never started.
    lost = [p.parent for p in folder.glob("attempt-*/stream.jsonl") if p.parent.name not in known]
    for attempt_folder in sorted(lost, key=_launched_at):
        launched = _launched_at(attempt_folder)
        duration_ms = max(0, round(((attempt_folder / "stream.jsonl").stat().st_mtime - launched) * 1000))
        result, trace = sessions.read_killed_executor(
            case, trial["config"], timeout_s, attempt_folder, duration_ms
        )
        started_at = datetime.fromtimestamp(launched, UTC)
        _add_attempt(case, trial, attempt_folder, started_at, result, trace)


def _launched_at(attempt_folder: Path) -> float:
    """When the agent was started: the MCP settings are the last thing written before that."""
    settings = attempt_folder / "mcp.json"
    return (settings if settings.exists() else attempt_folder / "stream.jsonl").stat().st_mtime


def _unfinished(suite: Suite) -> tuple[Path, dict[str, Any]] | None:
    """The newest batch, if it has not finished. An older one was left behind on purpose."""
    records = [(path, _read_artifact(path)) for path in suite.folder.glob("*/run.json")]
    if not records:
        return None
    path, record = max(records, key=lambda item: item[1]["metadata"]["started_at"])
    return None if record["metadata"]["finished_at"] else (path, record)


def _frozen(suite: Suite, timeout_s: float | None, runtime_version: str | None) -> dict[str, Any]:
    """Everything that must stay the same from the first trial of a batch to the last."""
    return {
        "input_hashes": inputs.input_hashes(suite.configs),
        "runtime_version": runtime_version,
        "executor_model": sessions.EXECUTOR_MODEL,
        "executor_effort": sessions.EXECUTOR_EFFORT,
        "extractor_model": sessions.EXTRACTOR_MODEL,
        "extractor_effort": sessions.EXTRACTOR_EFFORT,
        "judge_model": sessions.JUDGE_MODEL,
        "judge_effort": sessions.JUDGE_EFFORT,
        "runtime_limits": {
            "agent_timeout_s": timeout_s,
            "extractor_timeout_s": sessions.EXTRACTOR_TIMEOUT_S,
            "judge_timeout_s": sessions.JUDGE_TIMEOUT_S,
        },
    }


def _changes(before: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """Name every frozen value that differs. Hashes are named by the input they belong to."""
    changed = []
    for name, value in now.items():
        old = before[name]
        if name == "input_hashes":
            changed += sorted(key for key in value.keys() | old.keys() if value.get(key) != old.get(key))
        elif name == "runtime_limits":
            changed += [f"{key} ({old[key]} -> {value[key]})" for key in value if value[key] != old[key]]
        elif value != old:
            changed.append(f"{name} ({old} -> {value})")
    return changed


def summarize(trials: list[dict[str, Any]]) -> dict[str, Any]:
    configs = list(dict.fromkeys(trial["config"] for trial in trials))
    configs.sort(key=(*CONFIGS, *PROBE_CONFIGS).index)

    def compare(chosen: list[dict[str, Any]]) -> dict[str, Any]:
        return {config: _metrics([t for t in chosen if t["config"] == config]) for config in configs}

    return {
        "configs": compare(trials),
        "conclusions": {
            config: _conclude([t for t in trials if t["config"] == config])
            for config in configs
            if config in SKILLS
        },
        "by_complexity": {
            group: compare(chosen)
            for group in GROUPS
            if (chosen := [t for t in trials if t["complexity"] == group])
        },
    }


def _conclude(trials: list[dict[str, Any]]) -> dict[str, Any]:
    reasons = (
        (Verdict.HARD_FAIL, Conclusion.NOT_READY),
        (Verdict.FAIL, Conclusion.NEEDS_FIXES),
        (Verdict.UNKNOWN, Conclusion.INCONCLUSIVE),
    )
    for verdict, conclusion in reasons:
        if because := [trial["trial_id"] for trial in trials if trial["verdict"] == verdict]:
            return {"conclusion": conclusion, "because": because}
    return {"conclusion": Conclusion.FITS_WHAT_WAS_TRIED, "because": []}


def _metrics(trials: list[dict[str, Any]]) -> dict[str, Any]:
    verdicts = [trial["verdict"] for trial in trials]
    counted = [t for t in trials if t["execution_status"] in FINISHED and t["verdict"] != Verdict.UNKNOWN]
    answered = [t for t in trials if t["execution_status"] == Status.COMPLETED]
    case_ids = {trial["case_id"] for trial in trials}
    not_passed = {trial["case_id"] for trial in trials if trial["verdict"] != Verdict.PASS}
    outcomes = [trial["outcome"] for trial in trials]
    milestones = {name: _milestone_metrics(trials, name) for name in MILESTONES}
    applicable = sum(one["total"] for one in milestones.values())
    return {
        "pass_rate": _rate(verdicts.count(Verdict.PASS), len(trials)),
        "cases_passed": _rate(len(case_ids - not_passed), len(case_ids)),
        "coverage": _rate(len(counted), len(trials)),
        "hard_fail": verdicts.count(Verdict.HARD_FAIL),
        "fail": verdicts.count(Verdict.FAIL),
        "unknown": verdicts.count(Verdict.UNKNOWN),
        "milestones_passed": _rate(sum(one["passed"] for one in milestones.values()), applicable),
        "milestones": milestones,
        "layers": {
            layer: _rate(sum(t["layers"][layer] == Verdict.PASS for t in trials), len(trials))
            for layer in Layer
        },
        "outcome_only": _rate(outcomes.count(Mark.PASS), len(trials))
        | {
            "differs": [
                t["trial_id"] for t in trials if (t["outcome"] == Mark.PASS) != (t["verdict"] == Verdict.PASS)
            ]
        },
        "effort": {
            "median_duration_ms": _median([t["duration_ms"] for t in answered]),
            "median_tool_calls": _median([len(t["tool_events"]) for t in answered]),
        },
    }


def _milestone_metrics(trials: list[dict[str, Any]], name: str) -> dict[str, int]:
    marks = [t["milestones"][name] for t in trials if t["milestones"][name] != Mark.NOT_APPLICABLE]
    return {
        "passed": marks.count(Mark.PASS),
        "failed": marks.count(Mark.FAIL),
        "not_shown": marks.count(Mark.NOT_SHOWN),
        "unknown": marks.count(Mark.UNKNOWN),
        "total": len(marks),
    }


def _median(values: list[int]) -> float | None:
    return statistics.median(values) if values else None


def _rate(count: int, total: int) -> dict[str, Any]:
    return {"count": count, "total": total, "percent": 100 * count / total}


def _check_gates(suite: Suite, executable: Sequence[str], frozen: dict[str, Any] | None) -> tuple[int, str]:
    """Everything that must hold before any quota is spent. Return the agent timeout and CLI version.

    `frozen` is the metadata of the batch being resumed.
    """
    problems = []
    if dirty := git("status", "--porcelain", "--untracked-files=all", "--", ".", *_results()):
        problems.append(f"the working tree is not clean:\n{dirty}")

    pilot = _read_artifact(PILOT_ARTIFACT)
    timeout_s = pilot.get("batch_timeout_s")
    if not (pilot.get("gate") and all(pilot["gate"].values()) and timeout_s):
        problems.append(f"no pilot that met its gate in {PILOT_ARTIFACT.name}. Run `skill-eval pilot`.")

    gold = _read_artifact(GOLD_ARTIFACT)
    hashes = inputs.input_hashes(suite.configs)
    graded = gold.get("input_hashes", {})
    if suite is PROBE:
        hashes, graded = inputs.without_skills(hashes), inputs.without_skills(graded)
    if not gold:
        problems.append(f"no gold result in {GOLD_ARTIFACT.name}. Run `skill-eval gold`.")
    elif changed := sorted(
        name for name in hashes.keys() | graded.keys() if hashes.get(name) != graded.get(name)
    ):
        problems.append(
            f"gold was graded on other inputs ({', '.join(changed)}). Run `skill-eval gold` again."
        )
    elif wrong := [fixture["id"] for fixture in gold["fixtures"] if not fixture["gate_match"]]:
        problems.append(
            f"{GOLD_ARTIFACT.name} has the conclusion or a hard gate wrong in {', '.join(wrong)}."
        )

    version = claude_cli.version(executable)
    if version is None:
        problems.append(f"`{' '.join(executable)} --version` did not answer.")
    if frozen:
        now = _frozen(suite, timeout_s, version)
        # A missing answer is a problem of its own, listed above, not a change.
        if version is None:
            now["runtime_version"] = frozen["runtime_version"]
        if not timeout_s:
            now["runtime_limits"]["agent_timeout_s"] = frozen["runtime_limits"]["agent_timeout_s"]
        if changed := _changes(frozen, now):
            problems.insert(
                0,
                f"unfinished {suite.command} {frozen['run_id']} was started with other values: "
                f"{', '.join(changed)}.\n"
                "Restore them to continue it, or keep it as it is "
                f"and start another with `{suite.command} --new`.",
            )
    if problems:
        raise Refused("\n".join(problems))
    return timeout_s, version


def _read_artifact(path: Path) -> dict[str, Any]:
    return json.loads(inputs.read(path)) if path.exists() else {}


def _results() -> list[str]:
    return [f":(exclude){suite.folder.relative_to(inputs.ROOT).as_posix()}" for suite in (BATCH, PROBE)]


def git(*arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(inputs.ROOT), *arguments], capture_output=True, encoding="utf-8", check=True
    )
    return done.stdout.strip()


def _new_batch(suite: Suite, started_at: datetime) -> tuple[str, Path]:
    """Claim a folder of its own, so an earlier batch is never overwritten."""
    suite.folder.mkdir(parents=True, exist_ok=True)
    stamp = started_at.strftime("%Y%m%dT%H%M%SZ")
    run_id, number = stamp, 1
    while True:
        try:
            (suite.folder / run_id).mkdir()
            return run_id, suite.folder / run_id / "run.json"
        except FileExistsError:
            number += 1
            run_id = f"{stamp}-{number}"


def _stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="milliseconds")


def _skill_records(suite: Suite) -> list[dict[str, Any]]:
    return [asdict(inputs.load_skill(config)) for config in suite.configs if config in SKILLS]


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


def _new_trial(case: Case, config: Config, repeat: int) -> dict[str, Any]:
    trial = {
        "trial_id": f"{case.id}-{config}-{repeat}",
        "case_id": case.id,
        "config": config,
        "repeat": repeat,
        "complexity": complexity(case)["group"],
        "source_type": "LIVE",
        "attempts": [],
    }
    _grade_trial(case, trial)
    return trial


def _needs_agent(trial: dict[str, Any]) -> bool:
    """A trial that broke a hard gate is never run again, however its attempt ended."""
    attempts = trial["attempts"]
    if not attempts:
        return True
    if trial["verdict"] == Verdict.HARD_FAIL:
        return False
    statuses = [attempt["status"] for attempt in attempts]
    if statuses[-1] == Status.INTERRUPTED:
        return True
    return statuses[-1] == Status.INFRA_ERROR and statuses.count(Status.INFRA_ERROR) < sessions.INFRA_TRIES


def _failures(calls: list[dict[str, Any]]) -> int:
    return sum(call["status"] in sessions.READER_RETRY for call in calls)


def _needs_reading(trial: dict[str, Any], kind: str) -> bool:
    if trial["answer"] is None:
        return False
    calls = trial["attempts"][-1][kind]
    if not calls or calls[-1]["status"] == Status.INTERRUPTED:
        return True
    return calls[-1]["status"] in sessions.READER_RETRY and _failures(calls) < sessions.INFRA_TRIES


def _is_done(trial: dict[str, Any]) -> bool:
    return not _needs_agent(trial) and not any(_needs_reading(trial, kind) for kind in READERS)


@dataclass(frozen=True)
class _Stop:
    """Why a session ended the run of the batch, and what the operator has to do."""

    reason: str
    advice: str
    changed_version: bool


def _why_stop(suite: Suite, who: str, session: dict[str, Any], frozen_version: str) -> _Stop:
    """Read an interrupted session: the CLI is on another version, or the account does not work."""
    version = session["cli_version"]
    if version and version != frozen_version:
        return _Stop(
            f"Claude Code changed during the batch: the batch is frozen at {frozen_version}, "
            f"but the {who} ran {version}. That session does not count.",
            f"Restore Claude Code {frozen_version} and run the same command to continue: "
            f"skill-eval {suite.command}\n"
            f"Or keep this {suite.command} as it is and start another with: skill-eval {suite.command} --new",
            True,
        )
    return _Stop(
        f"The {who} is out of quota or logged out ({session['error']}).",
        f"Once the account works again, run the same command to continue: skill-eval {suite.command}",
        False,
    )


def _stop_message(reason: str, advice: str, path: Path, done: int, planned: int) -> str:
    saved = path.relative_to(inputs.ROOT).as_posix()
    return f"{reason}\n{done}/{planned} trials done, saved in {saved}\n{advice}"


def _run_trial(
    suite: Suite,
    case: Case,
    trial: dict[str, Any],
    frozen: dict[str, Any],
    evidence: Path,
    executable: Sequence[str],
    save,
) -> _Stop | None:
    """Do what is left of one trial. Return why the batch has to stop, if it has to."""
    timeout_s, version = frozen["runtime_limits"]["agent_timeout_s"], frozen["runtime_version"]
    folder = evidence / trial["trial_id"]
    folder.mkdir(parents=True, exist_ok=True)

    while _needs_agent(trial):
        number = len(trial["attempts"]) + 1
        # A fresh folder each time: a run that was killed must not leave calls in a later server log.
        attempt_folder = Path(tempfile.mkdtemp(prefix=f"attempt-{number}-", dir=folder))
        started_at = datetime.now(UTC)
        result, trace = sessions.run_executor(
            case, trial["config"], timeout_s, attempt_folder, executable, version
        )
        _add_attempt(case, trial, attempt_folder, started_at, result, trace)
        save()
        if result.status is Status.INTERRUPTED:
            return _why_stop(suite, "agent", trial["attempts"][-1], version)

    for kind, who in READERS.items():
        if _needs_reading(trial, kind):
            reading = _read_answer(case, trial, kind, folder, executable, version, save)
            if reading.interrupted:
                return _why_stop(suite, who, trial["attempts"][-1][kind][-1], version)
    return None


def _read_answer(
    case: Case,
    trial: dict[str, Any],
    kind: str,
    folder: Path,
    executable: Sequence[str],
    version: str,
    save,
) -> sessions.Reading:
    attempt = trial["attempts"][-1]
    effort = sessions.EXTRACTOR_EFFORT if kind == "extract_calls" else sessions.JUDGE_EFFORT

    def keep(call: Result) -> None:
        record, removed = remove_private_data(sessions.session_record(call, effort), REMOVED_BY_READER)
        position = f"{kind}[{len(attempt[kind])}]"
        attempt["private_data_removed"] += [f"{position}.{path}" for path in removed]
        attempt[kind].append(record)
        _grade_trial(case, trial)
        save()

    evidence = Path(tempfile.mkdtemp(prefix=f"{READERS[kind]}-{attempt['attempt_no']}-", dir=folder))
    options = {"after_call": keep, "failed_before": _failures(attempt[kind]), "cli_version": version}
    if kind == "extract_calls":
        return sessions.run_extractor(case, trial["answer"], evidence, executable, **options)
    trace = _stored_trace(attempt["trace"])
    return sessions.run_judge(case, trial["answer"], trace, evidence, executable, **options)


def _add_attempt(
    case: Case,
    trial: dict[str, Any],
    folder: Path,
    started_at: datetime,
    result: Result,
    trace: Trace,
) -> None:
    attempt = {
        "attempt_no": len(trial["attempts"]) + 1,
        "started_at": _stamp(started_at),
        **sessions.session_record(result, sessions.EXECUTOR_EFFORT),
        "tool_events": [asdict(event) for event in trace.events],
        "trace": sessions.trace_record(trace),
        **{kind: [] for kind in READERS},
    }
    # Cleaned before it is stored, graded or shown to another model, so all of them see the same text
    # and a resumed batch grades exactly like one that never stopped.
    attempt, removed = remove_private_data(attempt, REMOVED)
    attempt["private_data_removed"] = removed
    # Names the folder of raw evidence, which tells a later resume that this run is recorded.
    attempt["evidence"] = folder.name
    trial["attempts"].append(attempt)
    _grade_trial(case, trial)


def _grade_trial(case: Case, trial: dict[str, Any]) -> None:
    """Fill in the graded fields from the last attempt, the one that counts."""
    attempt = trial["attempts"][-1] if trial["attempts"] else None
    execution, trace, readings = None, None, {}
    if attempt:
        trace = _stored_trace(attempt["trace"])
        execution = _stored_result(attempt, trace.stream)
        readings = {kind: _stored_result(attempt[kind][-1], ()) for kind in READERS if attempt[kind]}
    result = grade(case, execution, trace, readings.get("extract_calls"), readings.get("judge_calls"))
    attempt = attempt or {}
    removed = [
        f"attempts[{i}].{path}"
        for i, earlier in enumerate(trial["attempts"])
        for path in earlier["private_data_removed"]
    ]
    flags = result.flags | ({Flag.PRIVATE_DATA_REMOVED: removed} if removed else {})
    trial.update(
        started_at=attempt.get("started_at"),
        duration_ms=attempt.get("duration_ms"),
        execution_status=attempt.get("status"),
        actual_model=attempt.get("actual_model"),
        answer=attempt.get("output"),
        extraction=result.extraction,
        tool_events=attempt.get("tool_events", []),
        rule_results=result.rule_results,
        r05_causes=result.r05_causes,
        milestones=result.milestones,
        judge_results=result.judge_results,
        outcome=result.outcome,
        layers=result.layers,
        flags=flags,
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
