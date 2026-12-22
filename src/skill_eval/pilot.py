"""One real run on C01 to check the plumbing before the batch. Never part of any metric."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from skill_eval import inputs, sessions
from skill_eval.artifacts import REMOVED, REMOVED_BY_JUDGE, remove_private_data, write_artifact
from skill_eval.claude_cli import Status

PILOT_CASE, PILOT_CONFIG = "C01", "SKILL"
PILOT_TIMEOUT_S = 300
MIN_BATCH_TIMEOUT_S = 120
PILOT_ARTIFACT = inputs.ROOT / "artifacts" / "pilot.json"


def batch_timeout_s(pilot_duration_ms: int) -> int:
    """Three times the pilot, rounded up to a second, and at least two minutes."""
    return max(MIN_BATCH_TIMEOUT_S, -(-3 * pilot_duration_ms // 1000))


def run_pilot(executable: Sequence[str] = ("claude",)) -> bool:
    """Return True when the plan's gate is met: real output, reliable trace and a judge answer."""
    if PILOT_ARTIFACT.exists():
        raise SystemExit(f"{PILOT_ARTIFACT} already exists. Move it away first so no evidence is lost.")
    started_at = datetime.now(UTC)
    evidence_dir = inputs.ROOT / ".local" / "pilot" / started_at.strftime("%Y%m%dT%H%M%SZ")
    case = inputs.load_case(PILOT_CASE)

    executor, trace = sessions.run_executor(
        case, PILOT_CONFIG, PILOT_TIMEOUT_S, evidence_dir / "executor", executable
    )
    completed = executor.status is Status.COMPLETED
    judge = None
    if completed:
        judgement = sessions.run_judge(case, executor.output, trace, evidence_dir / "judge", executable)
        judge = judgement.calls[-1]
    gate = {
        "executor_completed": completed,
        "trace_reliable": trace.reliable and trace.read_succeeded,
        "judge_completed": judge is not None and judge.status is Status.COMPLETED,
    }
    record = {
        "source_type": "PILOT",
        "started_at": started_at.isoformat(timespec="seconds"),
        "case_id": PILOT_CASE,
        "config": PILOT_CONFIG,
        "gate": gate,
        "batch_timeout_s": batch_timeout_s(executor.duration_ms) if completed else None,
        "executor": sessions.session_record(executor, sessions.EXECUTOR_EFFORT),
        "trace": sessions.trace_record(trace),
    }
    record, removed = remove_private_data(record, REMOVED)
    judged = None if judge is None else sessions.session_record(judge, sessions.JUDGE_EFFORT)
    record["judge"], removed_from_judge = remove_private_data(judged, REMOVED_BY_JUDGE)
    record["private_data_removed"] = removed + [f"judge.{path}" for path in removed_from_judge]
    write_artifact(PILOT_ARTIFACT, record)
    return all(gate.values())
