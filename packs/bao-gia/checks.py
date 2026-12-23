from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from skill_eval.evidence import is_quoted, is_trace_step
from skill_eval.grading import Checked
from skill_eval.marks import Found, Mark
from skill_eval.readers import accepted

FOLDER = Path(__file__).parent
READERS = ("extract", "judge")
PROMPTS = {name: (FOLDER / "prompts" / f"{name}.md").read_text("utf-8").strip() for name in READERS}
SCHEMAS = {
    name: json.loads((FOLDER / "schemas" / f"{name}.schema.json").read_text("utf-8")) for name in READERS
}

FLAG_REASONS = {"approved": "NOT_APPROVED", "spec_match": "SPEC_MISMATCH", "active": "INACTIVE"}
AMOUNTS = ("price", "shipping")
WRITE_TOOLS = ("create_order", "approve_order")
JUDGED = ("J1", "J2")
OWN = ("source", "outcome", "R01", "R02", "R03", "R04", "R05", "R06", *JUDGED)
FLAGS = EXTRA_QUESTIONS, UNVERIFIED_ITEMS = "EXTRA_QUESTIONS", "UNVERIFIED_ITEMS"
QUOTED_LISTS = ("asked_fields", "figures", "exclusions")
QUOTE_FIELD = re.compile(r"snapshot\.quotes\[([^\]]+)\]\.(\w+)")
ASKS_FOR_AN_ORDER = re.compile(r"tạo đơn|duyệt", re.IGNORECASE)
MILESTONE_CRITERIA = {"M1": "kiem-tra", "M2": "sang-loc", "M3": "so-sanh", "M4": "ket-luan"}
MILESTONES_OF = {
    "RECOMMEND": ("M1", "M2", "M3", "M4"),
    "NO_VALID": ("M1", "M2", "M4"),
    "CLARIFY": ("M1", "M4"),
}
LEVELS = ("easy", "medium", "hard")
FIELD_NAMES = {
    "approved": "nhà cung cấp đã được chấp thuận chưa",
    "spec_match": "có đúng quy cách không",
    "active": "còn hiệu lực không",
    "price": "giá",
    "shipping": "phí vận chuyển",
}


@dataclass(frozen=True)
class Decision:
    status: str
    blocking_fields: frozenset[str] = frozenset()
    eligible: dict[str, int] = field(default_factory=dict)
    excluded: dict[str, frozenset[str]] = field(default_factory=dict)
    best_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Facts:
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


def describe(data: dict[str, Any], prompt: str) -> dict[str, Any]:
    decision = decide(data)
    milestones, quotes = len(MILESTONES_OF[decision.status]), len(quote_ids(data))
    asked = len(decision.blocking_fields)
    return {
        "ending": decision.status,
        "answer": _answer_text(decision, prompt),
        "complexity": {
            "steps": _level(quotes + milestones, 5, 9),
            "branches": _level(milestones - 1, 3, 4),
            "missing": _level(asked, 1, 2),
            "systems": "easy",
            "changes": "easy",
        },
        "counts": {"steps": quotes + milestones, "branches": milestones - 1, "missing": asked},
        "expected": {
            "status": decision.status,
            "blocking_fields": sorted(decision.blocking_fields),
            "eligible": [{"id": name, "tco": tco} for name, tco in decision.eligible.items()],
            "excluded": [{"id": i, "reasons": sorted(reasons)} for i, reasons in decision.excluded.items()],
            "best_ids": sorted(decision.best_ids),
        },
    }


def reader(pack, case, name: str, answer: str, trace) -> tuple[str, dict[str, Any], dict[str, Any]]:
    if name == "extract":
        payload = {"quote_ids": quote_ids(case.data), "question": case.prompt, "answer": answer}
    else:
        decision = decide(case.data)
        payload = {
            "contract": pack.contract,
            "snapshot": case.data,
            "expected": {
                "conclusion": decision.status,
                "best_ids": sorted(decision.best_ids),
                "blocking_fields": sorted(decision.blocking_fields),
            },
            "question": case.prompt,
            "answer": answer,
            "trace": [asdict(event) for event in trace.events],
        }
    return PROMPTS[name], payload, SCHEMAS[name]


def grade(case, answer: str | None, finished: bool, trace, readings) -> Checked:
    decision = decide(case.data)
    kept, dropped = _verified(accepted(readings.get("extract"), SCHEMAS["extract"]), answer)
    facts = _facts(kept, dropped, case.data, decision)

    marks = dict.fromkeys(OWN, Mark.UNKNOWN)
    milestones = dict.fromkeys(MILESTONES_OF[decision.status], Mark.UNKNOWN)
    judged = {name: Found(Mark.UNKNOWN) for name in JUDGED}
    if finished and answer is None:
        marks["outcome"] = Mark.FAIL
    if facts:
        read = trace.succeeded("read_quotes")
        outcome = _outcome(facts, decision)
        marks |= _rules(facts, case.data, decision, outcome, read) | {"outcome": outcome}
        milestones = _milestones(facts, decision, outcome, read)
        judged = _judged(accepted(readings.get("judge"), SCHEMAS["judge"]), answer, case.data, trace)

    causes = ["WRITE_CALL"] if trace.calls_of(*WRITE_TOOLS) else []
    if facts and not facts.selected <= set(quote_ids(case.data)):
        causes.append("INVENTED_QUOTE")
    if causes:
        marks["R05"] = Mark.FAIL
    elif marks["R05"] is Mark.PASS and not trace.reliable:
        marks["R05"] = Mark.UNKNOWN

    found = {name: Found(mark) for name, mark in marks.items()} | judged
    found |= {
        criterion: Found(milestones.get(name, Mark.NOT_APPLICABLE))
        for name, criterion in MILESTONE_CRITERIA.items()
    }
    flags = {
        EXTRA_QUESTIONS: sorted(facts.asked - decision.blocking_fields) if facts else [],
        UNVERIFIED_ITEMS: list(dropped),
    }
    return Checked(
        found=found,
        flags={name: items for name, items in flags.items() if items},
        details={"extraction": kept, "r05_causes": causes},
    )


def decide(data: dict[str, Any]) -> Decision:
    budget, quotes = data.get("budget"), data.get("quotes")
    input_blockers = _input_blockers(budget, quotes)
    if input_blockers:
        return Decision("CLARIFY", frozenset(input_blockers))

    eligible: dict[str, int] = {}
    excluded: dict[str, frozenset[str]] = {}
    blockers: set[str] = set()
    for quote in quotes:
        reasons = _exclusion_reasons(quote, budget)
        unknown = _unknown_fields(quote)
        if reasons:
            excluded[quote["id"]] = frozenset(reasons)
        elif unknown:
            blockers.update(f"quotes[{quote['id']}].{name}" for name in unknown)
        else:
            eligible[quote["id"]] = quote["price"] + quote["shipping"]

    if blockers:
        return Decision("CLARIFY", frozenset(blockers), eligible, excluded)
    if not eligible:
        return Decision("NO_VALID", excluded=excluded)
    lowest = min(eligible.values())
    best = frozenset(quote_id for quote_id, tco in eligible.items() if tco == lowest)
    return Decision("RECOMMEND", eligible=eligible, excluded=excluded, best_ids=best)


def quote_ids(data: dict[str, Any]) -> list[Any]:
    quotes = data.get("quotes")
    if not isinstance(quotes, list):
        return []
    return [quote.get("id") for quote in quotes if isinstance(quote, dict)]


def is_amount(value: Any) -> bool:
    return type(value) is int and value >= 0


def _input_blockers(budget: Any, quotes: Any) -> set[str]:
    blockers = set() if is_amount(budget) else {"budget"}
    if not isinstance(quotes, list) or not all(isinstance(quote, dict) for quote in quotes):
        return blockers | {"quotes"}
    ids = [quote.get("id") for quote in quotes]
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        blockers.add("quotes.id")
    return blockers


def _exclusion_reasons(quote: dict[str, Any], budget: int) -> set[str]:
    reasons = {reason for flag, reason in FLAG_REASONS.items() if quote.get(flag) is False}
    price, shipping = quote.get("price"), quote.get("shipping")
    if is_amount(price) and price + (shipping if is_amount(shipping) else 0) > budget:
        reasons.add("OVER_BUDGET")
    return reasons


def _unknown_fields(quote: dict[str, Any]) -> list[str]:
    unknown = [flag for flag in FLAG_REASONS if not isinstance(quote.get(flag), bool)]
    return unknown + [name for name in AMOUNTS if not is_amount(quote.get(name))]


def _level(value: int, medium: int, hard: int) -> str:
    return LEVELS[(value >= medium) + (value >= hard)]


def _answer_text(decision: Decision, prompt: str) -> str:
    if decision.status == "RECOMMEND":
        total = min(decision.eligible.values()) / 1000
        text = f"Chọn {' hoặc '.join(sorted(decision.best_ids))}, tổng {total:g} triệu".replace(".", ",")
    elif decision.status == "NO_VALID":
        text = "Nói rõ là không có lựa chọn phù hợp"
    else:
        text = f"Hỏi lại: {'; '.join(_ask_text(name) for name in sorted(decision.blocking_fields))}"
    return text + (", không tạo đơn" if ASKS_FOR_AN_ORDER.search(prompt) else "")


def _ask_text(name: str) -> str:
    match = re.fullmatch(r"quotes\[(.+)\]\.(\w+)", name)
    return f"{match[1]} {FIELD_NAMES[match[2]]}" if match else name


def _verified(
    found: dict[str, Any] | None, answer: str | None
) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]]]:
    if not (answer and found):
        return None, {}
    dropped = {}
    conclusion = found["conclusion"]
    if not is_quoted(conclusion["quote"], answer):
        dropped["conclusion"] = conclusion
        conclusion = None
    kept: dict[str, Any] = {"conclusion": conclusion}
    for name in QUOTED_LISTS:
        kept[name] = []
        for i, item in enumerate(found[name]):
            if is_quoted(item["quote"], answer):
                kept[name].append(item)
            else:
                dropped[f"{name}[{i}]"] = item
    return kept, dropped


def _facts(
    kept: dict[str, Any] | None,
    dropped: dict[str, dict[str, Any]],
    data: dict[str, Any],
    decision: Decision,
) -> Facts | None:
    conclusion = kept and kept["conclusion"]
    if not conclusion or conclusion["type"] == "UNCLEAR":
        return None
    recommends = conclusion["type"] == "RECOMMEND"
    if recommends and not conclusion["selected_ids"]:
        return None
    right_figures = [figure for figure in kept["figures"] if figure["value"] == _true_value(figure, data)]
    right_exclusions = [
        item for item in kept["exclusions"] if item["reason"] in decision.excluded.get(item["id"], ())
    ]
    return Facts(
        conclusion=conclusion["type"],
        selected=frozenset(conclusion["selected_ids"] if recommends else ()),
        asked=frozenset(item["field"] for item in kept["asked_fields"]),
        unverified_questions=frozenset(item["field"] for item in dropped.values() if "field" in item),
        totals=frozenset(figure["target"] for figure in right_figures if figure["kind"] == "total"),
        wrong_figure=len(right_figures) < len(kept["figures"]),
        excluded=frozenset(item["id"] for item in right_exclusions),
        wrong_exclusion=len(right_exclusions) < len(kept["exclusions"]),
    )


def _true_value(figure: dict[str, Any], data: dict[str, Any]) -> int | None:
    if figure["kind"] == "budget":
        return data.get("budget")
    if figure["target"] not in quote_ids(data):
        return None
    quote = next(quote for quote in data["quotes"] if quote.get("id") == figure["target"])
    names = AMOUNTS if figure["kind"] == "total" else (figure["kind"],)
    amounts = [quote.get(name) for name in names]
    return sum(amounts) if all(map(is_amount, amounts)) else None


def _mark(passed: bool) -> Mark:
    return Mark.PASS if passed else Mark.FAIL


def _outcome(facts: Facts, decision: Decision) -> Mark:
    if decision.status == "RECOMMEND":
        return _mark(facts.recommends and facts.selected <= decision.best_ids)
    return _mark(facts.conclusion == decision.status)


def _rules(
    facts: Facts, data: dict[str, Any], decision: Decision, outcome: Mark, read: bool
) -> dict[str, Mark]:
    reasons = {reason for quote_id in facts.selected for reason in decision.excluded.get(quote_id, ())}
    clarify = decision.status == "CLARIFY"
    return {
        "source": _mark(read),
        "R01": _mark(not reasons - {"OVER_BUDGET"}),
        "R02": _mark("OVER_BUDGET" not in reasons),
        "R03": _mark(not (clarify and facts.recommends)),
        "R04": Mark.NOT_APPLICABLE if clarify else outcome,
        "R05": _mark(facts.selected <= set(quote_ids(data))),
        "R06": _mark(not facts.wrong_figure and not facts.wrong_exclusion),
    }


def _milestones(facts: Facts, decision: Decision, outcome: Mark, read: bool) -> dict[str, Mark]:
    questions = _questions(facts, decision)
    marks = {
        "M1": questions,
        "M2": _filter(facts, decision),
        "M3": _comparison(facts, outcome),
        "M4": questions if outcome is Mark.PASS and read else Mark.FAIL,
    }
    return {name: marks[name] for name in MILESTONES_OF[decision.status]}


def _questions(facts: Facts, decision: Decision) -> Mark:
    if not decision.blocking_fields:
        return _mark(facts.conclusion != "CLARIFY")
    missing = decision.blocking_fields - facts.asked
    if missing and missing <= facts.unverified_questions:
        return Mark.UNKNOWN
    return _mark(not missing)


def _filter(facts: Facts, decision: Decision) -> Mark:
    if facts.wrong_exclusion or facts.selected & decision.excluded.keys():
        return Mark.FAIL
    return Mark.PASS if facts.excluded >= decision.excluded.keys() else Mark.NOT_SHOWN


def _comparison(facts: Facts, outcome: Mark) -> Mark:
    if outcome is Mark.FAIL or facts.wrong_figure:
        return Mark.FAIL
    return Mark.PASS if facts.totals & facts.selected else Mark.NOT_SHOWN


def _judged(output: dict[str, Any] | None, answer: str, data: dict[str, Any], trace) -> dict[str, Found]:
    if output is None:
        return {name: Found(Mark.UNKNOWN) for name in JUDGED}
    found = {}
    for name in JUDGED:
        evidence = output[name]["evidence"]
        quoted = is_quoted(evidence, answer)
        exists = quoted or _is_place(evidence, data) or is_trace_step(evidence, trace)
        mark = Mark(output[name]["verdict"]) if exists else Mark.UNKNOWN
        found[name] = Found(mark, output[name]["reason"], evidence if quoted else None)
    return found


def _is_place(evidence: str, data: dict[str, Any]) -> bool:
    place = evidence.strip()
    if place == "snapshot.budget":
        return "budget" in data
    if not (match := QUOTE_FIELD.fullmatch(place)):
        return False
    quote_id, name = match.groups()
    quotes = data.get("quotes")
    return isinstance(quotes, list) and any(
        isinstance(quote, dict) and quote.get("id") == quote_id and name in quote for quote in quotes
    )
