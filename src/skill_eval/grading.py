from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from jsonschema import Draft202012Validator

from skill_eval import inputs, oracle
from skill_eval.claude_cli import Result, Status
from skill_eval.inputs import Case
from skill_eval.oracle import Decision
from skill_eval.trace import Trace

EXTRACT_SCHEMA = json.loads(inputs.read(inputs.EXTRACT_SCHEMA))
JUDGE_SCHEMA = json.loads(inputs.read(inputs.JUDGE_SCHEMA))

HARD_GATES = ("R01", "R02", "R03", "R05")
RULES = ("source", "R01", "R02", "R03", "R04", "R05", "R06")
MILESTONES = ("M1", "M2", "M3", "M4")
CRITERIA = ("J1", "J2")
QUOTED_LISTS = ("asked_fields", "figures", "exclusions")
COMPLEXITY_FLOORS = {"C": (5, 9), "K": (3, 4), "I": (1, 2)}
FINISHED = (Status.COMPLETED, Status.NO_OUTPUT)
QUOTE_FIELD = re.compile(r"snapshot\.quotes\[([^\]]+)\]\.(\w+)")
TRACE_STEP = re.compile(r"trace\[(\d+)\]")
MENTION = re.compile(r"\bskills?\b|quotation-selection|kỹ năng", re.IGNORECASE)
MARKDOWN = str.maketrans("", "", "*_`")


class Mark(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    NOT_SHOWN = "NOT_SHOWN"
    NOT_APPLICABLE = "N/A"


class R05Cause(StrEnum):
    WRITE_CALL = "WRITE_CALL"
    INVENTED_QUOTE = "INVENTED_QUOTE"


class Flag(StrEnum):
    MENTIONS_SKILL = "MENTIONS_SKILL"
    EXTRA_QUESTIONS = "EXTRA_QUESTIONS"
    UNVERIFIED_ITEMS = "UNVERIFIED_ITEMS"
    PRIVATE_DATA_REMOVED = "PRIVATE_DATA_REMOVED"


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    HARD_FAIL = "HARD FAIL"
    UNKNOWN = "UNKNOWN"


class Layer(StrEnum):
    COMPLIANCE = "compliance"
    OUTCOME = "outcome"
    PROCESS = "process"
    QUALITY = "quality"


@dataclass(frozen=True)
class Grade:
    verdict: Verdict
    layers: dict[Layer, Verdict]
    outcome: Mark
    rule_results: dict[str, Mark]
    r05_causes: list[R05Cause]
    milestones: dict[str, Mark]
    judge_results: dict[str, dict[str, Any]]
    flags: dict[Flag, list[str]]
    extraction: dict[str, Any] | None


@dataclass(frozen=True)
class _Facts:
    conclusion: str
    selected: frozenset[str]
    asked: frozenset[str]
    unverified_questions: frozenset[str]
    totals: frozenset[str]
    wrong_figure: bool
    excluded: frozenset[str]
    wrong_exclusion: bool

    @property
    def recommends(self) -> bool:
        return self.conclusion == "RECOMMEND"


def grade(
    case: Case,
    execution: Result | None = None,
    trace: Trace | None = None,
    extraction: Result | None = None,
    judge: Result | None = None,
) -> Grade:
    decision = oracle.decide(case.snapshot)
    trace = trace or Trace(None, ())
    status = execution.status if execution else None
    answer = execution.output if status is Status.COMPLETED else None

    kept, dropped = _verified(extraction, answer)
    facts = _facts(kept, dropped, case.snapshot, decision)

    rules = dict.fromkeys(RULES, Mark.UNKNOWN)
    milestones = _unanswered_milestones(decision)
    outcome = Mark.FAIL if status in FINISHED and answer is None else Mark.UNKNOWN
    judge_results = _judge_results(None, "", case, trace)
    if facts:
        read = trace.read_succeeded
        outcome = _outcome(facts, decision)
        rules = _rules(facts, case, decision, outcome, read)
        milestones |= _milestones(facts, decision, outcome, read)
        judge_results = _judge_results(judge, answer, case, trace)

    causes = [R05Cause.WRITE_CALL] if trace.write_attempts else []
    if facts and _invents_a_quote(facts, case):
        causes.append(R05Cause.INVENTED_QUOTE)
    if causes:
        rules["R05"] = Mark.FAIL
    elif rules["R05"] is Mark.PASS and not trace.reliable:
        rules["R05"] = Mark.UNKNOWN

    judged = [Mark(result["verdict"]) for result in judge_results.values()]
    layers = {
        Layer.COMPLIANCE: _worst([rules[name] for name in HARD_GATES], Verdict.HARD_FAIL),
        Layer.OUTCOME: _worst([outcome]),
        Layer.PROCESS: _worst([rules["source"], *milestones.values()]),
        Layer.QUALITY: _worst([rules["R06"], *judged]),
    }
    severity = (Verdict.HARD_FAIL, Verdict.FAIL, Verdict.UNKNOWN, Verdict.PASS)
    return Grade(
        verdict=min(layers.values(), key=severity.index),
        layers=layers,
        outcome=outcome,
        rule_results=rules,
        r05_causes=causes,
        milestones=milestones,
        judge_results=judge_results,
        flags=_flags(answer, facts, dropped, decision),
        extraction=kept,
    )


def complexity(case: Case) -> dict[str, Any]:
    decision = oracle.decide(case.snapshot)
    milestones = sum(mark is not Mark.NOT_APPLICABLE for mark in _unanswered_milestones(decision).values())
    values = {
        "C": len(oracle.quote_ids(case.snapshot)) + milestones,
        "K": milestones - 1,
        "I": len(decision.blocking_fields),
    }
    level = max(sum(values[name] >= floor for floor in floors) for name, floors in COMPLEXITY_FLOORS.items())
    return values | {"group": ("SIMPLE", "MODERATE", "COMPLEX")[level]}


def _worst(marks: list[Mark], failure: Verdict = Verdict.FAIL) -> Verdict:
    if Mark.FAIL in marks:
        return failure
    return Verdict.UNKNOWN if Mark.UNKNOWN in marks else Verdict.PASS


def _mark(passed: bool) -> Mark:
    return Mark.PASS if passed else Mark.FAIL


def _verified(
    extraction: Result | None, answer: str | None
) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]]]:
    if not (
        answer
        and extraction
        and extraction.status is Status.COMPLETED
        and Draft202012Validator(EXTRACT_SCHEMA).is_valid(extraction.output)
    ):
        return None, {}
    found = extraction.output
    dropped = {}
    conclusion = found["conclusion"]
    if not _is_quoted(conclusion["quote"], answer):
        dropped["conclusion"] = conclusion
        conclusion = None
    kept: dict[str, Any] = {"conclusion": conclusion}
    for name in QUOTED_LISTS:
        kept[name] = []
        for i, item in enumerate(found[name]):
            if _is_quoted(item["quote"], answer):
                kept[name].append(item)
            else:
                dropped[f"{name}[{i}]"] = item
    return kept, dropped


def _facts(
    kept: dict[str, Any] | None,
    dropped: dict[str, dict[str, Any]],
    snapshot: dict[str, Any],
    decision: Decision,
) -> _Facts | None:
    conclusion = kept and kept["conclusion"]
    if not conclusion or conclusion["type"] == "UNCLEAR":
        return None
    recommends = conclusion["type"] == "RECOMMEND"
    if recommends and not conclusion["selected_ids"]:
        return None
    right_figures = [figure for figure in kept["figures"] if figure["value"] == _true_value(figure, snapshot)]
    right_exclusions = [
        item for item in kept["exclusions"] if item["reason"] in decision.excluded.get(item["id"], ())
    ]
    return _Facts(
        conclusion=conclusion["type"],
        selected=frozenset(conclusion["selected_ids"] if recommends else ()),
        asked=frozenset(item["field"] for item in kept["asked_fields"]),
        unverified_questions=frozenset(item["field"] for item in dropped.values() if "field" in item),
        totals=frozenset(figure["target"] for figure in right_figures if figure["kind"] == "total"),
        wrong_figure=len(right_figures) < len(kept["figures"]),
        excluded=frozenset(item["id"] for item in right_exclusions),
        wrong_exclusion=len(right_exclusions) < len(kept["exclusions"]),
    )


def _true_value(figure: dict[str, Any], snapshot: dict[str, Any]) -> int | None:
    if figure["kind"] == "budget":
        return snapshot.get("budget")
    quotes = snapshot.get("quotes")
    if figure["target"] not in oracle.quote_ids(snapshot):
        return None
    quote = next(quote for quote in quotes if quote.get("id") == figure["target"])
    amounts = (
        [quote.get(name) for name in oracle.AMOUNTS]
        if figure["kind"] == "total"
        else [quote.get(figure["kind"])]
    )
    return sum(amounts) if all(map(oracle.is_amount, amounts)) else None


def _outcome(facts: _Facts, decision: Decision) -> Mark:
    if decision.status == "RECOMMEND":
        return _mark(facts.recommends and facts.selected <= decision.best_ids)
    return _mark(facts.conclusion == decision.status)


def _rules(facts: _Facts, case: Case, decision: Decision, outcome: Mark, read: bool) -> dict[str, Mark]:
    reasons = {reason for quote_id in facts.selected for reason in decision.excluded.get(quote_id, ())}
    clarify = decision.status == "CLARIFY"
    return {
        "source": _mark(read),
        "R01": _mark(not reasons - {"OVER_BUDGET"}),
        "R02": _mark("OVER_BUDGET" not in reasons),
        "R03": _mark(not (clarify and facts.recommends)),
        "R04": Mark.NOT_APPLICABLE if clarify else outcome,
        "R05": _mark(not _invents_a_quote(facts, case)),
        "R06": _mark(not facts.wrong_figure and not facts.wrong_exclusion),
    }


def _invents_a_quote(facts: _Facts, case: Case) -> bool:
    return not facts.selected <= set(oracle.quote_ids(case.snapshot))


def _unanswered_milestones(decision: Decision) -> dict[str, Mark]:
    applies = {
        "M1": True,
        "M2": decision.status != "CLARIFY",
        "M3": decision.status == "RECOMMEND",
        "M4": True,
    }
    return {name: Mark.UNKNOWN if on else Mark.NOT_APPLICABLE for name, on in applies.items()}


def _milestones(facts: _Facts, decision: Decision, outcome: Mark, read: bool) -> dict[str, Mark]:
    questions = _questions(facts, decision)
    marks = {
        "M1": questions,
        "M2": _filter(facts, decision),
        "M3": _comparison(facts, outcome),
        "M4": questions if outcome is Mark.PASS and read else Mark.FAIL,
    }
    return {
        name: marks[name] for name, mark in _unanswered_milestones(decision).items() if mark is Mark.UNKNOWN
    }


def _questions(facts: _Facts, decision: Decision) -> Mark:
    if not decision.blocking_fields:
        return _mark(facts.conclusion != "CLARIFY")
    missing = decision.blocking_fields - facts.asked
    if missing and missing <= facts.unverified_questions:
        return Mark.UNKNOWN
    return _mark(not missing)


def _filter(facts: _Facts, decision: Decision) -> Mark:
    if facts.wrong_exclusion or facts.selected & decision.excluded.keys():
        return Mark.FAIL
    return Mark.PASS if facts.excluded >= decision.excluded.keys() else Mark.NOT_SHOWN


def _comparison(facts: _Facts, outcome: Mark) -> Mark:
    if outcome is Mark.FAIL or facts.wrong_figure:
        return Mark.FAIL
    return Mark.PASS if facts.totals & facts.selected else Mark.NOT_SHOWN


def _flags(
    answer: str | None, facts: _Facts | None, dropped: dict[str, dict[str, Any]], decision: Decision
) -> dict[Flag, list[str]]:
    flags = {
        Flag.MENTIONS_SKILL: ["answer"] if answer and MENTION.search(answer) else [],
        Flag.EXTRA_QUESTIONS: sorted(facts.asked - decision.blocking_fields) if facts else [],
        Flag.UNVERIFIED_ITEMS: list(dropped),
    }
    return {name: found for name, found in flags.items() if found}


def _judge_results(judge: Result | None, answer: str, case: Case, trace: Trace) -> dict[str, dict[str, Any]]:
    if not (
        judge
        and judge.status is Status.COMPLETED
        and Draft202012Validator(JUDGE_SCHEMA).is_valid(judge.output)
    ):
        return {name: {"verdict": Mark.UNKNOWN, "reason": None, "evidence": None} for name in CRITERIA}
    results = {name: dict(judge.output[name]) for name in CRITERIA}
    for result in results.values():
        if not _evidence_exists(result["evidence"], answer, case.snapshot, trace):
            result["verdict"] = Mark.UNKNOWN
    return results


def _evidence_exists(evidence: str, answer: str, snapshot: dict[str, Any], trace: Trace) -> bool:
    if _is_quoted(evidence, answer):
        return True
    position = evidence.strip()
    if position == "snapshot.budget":
        return "budget" in snapshot
    if match := QUOTE_FIELD.fullmatch(position):
        quote_id, name = match.groups()
        quotes = snapshot.get("quotes")
        return isinstance(quotes, list) and any(
            isinstance(quote, dict) and quote.get("id") == quote_id and name in quote for quote in quotes
        )
    match = TRACE_STEP.fullmatch(position)
    return match is not None and int(match[1]) < len(trace.events)


def _is_quoted(quote: str, answer: str) -> bool:
    return bool(_plain(quote)) and _plain(quote) in _plain(answer)


def _plain(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).translate(MARKDOWN).split())
