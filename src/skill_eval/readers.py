from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from jsonschema import Draft202012Validator

from skill_eval.claude_cli import Result, Status
from skill_eval.evidence import is_quoted, is_trace_step
from skill_eval.marks import Found, Mark
from skill_eval.packs import PROMPTS, Case, Criterion, Pack, read
from skill_eval.trace import Trace

BY_LLM = ("fact", "judge")
RESULTS = ("STATED", "CONTRADICTED", "NOT_SAID", "UNCLEAR")
FACT_MARKS = {
    "stated": {"STATED": Mark.PASS, "CONTRADICTED": Mark.FAIL, "NOT_SAID": Mark.FAIL},
    "not_stated": {"STATED": Mark.FAIL, "CONTRADICTED": Mark.PASS, "NOT_SAID": Mark.PASS},
}
FIELDS = {
    "question": "câu mà người dùng đã hỏi trợ lý.",
    "answer": "câu trả lời của trợ lý.",
    "data": "dữ liệu mà trợ lý đọc được qua tool.",
    "contract": "quy định của nghiệp vụ.",
    "answer_key": "đáp án của tình huống này.",
    "trace": "những tool mà trợ lý đã thật sự gọi, theo thứ tự.",
}


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


FACT_SCHEMA = _object(
    result={"type": "string", "enum": list(RESULTS)},
    quote={"type": "string"},
    reason={"type": "string", "minLength": 1},
)
JUDGE_SCHEMA = _object(
    verdict={"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
    evidence={"type": "string"},
    reason={"type": "string", "minLength": 1},
)


@dataclass(frozen=True)
class Reader:
    name: str
    system_prompt: str
    payload: dict[str, Any]
    schema: dict[str, Any]

    @property
    def prompt(self) -> str:
        return json.dumps(self.payload, ensure_ascii=False, indent=2)


def reader_names(pack: Pack, case: Case) -> list[str]:
    own = list(pack.checks.READERS) if pack.checks else []
    return own + [one.id for one in pack.criteria_of(case) if one.grade_by in BY_LLM]


def reader_of(pack: Pack, case: Case, name: str, answer: str, trace: Trace) -> Reader:
    if pack.checks and name in pack.checks.READERS:
        return Reader(name, *pack.checks.reader(pack, case, name, answer, trace))
    criterion = next(one for one in pack.criteria_of(case) if one.id == name)
    if criterion.grade_by == "fact":
        payload = {"statement": criterion.statement, "question": case.prompt, "answer": answer}
        return Reader(name, read(PROMPTS / "fact.md").strip(), payload, FACT_SCHEMA)
    seen = {
        "question": case.prompt,
        "answer": answer,
        "data": case.data,
        "contract": pack.contract,
        "answer_key": case.answer,
        "trace": [asdict(event) for event in trace.events],
    }
    payload = {field: seen[field] for field in ("question", "answer", *criterion.sees)}
    return Reader(name, judge_prompt(criterion), payload, JUDGE_SCHEMA)


def judge_prompt(criterion: Criterion) -> str:
    boxes = {
        "Câu hỏi": criterion.question,
        "Đạt khi": criterion.pass_when,
        "Trượt khi": criterion.fail_when,
        "Không tính": criterion.ignore,
    }
    written = "\n".join(f"- {name}: {text.strip()}" for name, text in boxes.items() if text)
    fields = "\n".join(f"- `{name}`: {FIELDS[name]}" for name in ("question", "answer", *criterion.sees))
    frame = read(PROMPTS / "judge.md").strip()
    return frame.replace("{fields}", fields).replace("{criterion}", written)


def accepted(reading: Result | None, schema: dict[str, Any]) -> Any:
    if reading is None or reading.status is not Status.COMPLETED:
        return None
    return reading.output if Draft202012Validator(schema).is_valid(reading.output) else None


def found_by_fact(criterion: Criterion, reading: Result | None, answer: str) -> Found:
    output = accepted(reading, FACT_SCHEMA)
    if output is None:
        return Found(Mark.UNKNOWN, "Chưa có kết quả đọc.")
    result, quote = output["result"], output["quote"].strip()
    if result == "UNCLEAR":
        return Found(Mark.UNKNOWN, output["reason"])
    if result != "NOT_SAID" and not is_quoted(quote, answer):
        return Found(Mark.UNKNOWN, "Câu gốc được đưa ra không có trong câu trả lời.")
    return Found(FACT_MARKS[criterion.expect][result], output["reason"], quote or None)


def found_by_judge(reading: Result | None, answer: str, trace: Trace) -> Found:
    output = accepted(reading, JUDGE_SCHEMA)
    if output is None:
        return Found(Mark.UNKNOWN, "Chưa có kết quả chấm.")
    evidence = output["evidence"].strip()
    quoted = is_quoted(evidence, answer)
    if not quoted and not is_trace_step(evidence, trace):
        return Found(Mark.UNKNOWN, "Bằng chứng được đưa ra không có trong câu trả lời.")
    return Found(Mark(output["verdict"]), output["reason"], evidence if quoted else None)
