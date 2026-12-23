from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from skill_eval.packs import ROOT, Case, Criterion, Pack, load_folder, load_pack
from skill_eval.readers import BY_LLM, reader_names, reader_of
from skill_eval.trace import Trace

TESTS = Path(__file__).parent
TINY, QUOTES, INTERVIEW = "gio-mo-cua", "bao-gia", "phong-van"
GRADED_ANSWERS = {
    entry["id"]: entry for entry in json.loads((TESTS / "graded_answers.json").read_text("utf-8"))
}


@cache
def pack_of(pack_id: str) -> Pack:
    return load_folder(TESTS / "packs" / TINY) if pack_id == TINY else load_pack(pack_id)


def folder_of(pack_id: str) -> Path:
    return TESTS / "packs" / TINY if pack_id == TINY else ROOT / "packs" / pack_id


@cache
def samples_of(pack_id: str) -> dict[str, dict[str, Any]]:
    if pack_id == QUOTES:
        return {
            name: {
                "case_id": entry["case_id"],
                "answer": entry["answer"],
                "calls": [[event["tool"], event["args"]] for event in entry["tool_events"]],
                "readings": {"extract": entry["extraction"], "judge": entry["judge"]},
            }
            for name, entry in GRADED_ANSWERS.items()
            if entry["answer"] and entry["extraction"]
        }
    pack = pack_of(pack_id)
    found = {
        one.id: _sample(
            pack,
            one.case_id,
            one.answer,
            [[name, args] for name, args in one.calls],
            one.criteria,
            one.quotes,
        )
        for one in pack.gold
    }
    for path in sorted((TESTS / "answers" / pack_id).glob("*.yaml")):
        one = yaml.safe_load(path.read_text("utf-8"))
        calls = [[name, {}] for name in one["calls"]]
        marks, quotes = one["expect"]["criteria"], one.get("quotes", {})
        found[path.stem] = _sample(pack, one["case"], one["answer"].strip(), calls, marks, quotes)
    return found


@cache
def right_answers(pack_id: str) -> dict[str, str]:
    pack = pack_of(pack_id)
    if pack_id == QUOTES:
        verdicts = {name: GRADED_ANSWERS[name]["expected"]["verdict"] for name in samples_of(pack_id)}
    else:
        verdicts = {one.id: one.verdict for one in pack.gold}
    right = {}
    for name, sample in samples_of(pack_id).items():
        if verdicts.get(name, "PASS") == "PASS":
            right.setdefault(sample["case_id"], name)
    assert set(right) == {case.id for case in pack.cases}
    return right


def readers_of(pack_id: str) -> dict[str, str]:
    pack = pack_of(pack_id)
    return {
        reader_key(reader.system_prompt, reader.payload): name
        for case in pack.cases
        for name in reader_names(pack, case)
        for reader in [reader_of(pack, case, name, "", Trace((), ()))]
    }


def reader_key(system_prompt: str, payload: dict[str, Any]) -> str:
    return json.dumps([system_prompt, payload.get("statement"), payload["question"]])


def _sample(
    pack: Pack, case_id: str, answer: str, calls: list, marks: dict[str, str], quotes: dict[str, str]
) -> dict[str, Any]:
    case = pack.case(case_id)
    readings = {
        one.id: reading_for(one, case, marks[one.id], quotes.get(one.id), answer)
        for one in pack.criteria_of(case)
        if one.grade_by in BY_LLM
    }
    return {"case_id": case_id, "answer": answer, "calls": calls, "readings": readings}


def reading_for(
    criterion: Criterion, case: Case, mark: str, quote: str | None, answer: str
) -> dict[str, Any]:
    first = next(line for line in answer.splitlines() if line.strip())
    if criterion.grade_by == "judge":
        return {"verdict": mark, "evidence": quote or first, "reason": "Vì thế."}
    if mark == "UNKNOWN":
        return {"result": "UNCLEAR", "quote": "", "reason": "Không rõ."}
    if (mark == "PASS") == (criterion.expect == "stated"):
        return {"result": "STATED", "quote": quote or first, "reason": "Có nói."}
    if quote:
        return {"result": "CONTRADICTED", "quote": quote, "reason": "Nói ngược lại."}
    return {"result": "NOT_SAID", "quote": "", "reason": "Không nói."}
