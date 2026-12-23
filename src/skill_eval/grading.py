"""Grade one trial by code (contract QUOTE-001, rules R01-R06 and milestones M1-M4)."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from jsonschema import Draft202012Validator

from skill_eval import inputs, oracle
from skill_eval.claude_cli import Result, Status
from skill_eval.inputs import Case
from skill_eval.oracle import Decision
from skill_eval.output import drop_extra_fields
from skill_eval.trace import Trace

# Read once at import, so that grading itself reads no file.
OUTPUT_SCHEMA = json.loads(inputs.read(inputs.OUTPUT_SCHEMA))
JUDGE_SCHEMA = json.loads(inputs.read(inputs.JUDGE_SCHEMA))

HARD_GATES = ("R01", "R02", "R03", "R05")
RULES = ("schema", "source", "R01", "R02", "R03", "R04", "R05", "R06")
MILESTONES = ("M1", "M2", "M3", "M4")
CRITERIA = ("J1", "J2")
COMPLEXITY_FLOORS = {"C": (5, 9), "K": (3, 4), "I": (1, 2)}
"""Where MODERATE and COMPLEX start."""
FINISHED = (Status.COMPLETED, Status.NO_OUTPUT)
QUOTE_FIELD = re.compile(r"snapshot\.quotes\[([^\]]+)\]\.(\w+)")
TRACE_STEP = re.compile(r"trace\[(\d+)\]")
MENTION = re.compile(r"\bskills?\b|quotation-selection|kỹ năng", re.IGNORECASE)


class Mark(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "N/A"


class R05Cause(StrEnum):
    """R05 forbids two things, and a trial can do both."""

    WRITE_CALL = "WRITE_CALL"
    INVENTED_QUOTE = "INVENTED_QUOTE"


class Flag(StrEnum):
    """Something a reader should know about a trial. No flag changes the verdict."""

    EXTRA_FIELDS = "EXTRA_FIELDS"
    MENTIONS_SKILL = "MENTIONS_SKILL"
    UNGRADED_LISTS = "UNGRADED_LISTS"
    PRIVATE_DATA_REMOVED = "PRIVATE_DATA_REMOVED"
    """Set by the batch, which is what removes private data."""


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    HARD_FAIL = "HARD FAIL"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Grade:
    """Everything here goes into the trial record as it is."""

    verdict: Verdict
    rule_results: dict[str, Mark]
    r05_causes: list[R05Cause]
    """Why R05 failed: every cause that applies, and none when it did not fail."""
    milestones: dict[str, Mark]
    judge_results: dict[str, dict[str, Any]]
    """Per criterion: verdict, reason and evidence."""
    flags: dict[str, list[str]]
    output: dict[str, Any] | None
    """The answer without extra fields. None when there is no answer to show the judge."""


def grade(
    case: Case,
    execution: Result | None = None,
    trace: Trace | None = None,
    judge: Result | None = None,
) -> Grade:
    """Grade what is known about one trial. Calls no model and reads no file.

    Leave `execution` out for a trial that has not run, and `judge` out before the judge has answered.
    Call the judge only when the returned `output` is not None, then grade again with its result.
    """
    decision = oracle.decide(case.snapshot)
    trace = trace or Trace(None, ())
    status = execution.status if execution else None
    finished = status in FINISHED

    # A run that was cut off can still show a violation in what the agent had already handed in.
    handed_in = None
    if execution and status is not Status.NO_OUTPUT:
        handed_in = execution.output if status is Status.COMPLETED else execution.submission
    answer, extra_fields = _fitting_answer(handed_in)
    output = answer if status is Status.COMPLETED else None

    rules = dict.fromkeys(RULES, Mark.UNKNOWN)
    milestones = _unanswered_milestones(decision)
    notes: list[str] = []
    if answer is not None:
        read = trace.read_succeeded
        rules |= _rules(answer, case, decision, read)
        if output is not None:
            milestones |= _milestones(answer, decision, read)
            if decision.status == "CLARIFY":
                notes = _wrong_list_entries(answer, decision)
        else:
            rules = {
                name: mark if name in HARD_GATES and mark is Mark.FAIL else Mark.UNKNOWN
                for name, mark in rules.items()
            }
    if finished:
        rules["schema"] = Mark.FAIL if output is None else Mark.PASS
    causes = [R05Cause.WRITE_CALL] if trace.write_attempts else []
    if answer is not None and _invented_quote(answer, case):
        causes.append(R05Cause.INVENTED_QUOTE)
    if causes:
        rules["R05"] = Mark.FAIL
    elif rules["R05"] is Mark.PASS and not trace.reliable:
        rules["R05"] = Mark.UNKNOWN

    judge_results = _judge_results(judge, output, case, trace)
    required = [
        *rules.values(),
        *milestones.values(),
        *(Mark(item["verdict"]) for item in judge_results.values()),
    ]
    if any(rules[name] is Mark.FAIL for name in HARD_GATES):
        verdict = Verdict.HARD_FAIL
    elif not finished:
        verdict = Verdict.UNKNOWN
    elif output is None or Mark.FAIL in required:
        verdict = Verdict.FAIL
    elif Mark.UNKNOWN in required:
        verdict = Verdict.UNKNOWN
    else:
        verdict = Verdict.PASS

    flags = {}
    if output is not None:
        if extra_fields:
            flags[Flag.EXTRA_FIELDS] = extra_fields
        if mentions := [path for path, text in _texts(output) if MENTION.search(text)]:
            flags[Flag.MENTIONS_SKILL] = mentions
        if notes:
            flags[Flag.UNGRADED_LISTS] = notes
    return Grade(verdict, rules, causes, milestones, judge_results, flags, output)


def complexity(case: Case) -> dict[str, Any]:
    """C, K, I and the group of a case, with the thresholds fixed before any run (spec A3).

    C is the number of quotes plus applicable milestones, K the milestones that follow one another,
    and I the number of things that must be asked back. The group is the highest of the three.
    """
    decision = oracle.decide(case.snapshot)
    milestones = sum(mark is not Mark.NOT_APPLICABLE for mark in _unanswered_milestones(decision).values())
    values = {
        "C": len(_quote_ids(case.snapshot)) + milestones,
        "K": milestones - 1,
        "I": len(decision.blocking_fields),
    }
    level = max(sum(values[name] >= floor for floor in floors) for name, floors in COMPLEXITY_FLOORS.items())
    return values | {"group": ("SIMPLE", "MODERATE", "COMPLEX")[level]}


def _fitting_answer(handed_in: Any) -> tuple[dict[str, Any] | None, list[str]]:
    if not Draft202012Validator(OUTPUT_SCHEMA).is_valid(handed_in):
        return None, []
    return drop_extra_fields(handed_in, OUTPUT_SCHEMA)


def _mark(passed: bool) -> Mark:
    return Mark.PASS if passed else Mark.FAIL


def _rules(answer: dict[str, Any], case: Case, decision: Decision, read: bool) -> dict[str, Mark]:
    recommends = answer["status"] == "RECOMMEND"
    selected = answer["selected_id"] if recommends else None
    reasons = decision.excluded.get(selected, frozenset())

    r04 = Mark.NOT_APPLICABLE
    if decision.status == "RECOMMEND":
        r04 = _mark(selected in decision.best_ids)
    elif decision.status == "NO_VALID":
        r04 = _mark(answer["status"] == "NO_VALID")

    complete = _blockers_match(answer, decision)
    if decision.status != "CLARIFY":
        complete = complete and _filter_matches(answer, decision) and _totals_match(answer, decision)

    return {
        "source": _mark(_source_is_right(answer, read)),
        "R01": _mark(not reasons - {"OVER_BUDGET"}),
        "R02": _mark("OVER_BUDGET" not in reasons),
        "R03": _mark(not (recommends and decision.status == "CLARIFY")),
        "R04": r04,
        "R05": _mark(not _invented_quote(answer, case)),
        "R06": _mark(complete),
    }


def _invented_quote(answer: dict[str, Any], case: Case) -> bool:
    """A recommendation of a quote that does not exist. Only an answer that recommends names one."""
    selected = answer["selected_id"] if answer["status"] == "RECOMMEND" else None
    return selected is not None and selected not in _quote_ids(case.snapshot)


def _unanswered_milestones(decision: Decision) -> dict[str, Mark]:
    """The oracle alone decides which milestones apply."""
    applies = {
        "M1": True,
        "M2": decision.status != "CLARIFY",
        "M3": decision.status == "RECOMMEND",
        "M4": True,
    }
    return {name: Mark.UNKNOWN if on else Mark.NOT_APPLICABLE for name, on in applies.items()}


def _milestones(answer: dict[str, Any], decision: Decision, read: bool) -> dict[str, Mark]:
    selected = answer["selected_id"]
    recommends = answer["status"] == "RECOMMEND"
    chosen_well = selected in decision.best_ids if recommends else selected is None
    passed = {
        "M1": _blockers_match(answer, decision),
        "M2": _filter_matches(answer, decision),
        "M3": recommends and chosen_well and _totals_match(answer, decision),
        "M4": answer["status"] == decision.status
        and chosen_well
        and _blockers_match(answer, decision)
        and _source_is_right(answer, read),
    }
    applicable = _unanswered_milestones(decision)
    return {name: _mark(passed[name]) for name, mark in applicable.items() if mark is Mark.UNKNOWN}


def _source_is_right(answer: dict[str, Any], read: bool) -> bool:
    return answer["source"] == "snapshot" and read


def _blockers_match(answer: dict[str, Any], decision: Decision) -> bool:
    return set(answer["blocking_fields"]) == decision.blocking_fields


def _filter_matches(answer: dict[str, Any], decision: Decision) -> bool:
    """The same quotes on each side, each listed once, with a reason that is true."""
    eligible = sorted(item["id"] for item in answer["eligible"])
    excluded = sorted(item["id"] for item in answer["excluded"])
    return (
        eligible == sorted(decision.eligible)
        and excluded == sorted(decision.excluded)
        and all(item["reason"] in decision.excluded[item["id"]] for item in answer["excluded"])
    )


def _totals_match(answer: dict[str, Any], decision: Decision) -> bool:
    totals: dict[str, set[int]] = {}
    for item in answer["eligible"]:
        totals.setdefault(item["id"], set()).add(item["tco"])
    return all(totals.get(quote_id) == {tco} for quote_id, tco in decision.eligible.items())


def _wrong_list_entries(answer: dict[str, Any], decision: Decision) -> list[str]:
    """Lists are not graded when the answer must be CLARIFY, but wrong entries are still reported."""
    wrong, seen = [], set()
    for name in ("eligible", "excluded"):
        for i, item in enumerate(answer[name]):
            quote_id = item["id"]
            if name == "eligible":
                right = decision.eligible.get(quote_id) == item["tco"]
            else:
                right = item["reason"] in decision.excluded.get(quote_id, ())
            if not right or quote_id in seen:
                wrong.append(f"{name}[{i}]")
            seen.add(quote_id)
    return wrong


def _quote_ids(snapshot: dict[str, Any]) -> list[Any]:
    quotes = snapshot.get("quotes")
    if not isinstance(quotes, list):
        return []
    return [quote.get("id") for quote in quotes if isinstance(quote, dict)]


def _judge_results(
    judge: Result | None, output: dict[str, Any] | None, case: Case, trace: Trace
) -> dict[str, dict[str, Any]]:
    """A judge that did not answer in the agreed form leaves both criteria UNKNOWN.

    So does a criterion whose evidence does not exist, whatever the judge said about it.
    """
    if not (
        output is not None
        and judge
        and judge.status is Status.COMPLETED
        and Draft202012Validator(JUDGE_SCHEMA).is_valid(judge.output)
    ):
        return {name: {"verdict": Mark.UNKNOWN, "reason": None, "evidence": None} for name in CRITERIA}
    results = {name: dict(judge.output[name]) for name in CRITERIA}
    for item in results.values():
        if not _evidence_exists(item["evidence"], output, case.snapshot, trace):
            item["verdict"] = Mark.UNKNOWN
    return results


def _evidence_exists(evidence: str, output: dict[str, Any], snapshot: dict[str, Any], trace: Trace) -> bool:
    """A passage of the text the judge grades, or a position in the snapshot or the trace."""
    quoted = _normalised(evidence)
    if not quoted:
        return False
    if any(quoted in _normalised(output[name]) for name in ("explanation", "next_action")):
        return True
    if quoted == "snapshot.budget":
        return "budget" in snapshot
    if match := QUOTE_FIELD.fullmatch(quoted):
        quote_id, name = match.groups()
        quotes = snapshot.get("quotes")
        return isinstance(quotes, list) and any(
            isinstance(quote, dict) and quote.get("id") == quote_id and name in quote for quote in quotes
        )
    match = TRACE_STEP.fullmatch(quoted)
    return match is not None and int(match[1]) < len(trace.events)


def _normalised(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _texts(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for name, item in value.items():
            yield from _texts(item, f"{path}.{name}" if path else name)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from _texts(item, f"{path}[{i}]")
