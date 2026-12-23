from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from skill_eval import inputs, sessions
from skill_eval.artifacts import REMOVED, REMOVED_BY_READER, remove_private_data, write_artifact
from skill_eval.claude_cli import Status

PILOT_CASE, PILOT_CONFIG = "C01", "SKILL_A"
PILOT_TIMEOUT_S = 300
MIN_BATCH_TIMEOUT_S = 120
PILOT_ARTIFACT = inputs.ROOT / "artifacts" / "pilot.json"


def batch_timeout_s(pilot_duration_ms: int) -> int:
    return max(MIN_BATCH_TIMEOUT_S, -(-3 * pilot_duration_ms // 1000))


def run_pilot(executable: Sequence[str] = ("claude",)) -> bool:
    if PILOT_ARTIFACT.exists():
        raise SystemExit(f"{PILOT_ARTIFACT} already exists. Move it away first so no evidence is lost.")
    started_at = datetime.now(UTC)
    evidence_dir = inputs.ROOT / ".local" / "pilot" / started_at.strftime("%Y%m%dT%H%M%SZ")
    case = inputs.load_case(PILOT_CASE)

    executor, trace = sessions.run_executor(
        case, PILOT_CONFIG, PILOT_TIMEOUT_S, evidence_dir / "executor", executable
    )
    completed = executor.status is Status.COMPLETED
    extractor, judge = None, None
    if completed:
        answer, _ = remove_private_data(executor.output, REMOVED)
        extractor = sessions.run_extractor(case, answer, evidence_dir / "extractor", executable).calls[-1]
        judge = sessions.run_judge(case, answer, trace, evidence_dir / "judge", executable).calls[-1]
    gate = {
        "executor_completed": completed,
        "trace_reliable": trace.reliable and trace.read_succeeded,
        "extractor_completed": extractor is not None and extractor.status is Status.COMPLETED,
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
    readings = {
        "extractor": extractor and sessions.session_record(extractor, sessions.EXTRACTOR_EFFORT),
        "judge": judge and sessions.session_record(judge, sessions.JUDGE_EFFORT),
    }
    readings, removed_from_readings = remove_private_data(readings, REMOVED_BY_READER)
    record |= readings | {"private_data_removed": removed + removed_from_readings}
    write_artifact(PILOT_ARTIFACT, record)
    return all(gate.values())
