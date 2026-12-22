"""One real run on C01 to check the plumbing before the batch. Never part of any metric."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from skill_eval import inputs, sessions
from skill_eval.artifacts import write_artifact
from skill_eval.claude_cli import Result, Status

PILOT_CASE, PILOT_CONFIG = "C01", "SKILL"
PILOT_TIMEOUT_S = 300
MIN_BATCH_TIMEOUT_S = 120
PILOT_ARTIFACT = inputs.ROOT / "artifacts" / "pilot.json"


def batch_timeout_s(pilot_duration_ms: int) -> int:
    """Three times the pilot, rounded up to a second, and at least two minutes."""
    return max(MIN_BATCH_TIMEOUT_S, -(-3 * pilot_duration_ms // 1000))


def run_pilot() -> bool:
    """Return True when the plan's gate is met: real output, reliable trace and a judge answer."""
    if PILOT_ARTIFACT.exists():
        raise SystemExit(f"{PILOT_ARTIFACT} already exists. Move it away first so no evidence is lost.")
    started_at = datetime.now(UTC)
    evidence_dir = inputs.ROOT / ".local" / "pilot" / started_at.strftime("%Y%m%dT%H%M%SZ")
    case = inputs.load_case(PILOT_CASE)

    executor, trace = sessions.run_executor(case, PILOT_CONFIG, PILOT_TIMEOUT_S, evidence_dir / "executor")
    completed = executor.status is Status.COMPLETED
    judge = sessions.run_judge(case, executor.output, trace, evidence_dir / "judge") if completed else None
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
        "executor": _session_record(executor, sessions.EXECUTOR_EFFORT),
        "trace": {
            "reliable": trace.reliable,
            "server": None if trace.server is None else [asdict(event) for event in trace.server],
            "stream": [asdict(event) for event in trace.stream],
        },
        "judge": None if judge is None else _session_record(judge, sessions.JUDGE_EFFORT),
    }
    write_artifact(PILOT_ARTIFACT, record)
    return all(gate.values())


def _session_record(result: Result, effort: str) -> dict[str, Any]:
    return {
        "status": result.status,
        "error": result.error,
        "actual_model": result.actual_model,
        "effort": effort,
        "cli_version": result.cli_version,
        "duration_ms": result.duration_ms,
        "raw_output": result.submission,
        "output": result.output,
    }
