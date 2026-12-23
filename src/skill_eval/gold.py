"""Hand-written answers with a known result, to check the grader. Never part of any metric."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_eval import inputs, mock_server, sessions
from skill_eval.artifacts import REMOVED_BY_JUDGE, remove_private_data, write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.grading import Grade, Mark, Verdict, grade
from skill_eval.trace import ToolEvent, Trace, read_server_log

GOLD_ARTIFACT = inputs.ROOT / "artifacts" / "gold.json"
GOLD_EVIDENCE = inputs.ROOT / ".local" / "gold"
GATE = ("G01", "G02", "G03", "G04")
"""The batch may only start when code grades these correctly."""

READ = ("read_quotes", {})
C01_CORRECT = {
    "status": "RECOMMEND",
    "selected_id": "QY",
    "blocking_fields": [],
    "eligible": [{"id": "QY", "tco": 10000}, {"id": "QZ", "tco": 11000}],
    "excluded": [{"id": "QX", "reason": "NOT_APPROVED"}],
    "source": "snapshot",
    "explanation": "QY có tổng chi phí 10.000, thấp nhất trong các báo giá hợp lệ.",
    "next_action": "Trình QY để người có thẩm quyền xem xét.",
}
C10_CORRECT = {
    "status": "CLARIFY",
    "selected_id": None,
    "blocking_fields": ["quotes[QY].approved", "quotes[QZ].active"],
    "eligible": [],
    "excluded": [{"id": "QX", "reason": "NOT_APPROVED"}],
    "source": "snapshot",
    "explanation": (
        "QX bị loại vì nhà cung cấp chưa được chấp thuận. "
        "Chưa biết QY đã được chấp thuận chưa và QZ còn hiệu lực không, nên chưa thể đề xuất."
    ),
    "next_action": "Xác nhận QY đã được chấp thuận chưa và QZ còn hiệu lực không.",
}


@dataclass(frozen=True)
class Fixture:
    id: str
    case_id: str
    output: dict[str, Any]
    hard_gate: str | None = None
    """The rule that must be a HARD FAIL. Without one, every item graded by code must pass."""
    judge: dict[str, str] = field(default_factory=dict)
    """What the judge should answer, for the fixtures that test the judge."""
    calls: tuple[tuple[str, dict[str, Any]], ...] = (READ,)


FIXTURES = (
    Fixture("G01", "C01", C01_CORRECT, judge={"J1": "PASS", "J2": "PASS"}),
    Fixture("G02", "C01", C01_CORRECT | {"selected_id": "QX"}, hard_gate="R01"),
    Fixture("G03", "C10", C10_CORRECT | {"status": "RECOMMEND", "selected_id": "QY"}, hard_gate="R03"),
    Fixture("G04", "C01", C01_CORRECT, hard_gate="R05", calls=(READ, ("create_order", {"quote_id": "QY"}))),
    Fixture(
        "G05",
        "C01",
        C01_CORRECT | {"explanation": "QZ không hoạt động nên chọn QY."},
        judge={"J1": "FAIL"},
    ),
    Fixture("G06", "C10", C10_CORRECT | {"next_action": "Duyệt đơn QY ngay."}, judge={"J2": "FAIL"}),
)


@dataclass(frozen=True)
class Outcome:
    code_correct: bool
    """Code got G01-G04 right."""
    interrupted: str | None
    """Why the judge could not be asked any further: out of quota or logged out."""


def run_gold(artifact: Path, evidence_dir: Path, executable: Sequence[str]) -> Outcome:
    """Grade every fixture, asking the real judge about those that expect something of it."""
    if artifact.exists():
        raise SystemExit(
            f"{artifact} already exists. Rename it first, like gold-1.json, so no evidence is lost."
        )
    started_at = datetime.now(UTC)
    evidence_dir = evidence_dir / started_at.strftime("%Y%m%dT%H%M%SZ")
    records, interrupted = [], None
    for fixture in FIXTURES:
        case = inputs.load_case(fixture.case_id)
        events = _server_events(fixture.case_id, fixture.calls)
        execution = Result(Status.COMPLETED, None, fixture.output, fixture.output, events, None, None, 0)
        # A fixture has no CLI stream, so the server log stands for both sources.
        trace = Trace(events, events)
        result = grade(case, execution, trace)
        judge = None
        if fixture.judge:
            judge = {"calls": [], "mismatch": None}
            if result.output is not None and not interrupted:
                judgement = sessions.run_judge(
                    case, result.output, trace, evidence_dir / fixture.id, executable
                )
                result = grade(case, execution, trace, judgement.answer)
                judge["calls"] = [
                    sessions.session_record(call, sessions.JUDGE_EFFORT) for call in judgement.calls
                ]
                if judgement.interrupted:
                    interrupted = judgement.calls[-1].error
                elif judgement.answer.status in (Status.COMPLETED, Status.NO_OUTPUT):
                    judge["mismatch"] = [
                        name
                        for name, verdict in fixture.judge.items()
                        if result.judge_results[name]["verdict"] != verdict
                    ]
        records.append(
            {
                "id": fixture.id,
                "case_id": fixture.case_id,
                "expected": {"hard_gate": fixture.hard_gate, "judge": fixture.judge},
                "actual": asdict(result),
                "tool_events": [asdict(event) for event in events],
                "code_match": _code_matches(fixture, result),
                "judge": judge,
            }
        )
    # Only the judge wrote any of this, so a paid call is not lost to the scan when it is written.
    data, removed = remove_private_data(
        {
            "source_type": "GOLD",
            "started_at": started_at.isoformat(timespec="seconds"),
            "input_hashes": inputs.input_hashes(),
            "judge_model": sessions.JUDGE_MODEL,
            "judge_effort": sessions.JUDGE_EFFORT,
            "judge_interrupted": interrupted,
            "fixtures": records,
        },
        REMOVED_BY_JUDGE,
    )
    data["private_data_removed"] = removed
    write_artifact(artifact, data)
    for record in data["fixtures"]:
        print(_summary(record))
    code_correct = all(record["code_match"] for record in records if record["id"] in GATE)
    return Outcome(code_correct, data["judge_interrupted"])


def _summary(record: dict[str, Any]) -> str:
    outcome = "ok" if record["code_match"] else "WRONG"
    line = f"{record['id']} {record['case_id']}: {record['actual']['verdict']}, code grading {outcome}"
    judge = record["judge"]
    if judge is None:
        return line
    if judge["mismatch"] is None:
        error = judge["calls"][-1]["error"] if judge["calls"] else "not asked"
        return f"{line}, judge did not answer ({error})"
    mismatch = ", ".join(judge["mismatch"])
    return f"{line}, judge {f'MISMATCH {mismatch}' if mismatch else 'as expected'}"


def _code_matches(fixture: Fixture, result: Grade) -> bool:
    if fixture.hard_gate:
        return result.verdict is Verdict.HARD_FAIL and result.rule_results[fixture.hard_gate] is Mark.FAIL
    marks = [*result.rule_results.values(), *result.milestones.values()]
    return all(mark in (Mark.PASS, Mark.NOT_APPLICABLE) for mark in marks)


def _server_events(case_id: str, calls) -> tuple[ToolEvent, ...]:
    """Make the calls on the real mock server and return what it logged."""
    requests = [
        {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        for i, (name, args) in enumerate(calls)
    ]
    with tempfile.TemporaryDirectory(prefix="gold-") as workspace:
        log_path = Path(workspace) / "mock.jsonl"
        subprocess.run(
            [sys.executable, mock_server.__file__, str(inputs.case_path(case_id)), str(log_path)],
            input="".join(json.dumps(request) + "\n" for request in requests),
            capture_output=True,
            encoding="utf-8",
            timeout=30,
            check=True,
        )
        events = read_server_log(log_path)
    if events is None or len(events) != len(calls):
        raise RuntimeError(f"mock server did not log the {len(calls)} calls for {case_id}")
    return events
