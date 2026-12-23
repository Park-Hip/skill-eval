from __future__ import annotations

import json
import statistics
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from skill_eval import claude_cli, sessions
from skill_eval.artifacts import REMOVED, REMOVED_BY_READER, remove_private_data, write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.gold import gold_path
from skill_eval.grading import FINISHED, PRIVATE_DATA_REMOVED, grade
from skill_eval.marks import Layer, Mark, Verdict
from skill_eval.pack_shapes import LEVELS
from skill_eval.packs import ROOT, Case, Pack, grader_hashes, not_approved, read
from skill_eval.readers import reader_names, reader_of
from skill_eval.trace import ToolEvent, Trace

TRY_TIMEOUT_S = 300
MIN_BATCH_TIMEOUT_S = 120


@dataclass(frozen=True)
class Suite:
    pack: Pack
    command: str
    name: str
    used_for: str
    repeats: int

    @property
    def folder(self) -> Path:
        return ROOT / "artifacts" / self.pack.id / self.name

    @property
    def evidence(self) -> Path:
        return ROOT / ".local" / self.pack.id / self.name

    @property
    def cases(self) -> tuple[Case, ...]:
        return self.pack.cases_for(self.used_for)

    @property
    def plan(self) -> tuple[tuple[str, str, int], ...]:
        ways = [way.id for way in self.pack.ways]
        return tuple(
            (case.id, ways[(first + i) % len(ways)], repeat)
            for repeat in range(1, self.repeats + 1)
            for first, case in enumerate(self.cases, repeat - 1)
            for i in range(len(ways))
        )

    @property
    def again(self) -> str:
        return f"skill-eval {self.command} {self.pack.id}"


def batch_of(pack: Pack) -> Suite:
    return Suite(pack, "batch", "batches", "conclusion", pack.repeats)


def try_of(pack: Pack) -> Suite:
    return Suite(pack, "try", "tries", "improvement", 1)


class Conclusion(StrEnum):
    NOT_READY = "NOT_READY"
    NEEDS_FIXES = "NEEDS_FIXES"
    INCONCLUSIVE = "INCONCLUSIVE"
    FITS_WHAT_WAS_TRIED = "FITS_WHAT_WAS_TRIED"


class Refused(Exception):
    pass


class Stopped(Exception):
    pass


def run_batch(suite: Suite, executable: Sequence[str] = ("claude",), new: bool = False) -> Path:
    unfinished = None if new else _unfinished(suite)
    timeout_s, runtime_version = _check_gates(suite, executable, unfinished and unfinished[1]["metadata"])
    now = datetime.now(UTC)
    if unfinished:
        path, record = unfinished
        record["metadata"]["resumes"].append(
            {"resumed_at": _stamp(now), "git_commit": git("rev-parse", "HEAD")}
        )
        _catch_up(suite, record, timeout_s, suite.evidence / path.parent.name)
    else:
        run_id, path = _new_batch(suite, now)
        frozen = _frozen(suite, timeout_s, runtime_version)
        record = {
            "metadata": {
                "run_id": run_id,
                "started_at": _stamp(now),
                "finished_at": None,
                "pack": suite.pack.id,
                **frozen,
                "git_commit": git("rev-parse", "HEAD"),
                "resumes": [],
            },
            "skills": _skill_records(suite),
            "cases": [case_record(case) for case in suite.cases],
            "trials": [_new_trial(suite.pack, *one) for one in suite.plan],
        }

    def save() -> None:
        record["summary"] = summarize(suite.pack, record["trials"])
        write_artifact(path, record)

    try:
        _run_what_is_left(suite, record, path, executable, save)
    except KeyboardInterrupt:
        kept = _read_artifact(path).get("trials", [])
        advice = f"Run the same command to continue: {suite.again}"
        done = sum(_is_done(suite.pack, trial) for trial in kept)
        raise Stopped(_stop_message("Stopped with Ctrl+C.", advice, path, done, len(suite.plan))) from None
    return path


def _run_what_is_left(
    suite: Suite, record: dict[str, Any], path: Path, executable: Sequence[str], save: Callable[[], None]
) -> None:
    trials = record["trials"]

    def done() -> int:
        return sum(_is_done(suite.pack, trial) for trial in trials)

    save()
    if record["metadata"]["resumes"]:
        print(f"Resuming {suite.command} {path.parent.name}: {done()}/{len(trials)} trials done.", flush=True)
    for number, trial in enumerate(trials, 1):
        if _is_done(suite.pack, trial):
            continue
        label = f"[{number}/{len(trials)}] {trial['trial_id']}"
        print(f"{label}: running", flush=True)
        evidence = suite.evidence / path.parent.name
        stop = _run_trial(suite, trial, record["metadata"], evidence, executable, save)
        if _is_done(suite.pack, trial):
            seconds = trial["duration_ms"] / 1000
            print(f"{label}: {trial['verdict']} ({trial['execution_status']}, {seconds:.1f} s)", flush=True)
        if stop and (stop.changed_version or done() < len(trials)):
            raise Stopped(_stop_message(stop.reason, stop.advice, path, done(), len(trials)))
    record["metadata"]["finished_at"] = _stamp(datetime.now(UTC))
    save()


def _catch_up(suite: Suite, record: dict[str, Any], timeout_s: float, evidence: Path) -> None:
    record["skills"] = _skill_records(suite)
    record["cases"] = [case_record(case) for case in suite.cases]
    for trial in record["trials"]:
        trial["complexity"] = suite.pack.case(trial["case_id"]).level
        grade_trial(suite.pack, trial)
        if not _is_done(suite.pack, trial):
            _add_killed_attempts(suite.pack, trial, timeout_s, evidence / trial["trial_id"])


def _add_killed_attempts(pack: Pack, trial: dict[str, Any], timeout_s: float, folder: Path) -> None:
    known = {attempt["evidence"] for attempt in trial["attempts"]}
    lost = [p.parent for p in folder.glob("attempt-*/stream.jsonl") if p.parent.name not in known]
    for attempt_folder in sorted(lost, key=_launched_at):
        launched = _launched_at(attempt_folder)
        duration_ms = max(0, round(((attempt_folder / "stream.jsonl").stat().st_mtime - launched) * 1000))
        result, trace = sessions.read_killed_executor(
            pack, pack.case(trial["case_id"]), trial["config"], timeout_s, attempt_folder, duration_ms
        )
        started_at = datetime.fromtimestamp(launched, UTC)
        _add_attempt(pack, trial, attempt_folder, started_at, result, trace)


def _launched_at(attempt_folder: Path) -> float:
    settings = attempt_folder / "mcp.json"
    return (settings if settings.exists() else attempt_folder / "stream.jsonl").stat().st_mtime


def _unfinished(suite: Suite) -> tuple[Path, dict[str, Any]] | None:
    records = [(path, _read_artifact(path)) for path in suite.folder.glob("*/run.json")]
    if not records:
        return None
    path, record = max(records, key=lambda item: item[1]["metadata"]["started_at"])
    return None if record["metadata"]["finished_at"] else (path, record)


def _frozen(suite: Suite, timeout_s: float | None, runtime_version: str | None) -> dict[str, Any]:
    return {
        "input_hashes": suite.pack.hashes,
        "runtime_version": runtime_version,
        "executor_model": sessions.EXECUTOR_MODEL,
        "executor_effort": sessions.EXECUTOR_EFFORT,
        "grader_model": sessions.GRADER_MODEL,
        "grader_effort": sessions.GRADER_EFFORT,
        "runtime_limits": {"agent_timeout_s": timeout_s, "grader_timeout_s": sessions.GRADER_TIMEOUT_S},
    }


def _changes(before: dict[str, Any], now: dict[str, Any]) -> list[str]:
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


def summarize(pack: Pack, trials: list[dict[str, Any]]) -> dict[str, Any]:
    ran = {trial["config"] for trial in trials}
    ways = [way for way in pack.ways if way.id in ran]
    names = [milestone.id for milestone in pack.milestones]

    def compare(chosen: list[dict[str, Any]]) -> dict[str, Any]:
        return {way.id: _metrics([t for t in chosen if t["config"] == way.id], names) for way in ways}

    return {
        "configs": compare(trials),
        "conclusions": {
            way.id: _conclude([t for t in trials if t["config"] == way.id]) for way in ways if way.skill
        },
        "by_complexity": {
            level: compare(chosen)
            for level in LEVELS
            if (chosen := [t for t in trials if t["complexity"] == level])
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


def _metrics(trials: list[dict[str, Any]], names: list[str]) -> dict[str, Any]:
    verdicts = [trial["verdict"] for trial in trials]
    counted = [t for t in trials if t["execution_status"] in FINISHED and t["verdict"] != Verdict.UNKNOWN]
    answered = [t for t in trials if t["execution_status"] == Status.COMPLETED]
    case_ids = {trial["case_id"] for trial in trials}
    not_passed = {trial["case_id"] for trial in trials if trial["verdict"] != Verdict.PASS}
    outcomes = [trial["layers"][Layer.OUTCOME] for trial in trials]
    milestones = {name: _milestone_metrics(trials, name) for name in names}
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
        "outcome_only": _rate(outcomes.count(Verdict.PASS), len(trials))
        | {
            "differs": [
                trial["trial_id"]
                for trial, outcome in zip(trials, outcomes, strict=True)
                if (outcome == Verdict.PASS) != (trial["verdict"] == Verdict.PASS)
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
        "broken": marks.count(Mark.BROKEN),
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
    problems, timeout_s = [], TRY_TIMEOUT_S
    if suite.command == "batch":
        problems += not_approved(suite.pack)
        if dirty := git("status", "--porcelain", "--untracked-files=all", "--", ".", *_results()):
            problems.append(f"the working tree is not clean:\n{dirty}")
        timeout_s = _tried_timeout_s(suite.pack)
        if not timeout_s:
            problems.append(
                "no try in which every agent answered and every log can be trusted. "
                f"Run `{try_of(suite.pack).again}`."
            )
        problems += _gold_problems(suite.pack)

    version = claude_cli.version(executable)
    if version is None:
        problems.append(f"`{' '.join(executable)} --version` did not answer.")
    if frozen:
        now = _frozen(suite, timeout_s, version)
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
                f"and start another with `{suite.again} --new`.",
            )
    if problems:
        raise Refused("\n".join(problems))
    return timeout_s, version


def _tried_timeout_s(pack: Pack) -> int | None:
    longest = []
    for path in try_of(pack).folder.glob("*/run.json"):
        record = _read_artifact(path)
        last = [trial["attempts"][-1] for trial in record["trials"] if trial["attempts"]]
        if record["metadata"]["finished_at"] and all(
            one["status"] == Status.COMPLETED and one["trace"]["reliable"] for one in last
        ):
            longest.append(max(one["duration_ms"] for one in last))
    return batch_timeout_s(max(longest)) if longest else None


def batch_timeout_s(longest_ms: int) -> int:
    return max(MIN_BATCH_TIMEOUT_S, -(-3 * longest_ms // 1000))


def _gold_problems(pack: Pack) -> list[str]:
    path = gold_path(pack)
    gold = _read_artifact(path)
    command = f"skill-eval gold {pack.id}"
    if not gold:
        return [f"no gold result in {path.relative_to(ROOT).as_posix()}. Run `{command}`."]
    now, graded = grader_hashes(pack.hashes), grader_hashes(gold["input_hashes"])
    if changed := sorted(name for name in now.keys() | graded.keys() if now.get(name) != graded.get(name)):
        return [f"gold was graded on other inputs ({', '.join(changed)}). Run `{command}` again."]
    if wrong := [fixture["id"] for fixture in gold["fixtures"] if not fixture["gate_match"]]:
        return [
            f"gold has a criterion wrong in {', '.join(wrong)}. Read {path.relative_to(ROOT).as_posix()}."
        ]
    return []


def _read_artifact(path: Path) -> dict[str, Any]:
    return json.loads(read(path)) if path.exists() else {}


def _results() -> list[str]:
    return [f":(exclude,glob)artifacts/*/{name}/**" for name in ("batches", "tries")]


def git(*arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(ROOT), *arguments], capture_output=True, encoding="utf-8", check=True
    )
    return done.stdout.strip()


def _new_batch(suite: Suite, started_at: datetime) -> tuple[str, Path]:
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
    names = ("written_by", "left_out", "body")
    return [
        {"config": way.id, **{name: getattr(way, name) for name in names}}
        for way in suite.pack.ways
        if way.skill
    ]


def case_record(case: Case) -> dict[str, Any]:
    names = (
        "title",
        "prompt",
        "data",
        "group",
        "used_for",
        "ending",
        "answer",
        "complexity",
        "details",
        "criteria",
    )
    return {"case_id": case.id, **{name: getattr(case, name) for name in names}, "level": case.level}


def _new_trial(pack: Pack, case_id: str, config: str, repeat: int) -> dict[str, Any]:
    trial = {
        "trial_id": f"{case_id}-{config}-{repeat}",
        "case_id": case_id,
        "config": config,
        "repeat": repeat,
        "complexity": pack.case(case_id).level,
        "source_type": "LIVE",
        "attempts": [],
    }
    grade_trial(pack, trial)
    return trial


def _needs_agent(trial: dict[str, Any]) -> bool:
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


def _needs_reading(trial: dict[str, Any], name: str) -> bool:
    if trial["answer"] is None:
        return False
    calls = trial["attempts"][-1]["readings"].get(name, [])
    if not calls or calls[-1]["status"] == Status.INTERRUPTED:
        return True
    return calls[-1]["status"] in sessions.READER_RETRY and _failures(calls) < sessions.INFRA_TRIES


def _is_done(pack: Pack, trial: dict[str, Any]) -> bool:
    names = reader_names(pack, pack.case(trial["case_id"]))
    return not _needs_agent(trial) and not any(_needs_reading(trial, name) for name in names)


@dataclass(frozen=True)
class _Stop:
    reason: str
    advice: str
    changed_version: bool


def _why_stop(suite: Suite, who: str, session: dict[str, Any], frozen_version: str) -> _Stop:
    version = session["cli_version"]
    if version and version != frozen_version:
        return _Stop(
            f"Claude Code changed during the batch: the batch is frozen at {frozen_version}, "
            f"but the {who} ran {version}. That session does not count.",
            f"Restore Claude Code {frozen_version} and run the same command to continue: "
            f"{suite.again}\n"
            f"Or keep this {suite.command} as it is and start another with: {suite.again} --new",
            True,
        )
    return _Stop(
        f"The {who} is out of quota or logged out ({session['error']}).",
        f"Once the account works again, run the same command to continue: {suite.again}",
        False,
    )


def _stop_message(reason: str, advice: str, path: Path, done: int, planned: int) -> str:
    saved = path.relative_to(ROOT).as_posix()
    return f"{reason}\n{done}/{planned} trials done, saved in {saved}\n{advice}"


def _run_trial(
    suite: Suite,
    trial: dict[str, Any],
    frozen: dict[str, Any],
    evidence: Path,
    executable: Sequence[str],
    save: Callable[[], None],
) -> _Stop | None:
    pack = suite.pack
    case = pack.case(trial["case_id"])
    timeout_s, version = frozen["runtime_limits"]["agent_timeout_s"], frozen["runtime_version"]
    folder = evidence / trial["trial_id"]
    folder.mkdir(parents=True, exist_ok=True)

    while _needs_agent(trial):
        number = len(trial["attempts"]) + 1
        attempt_folder = Path(tempfile.mkdtemp(prefix=f"attempt-{number}-", dir=folder))
        started_at = datetime.now(UTC)
        result, trace = sessions.run_executor(
            pack, case, trial["config"], timeout_s, attempt_folder, executable, version
        )
        _add_attempt(pack, trial, attempt_folder, started_at, result, trace)
        save()
        if result.status is Status.INTERRUPTED:
            return _why_stop(suite, "agent", trial["attempts"][-1], version)

    for name in reader_names(pack, case):
        if _needs_reading(trial, name):
            reading = _read_answer(pack, case, trial, name, folder, executable, version, save)
            if reading.interrupted:
                last = trial["attempts"][-1]["readings"][name][-1]
                return _why_stop(suite, f"grader of {name}", last, version)
    return None


def _read_answer(
    pack: Pack,
    case: Case,
    trial: dict[str, Any],
    name: str,
    folder: Path,
    executable: Sequence[str],
    version: str,
    save: Callable[[], None],
) -> sessions.Reading:
    attempt = trial["attempts"][-1]
    calls = attempt["readings"].setdefault(name, [])

    def keep(call: Result) -> None:
        record, removed = remove_private_data(
            sessions.session_record(call, sessions.GRADER_EFFORT), REMOVED_BY_READER
        )
        position = f"readings.{name}[{len(calls)}]"
        attempt["private_data_removed"] += [f"{position}.{path}" for path in removed]
        calls.append(record)
        grade_trial(pack, trial)
        save()

    evidence = Path(tempfile.mkdtemp(prefix=f"{name}-{attempt['attempt_no']}-", dir=folder))
    reader = reader_of(pack, case, name, trial["answer"], stored_trace(attempt["trace"]))
    return sessions.run_reader(reader, evidence, executable, keep, _failures(calls), version)


def _add_attempt(
    pack: Pack,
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
        "readings": {},
    }
    attempt, removed = remove_private_data(attempt, REMOVED)
    attempt["private_data_removed"] = removed
    attempt["evidence"] = folder.name
    trial["attempts"].append(attempt)
    grade_trial(pack, trial)


def grade_trial(pack: Pack, trial: dict[str, Any]) -> None:
    attempt = trial["attempts"][-1] if trial["attempts"] else None
    execution, trace, readings = None, None, {}
    if attempt:
        trace = stored_trace(attempt["trace"])
        execution = stored_result(attempt, trace.stream)
        readings = {name: stored_result(calls[-1]) for name, calls in attempt["readings"].items() if calls}
    result = grade(pack, pack.case(trial["case_id"]), execution, trace, readings)
    attempt = attempt or {}
    removed = [
        f"attempts[{i}].{path}"
        for i, earlier in enumerate(trial["attempts"])
        for path in earlier["private_data_removed"]
    ]
    trial.update(
        started_at=attempt.get("started_at"),
        duration_ms=attempt.get("duration_ms"),
        execution_status=attempt.get("status"),
        actual_model=attempt.get("actual_model"),
        answer=attempt.get("output"),
        tool_events=attempt.get("tool_events", []),
        error=attempt.get("error"),
        **grade_record(result),
    )
    if removed:
        trial["flags"][PRIVATE_DATA_REMOVED] = removed


def grade_record(result: Any) -> dict[str, Any]:
    return {
        "verdict": result.verdict,
        "layers": result.layers,
        "criteria": {name: asdict(found) for name, found in result.criteria.items()},
        "milestones": result.milestones,
        "flags": dict(result.flags),
        "details": result.details,
    }


def stored_result(record: dict[str, Any], tool_events: tuple[ToolEvent, ...] = ()) -> Result:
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


def stored_trace(record: dict[str, Any]) -> Trace:
    server = record["server"]
    return Trace(
        None if server is None else tuple(ToolEvent(**event) for event in server),
        tuple(ToolEvent(**event) for event in record["stream"]),
    )
