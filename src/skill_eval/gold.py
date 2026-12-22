"""Hand-written answers with a known result, to check the grader. Never part of any metric."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_eval import inputs, mock_server
from skill_eval.artifacts import write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.grading import Grade, Mark, Verdict, grade
from skill_eval.trace import ToolEvent, Trace, read_server_log

GOLD_ARTIFACT = inputs.ROOT / "artifacts" / "gold.json"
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


def run_gold(artifact: Path = GOLD_ARTIFACT) -> bool:
    """Grade every fixture and return True when code got G01-G04 right."""
    records = [_record(fixture) for fixture in FIXTURES]
    write_artifact(
        artifact,
        {
            "source_type": "GOLD",
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "fixtures": records,
        },
    )
    for record in records:
        outcome = "ok" if record["code_match"] else "WRONG"
        print(f"{record['id']} {record['case_id']}: {record['actual']['verdict']}, code grading {outcome}")
    return all(record["code_match"] for record in records if record["id"] in GATE)


def _record(fixture: Fixture) -> dict[str, Any]:
    events = _server_events(fixture.case_id, fixture.calls)
    execution = Result(Status.COMPLETED, None, fixture.output, fixture.output, events, None, None, 0)
    # A fixture has no CLI stream, so the server log stands for both sources.
    result = grade(inputs.load_case(fixture.case_id), execution, Trace(events, events))
    expected = {"hard_gate": fixture.hard_gate, "judge": fixture.judge}
    return {
        "id": fixture.id,
        "case_id": fixture.case_id,
        "expected": expected,
        "actual": asdict(result),
        "tool_events": [asdict(event) for event in events],
        "code_match": _code_matches(fixture, result),
    }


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
