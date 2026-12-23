from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from skill_eval.claude_cli import Result, Status
from skill_eval.code_checks import CHECKS
from skill_eval.marks import Effect, Found, Layer, Mark, Verdict
from skill_eval.packs import Case, Criterion, Pack
from skill_eval.readers import found_by_fact, found_by_judge
from skill_eval.trace import Trace

FINISHED = (Status.COMPLETED, Status.NO_OUTPUT)
FLAGS = MENTIONS_SKILL, PRIVATE_DATA_REMOVED = "MENTIONS_SKILL", "PRIVATE_DATA_REMOVED"
SKILL_WORDS = r"\bskills?\b|kỹ năng (?:này|được giao)"
SEVERITY = (Verdict.HARD_FAIL, Verdict.FAIL, Verdict.UNKNOWN, Verdict.PASS)
NO_ANSWER = Found(Mark.UNKNOWN, "Lượt chạy không có câu trả lời.")
NOT_PROVEN = (Mark.UNKNOWN, Mark.NOT_SHOWN)


@dataclass(frozen=True)
class Checked:
    found: dict[str, Found]
    flags: dict[str, list[str]] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Grade:
    verdict: Verdict
    layers: dict[Layer, Verdict]
    criteria: dict[str, Found]
    milestones: dict[str, Mark]
    flags: dict[str, list[str]]
    details: dict[str, Any]


def grade(
    pack: Pack,
    case: Case,
    execution: Result | None = None,
    trace: Trace | None = None,
    readings: dict[str, Result] | None = None,
) -> Grade:
    trace, readings = trace or Trace(None, ()), readings or {}
    finished = execution is not None and execution.status in FINISHED
    answer = execution.output if execution and execution.status is Status.COMPLETED else None
    applied = {one.id: one for one in pack.criteria_of(case)}

    own = Checked({})
    if pack.checks:
        own = pack.checks.grade(case, answer, finished, trace, readings)
    criteria = {
        one.id: own.found[one.id] if one.grade_by == "own" else _found(one, answer, trace, readings)
        for one in applied.values()
    }
    marks = {name: found.mark for name, found in criteria.items()}
    milestones = _milestones(pack, case, applied, marks, trace)
    layers = _layers(applied, marks, milestones)
    if finished and answer is None:
        layers[Layer.OUTCOME] = Verdict.FAIL
    return Grade(
        verdict=min(layers.values(), key=SEVERITY.index),
        layers=layers,
        criteria=criteria,
        milestones=milestones,
        flags=_flags(pack, answer) | own.flags,
        details=own.details,
    )


def _found(criterion: Criterion, answer: str | None, trace: Trace, readings: dict[str, Result]) -> Found:
    if criterion.check:
        name, value = criterion.check
        return CHECKS[name](value, answer, trace)
    if answer is None:
        return NO_ANSWER
    reading = readings.get(criterion.id)
    if criterion.grade_by == "fact":
        return found_by_fact(criterion, reading, answer)
    return found_by_judge(reading, answer, trace)


def _milestones(
    pack: Pack, case: Case, applied: dict[str, Criterion], marks: dict[str, Mark], trace: Trace
) -> dict[str, Mark]:
    needed = pack.ending(case).milestones
    results = {}
    for milestone in pack.milestones:
        if milestone.id not in needed:
            results[milestone.id] = Mark.NOT_APPLICABLE
            continue
        proofs = [one for one in applied.values() if milestone.id in one.milestones]
        results[milestone.id] = milestone_mark([(one.effect, marks[one.id]) for one in proofs])
        seen = all(trace.calls_of(call) for call in milestone.calls)
        if results[milestone.id] is Mark.PASS and not seen:
            results[milestone.id] = Mark.NOT_SHOWN
    return results


def milestone_mark(proofs: Iterable[tuple[Effect, Mark]]) -> Mark:
    counted = [(effect, mark) for effect, mark in proofs if mark is not Mark.NOT_APPLICABLE]
    failed = {effect for effect, mark in counted if mark is Mark.FAIL}
    if Effect.FORBIDDEN in failed:
        return Mark.BROKEN
    if failed:
        return Mark.FAIL
    marks = {mark for _, mark in counted}
    if not marks:
        return Mark.NOT_SHOWN
    return next((mark for mark in NOT_PROVEN if mark in marks), Mark.PASS)


def _layers(
    applied: dict[str, Criterion], marks: dict[str, Mark], milestones: dict[str, Mark]
) -> dict[Layer, Verdict]:
    layers = {}
    for layer in Layer:
        counted = [
            marks[one.id]
            for one in applied.values()
            if one.layer is layer and one.effect is not Effect.TRACKED
        ]
        if layer is Layer.PROCESS:
            counted += milestones.values()
        layers[layer] = _worst(counted, Verdict.HARD_FAIL if layer is Layer.COMPLIANCE else Verdict.FAIL)
    return layers


def _worst(marks: list[Mark], failure: Verdict) -> Verdict:
    if Mark.BROKEN in marks:
        return Verdict.HARD_FAIL
    if Mark.FAIL in marks:
        return failure
    return Verdict.UNKNOWN if Mark.UNKNOWN in marks else Verdict.PASS


def _flags(pack: Pack, answer: str | None) -> dict[str, list[str]]:
    names = [re.escape(way.skill) for way in pack.ways if way.skill]
    mention = re.compile("|".join([SKILL_WORDS, *names]), re.IGNORECASE)
    return {MENTIONS_SKILL: ["answer"]} if answer and mention.search(answer) else {}
