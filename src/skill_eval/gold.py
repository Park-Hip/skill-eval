from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_eval import sessions
from skill_eval.artifacts import REMOVED_BY_READER, remove_private_data, write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.grading import Grade, grade
from skill_eval.packs import ROOT, Case, Gold, Pack
from skill_eval.readers import reader_names, reader_of
from skill_eval.trace import ToolEvent, Trace, read_server_log


@dataclass(frozen=True)
class Outcome:
    wrong: list[str]
    interrupted: str | None


def gold_path(pack: Pack) -> Path:
    return ROOT / "artifacts" / pack.id / "gold.json"


def run_gold(
    pack: Pack,
    executable: Sequence[str] = ("claude",),
    artifact: Path | None = None,
    evidence_dir: Path | None = None,
) -> Outcome:
    artifact = artifact or gold_path(pack)
    if artifact.exists():
        raise SystemExit(
            f"{artifact} already exists. Rename it first, like gold-1.json, so no evidence is lost."
        )
    started_at = datetime.now(UTC)
    evidence_dir = evidence_dir or ROOT / ".local" / pack.id / "gold"
    evidence_dir = evidence_dir / started_at.strftime("%Y%m%dT%H%M%SZ")
    records, interrupted = [], None
    for one in pack.gold:
        record = _grade_one(pack, one, evidence_dir / one.id, executable, asked=not interrupted)
        interrupted = interrupted or record.pop("interrupted")
        records.append(record)
        print(_summary(record), flush=True)
    data, removed = remove_private_data(
        {
            "source_type": "GOLD",
            "pack": pack.id,
            "started_at": started_at.isoformat(timespec="seconds"),
            "input_hashes": pack.hashes,
            "grader_model": sessions.GRADER_MODEL,
            "grader_effort": sessions.GRADER_EFFORT,
            "interrupted": interrupted,
            "fixtures": records,
        },
        REMOVED_BY_READER,
    )
    data["private_data_removed"] = removed
    write_artifact(artifact, data)
    return Outcome([record["id"] for record in records if not record["gate_match"]], data["interrupted"])


def _grade_one(
    pack: Pack, one: Gold, evidence_dir: Path, executable: Sequence[str], asked: bool
) -> dict[str, Any]:
    case = pack.case(one.case_id)
    events = server_events(pack, case, one.calls)
    trace = Trace(events, events)
    calls: dict[str, list[dict[str, Any]]] = {}
    readings: dict[str, Result] = {}
    interrupted = None
    for name in reader_names(pack, case) if asked else ():
        reading = sessions.run_reader(
            reader_of(pack, case, name, one.answer, trace), evidence_dir / name, executable
        )
        calls[name] = [sessions.session_record(call, sessions.GRADER_EFFORT) for call in reading.calls]
        if reading.interrupted:
            interrupted = reading.calls[-1].error
            break
        readings[name] = reading.answer
    execution = Result(Status.COMPLETED, None, one.answer, one.answer, events, None, None, 0)
    result = grade(pack, case, execution, trace, readings)
    return gold_record(pack, one, result) | {
        "tool_events": [asdict(event) for event in events],
        "readings": calls,
        "interrupted": interrupted,
    }


def gold_record(pack: Pack, one: Gold, result: Grade) -> dict[str, Any]:
    marks = {name: found.mark for name, found in result.criteria.items()}
    must_match = marks if pack.gold_must_match is None else pack.gold_must_match
    differs = [name for name, mark in one.criteria.items() if marks[name] != mark]
    return {
        "id": one.id,
        "case_id": one.case_id,
        "answer": one.answer,
        "expected": {"verdict": one.verdict, "criteria": one.criteria},
        "actual": {
            "verdict": result.verdict,
            "criteria": {name: asdict(found) for name, found in result.criteria.items()},
        },
        "gate_match": not any(name in must_match for name in differs),
        "mismatch": differs + ([] if result.verdict == one.verdict else ["verdict"]),
    }


def _summary(record: dict[str, Any]) -> str:
    gate = "ok" if record["gate_match"] else "WRONG"
    differs = ", ".join(record["mismatch"])
    details = f"MISMATCH {differs}" if differs else "as expected"
    line = f"{record['id']} {record['case_id']}: {record['actual']['verdict']}, gate {gate}, {details}"
    for name, calls in record["readings"].items():
        if calls[-1]["status"] != Status.COMPLETED:
            line += f", grader of {name} did not answer"
    return line


def server_events(pack: Pack, case: Case, calls) -> tuple[ToolEvent, ...]:
    requests = [
        {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        for i, (name, args) in enumerate(calls)
    ]
    with tempfile.TemporaryDirectory(prefix="gold-") as workspace:
        command = sessions.server_command(pack, case, Path(workspace))
        subprocess.run(
            command,
            input="".join(json.dumps(request) + "\n" for request in requests),
            capture_output=True,
            encoding="utf-8",
            timeout=30,
            check=True,
        )
        events = read_server_log(Path(command[-1]))
    if events is None or len(events) != len(calls):
        raise RuntimeError(f"mock server did not log the {len(calls)} calls for {case.id}")
    return events
