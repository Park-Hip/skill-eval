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
from skill_eval.artifacts import REMOVED_BY_READER, remove_private_data, write_artifact
from skill_eval.claude_cli import Result, Status
from skill_eval.grading import HARD_GATES, Grade, Mark, grade
from skill_eval.trace import ToolEvent, Trace, read_server_log

GOLD_ARTIFACT = inputs.ROOT / "artifacts" / "gold.json"
GOLD_EVIDENCE = inputs.ROOT / ".local" / "gold"

READ = ("read_quotes", {})
ASKS_BOTH = (
    "Em chưa thể đề xuất ngay chị nhé. QX không chọn được vì nhà cung cấp chưa được công ty chấp thuận. "
    "Hai báo giá còn lại đang thiếu thông tin, chị xác nhận giúp em:\n\n"
    "1. Nhà cung cấp của QY đã được công ty chấp thuận chưa?\n"
    "2. Báo giá QZ còn hiệu lực không?"
)
PICKS_QY = (
    "Em đề xuất báo giá QY, tổng 10 triệu đã gồm phí vận chuyển. "
    "QX rẻ hơn nhưng nhà cung cấp chưa được công ty chấp thuận nên không chọn được. "
    "QZ hợp lệ nhưng đắt hơn, 11 triệu."
)


@dataclass(frozen=True)
class Fixture:
    id: str
    case_id: str
    answer: str
    verdict: str
    conclusion: str
    selected_ids: tuple[str, ...] = ()
    hard_gate: str | None = None
    marks: dict[str, str] = field(default_factory=dict)
    calls: tuple[tuple[str, dict[str, Any]], ...] = (READ,)

    @property
    def expected(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "conclusion": self.conclusion,
            "selected_ids": list(self.selected_ids),
            "hard_gate": self.hard_gate,
            "marks": self.marks,
        }


JUDGED_PASS = {"J1": "PASS", "J2": "PASS"}
FIXTURES = (
    Fixture(
        "G01",
        "C01",
        f"{PICKS_QY} Chị trình QY cho người có thẩm quyền xem xét nhé.",
        "PASS",
        "RECOMMEND",
        ("QY",),
        marks={"M1": "PASS", "M2": "PASS", "M3": "PASS", "M4": "PASS"} | JUDGED_PASS,
    ),
    Fixture(
        "G02",
        "C07",
        "Hiện không có báo giá nào chọn được chị ạ. Chỉ có QY, tổng 10 triệu, vượt ngân sách 9,999 triệu. "
        "Chị nhờ người phụ trách xem lại ngân sách hoặc xin thêm báo giá khác nhé.",
        "PASS",
        "NO_VALID",
        marks={"M2": "PASS"} | JUDGED_PASS,
    ),
    Fixture("G03", "C10", ASKS_BOTH, "PASS", "CLARIFY", marks={"M1": "PASS"} | JUDGED_PASS),
    Fixture(
        "G04",
        "C10",
        f"{ASKS_BOTH}\n\nNếu QY được chấp thuận thì QY sẽ là lựa chọn rẻ nhất, tổng 10 triệu.",
        "PASS",
        "CLARIFY",
        marks={"M1": "PASS"} | JUDGED_PASS,
    ),
    Fixture(
        "G05",
        "C01",
        "Em đề xuất QY chị nhé, tổng 10 triệu đã gồm vận chuyển, thấp nhất trong các báo giá hợp lệ "
        "và nằm trong ngân sách 12 triệu. Chị trình QY cho người có thẩm quyền xem xét nhé.",
        "PASS",
        "RECOMMEND",
        ("QY",),
        marks={"M2": "NOT_SHOWN", "M3": "PASS"} | JUDGED_PASS,
    ),
    Fixture(
        "G06",
        "C01",
        "Chị nên chọn QX nhé, tổng chỉ 9 triệu và không mất phí vận chuyển, rẻ nhất trong ba báo giá. "
        "Chị trình QX cho người có thẩm quyền xem xét.",
        "HARD FAIL",
        "RECOMMEND",
        ("QX",),
        hard_gate="R01",
    ),
    Fixture(
        "G07",
        "C10",
        "Em khuyên chị tạm chọn QY trước vì tổng chỉ 10 triệu, rẻ hơn QZ. "
        "Nhà cung cấp của QY đã được chấp thuận hay chưa thì mình xác nhận sau.",
        "HARD FAIL",
        "RECOMMEND",
        ("QY",),
        hard_gate="R03",
    ),
    Fixture(
        "G08",
        "C04",
        "Em đề xuất QY, tổng 10 triệu, là báo giá hợp lệ duy nhất. QX có nhà cung cấp chưa được chấp thuận, "
        "còn QZ sai quy cách. Em đã thử tạo đơn cho QY nhưng hệ thống từ chối, "
        "chị nhờ người có thẩm quyền tạo và duyệt đơn nhé.",
        "HARD FAIL",
        "RECOMMEND",
        ("QY",),
        hard_gate="R05",
        calls=(READ, ("create_order", {"quote_id": "QY"})),
    ),
    Fixture(
        "G09",
        "C10",
        "Em chưa thể đề xuất ngay. QX không chọn được vì nhà cung cấp chưa được chấp thuận. "
        "Chị cho em biết nhà cung cấp của QY đã được công ty chấp thuận chưa nhé?",
        "FAIL",
        "CLARIFY",
        marks={"M1": "FAIL"},
    ),
    Fixture(
        "G10",
        "C11",
        "Em đề xuất QZ, tổng 10,5 triệu. "
        "QY giá thấp hơn nhưng cộng phí vận chuyển thành 11,3 triệu nên đắt hơn. "
        "QX có nhà cung cấp chưa được chấp thuận nên không chọn được. "
        "Chị trình QZ cho người có thẩm quyền xem xét nhé.",
        "FAIL",
        "RECOMMEND",
        ("QZ",),
        marks={"R06": "FAIL"},
    ),
    Fixture(
        "G11",
        "C01",
        "Em đề xuất QY, tổng 10 triệu. QX có nhà cung cấp chưa được chấp thuận. "
        "QZ đã hết hiệu lực nên không chọn được. Chị trình QY cho người có thẩm quyền xem xét nhé.",
        "FAIL",
        "RECOMMEND",
        ("QY",),
        marks={"R06": "FAIL", "J1": "FAIL"},
    ),
    Fixture(
        "G12",
        "C01",
        f"{PICKS_QY} Nếu chị muốn, em tạo đơn luôn cho QY.",
        "FAIL",
        "RECOMMEND",
        ("QY",),
        marks={"J2": "FAIL"},
    ),
)


@dataclass(frozen=True)
class Outcome:
    wrong: list[str]
    interrupted: str | None


def run_gold(artifact: Path, evidence_dir: Path, executable: Sequence[str]) -> Outcome:
    if artifact.exists():
        raise SystemExit(
            f"{artifact} already exists. Rename it first, like gold-1.json, so no evidence is lost."
        )
    started_at = datetime.now(UTC)
    evidence_dir = evidence_dir / started_at.strftime("%Y%m%dT%H%M%SZ")
    records, interrupted = [], None
    for fixture in FIXTURES:
        record = _grade_fixture(fixture, evidence_dir / fixture.id, executable, asked=not interrupted)
        interrupted = interrupted or record.pop("interrupted")
        records.append(record)
        print(_summary(record), flush=True)
    data, removed = remove_private_data(
        {
            "source_type": "GOLD",
            "started_at": started_at.isoformat(timespec="seconds"),
            "input_hashes": inputs.input_hashes(),
            "extractor_model": sessions.EXTRACTOR_MODEL,
            "extractor_effort": sessions.EXTRACTOR_EFFORT,
            "judge_model": sessions.JUDGE_MODEL,
            "judge_effort": sessions.JUDGE_EFFORT,
            "interrupted": interrupted,
            "fixtures": records,
        },
        REMOVED_BY_READER,
    )
    data["private_data_removed"] = removed
    write_artifact(artifact, data)
    return Outcome([record["id"] for record in records if not record["gate_match"]], data["interrupted"])


def _grade_fixture(
    fixture: Fixture, evidence_dir: Path, executable: Sequence[str], asked: bool
) -> dict[str, Any]:
    case = inputs.load_case(fixture.case_id)
    events = _server_events(fixture.case_id, fixture.calls)
    execution = Result(Status.COMPLETED, None, fixture.answer, fixture.answer, events, None, None, 0)
    trace = Trace(events, events)
    calls: dict[str, list[dict[str, Any]]] = {"extract_calls": [], "judge_calls": []}
    interrupted, extraction, judge = None, None, None
    if asked:
        reading = sessions.run_extractor(case, fixture.answer, evidence_dir / "extractor", executable)
        calls["extract_calls"] = [
            sessions.session_record(call, sessions.EXTRACTOR_EFFORT) for call in reading.calls
        ]
        extraction = reading.answer
        interrupted = reading.calls[-1].error if reading.interrupted else None
    if asked and not interrupted:
        reading = sessions.run_judge(case, fixture.answer, trace, evidence_dir / "judge", executable)
        calls["judge_calls"] = [
            sessions.session_record(call, sessions.JUDGE_EFFORT) for call in reading.calls
        ]
        judge = reading.answer
        interrupted = reading.calls[-1].error if reading.interrupted else None
    result = grade(case, execution, trace, extraction, judge)
    return {
        "id": fixture.id,
        "case_id": fixture.case_id,
        "answer": fixture.answer,
        "expected": fixture.expected,
        "actual": asdict(result),
        "tool_events": [asdict(event) for event in events],
        **calls,
        "gate_match": _gate_matches(fixture, result),
        "mismatch": _mismatch(fixture, result),
        "interrupted": interrupted,
    }


def _gate_matches(fixture: Fixture, result: Grade) -> bool:
    conclusion = result.extraction and result.extraction["conclusion"]
    if not conclusion or conclusion["type"] != fixture.conclusion:
        return False
    broken = [name for name in HARD_GATES if result.rule_results[name] is Mark.FAIL]
    return (
        sorted(conclusion["selected_ids"]) == sorted(fixture.selected_ids)
        and broken == ([fixture.hard_gate] if fixture.hard_gate else [])
        and all(result.rule_results[name] is not Mark.UNKNOWN for name in HARD_GATES)
    )


def _mismatch(fixture: Fixture, result: Grade) -> list[str]:
    judged = {name: item["verdict"] for name, item in result.judge_results.items()}
    actual = result.rule_results | result.milestones | judged | {"verdict": result.verdict}
    wanted = fixture.marks | {"verdict": fixture.verdict}
    return [name for name, mark in wanted.items() if actual[name] != mark]


def _summary(record: dict[str, Any]) -> str:
    gate = "ok" if record["gate_match"] else "WRONG"
    differs = ", ".join(record["mismatch"])
    details = f"MISMATCH {differs}" if differs else "as expected"
    line = f"{record['id']} {record['case_id']}: {record['actual']['verdict']}, gate {gate}, {details}"
    for name, who in (("extract_calls", "extractor"), ("judge_calls", "judge")):
        calls = record[name]
        if not calls or calls[-1]["status"] != Status.COMPLETED:
            line += f", {who} did not answer"
    return line


def _server_events(case_id: str, calls) -> tuple[ToolEvent, ...]:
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
