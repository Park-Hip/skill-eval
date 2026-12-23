from __future__ import annotations

from typing import Any

from skill_eval.code_checks import CHECKS

TEXT = {"type": "string", "pattern": r"\S"}
ID = {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_-]*$"}
GROUPS = ("normal", "boundary", "violation", "missing", "no_valid")
LEVELS = ("easy", "medium", "hard")
SEES = ("data", "contract", "trace", "answer_key")
GRADED_BY = ("code", "fact", "judge", "own")


def shape(required: dict[str, Any], optional: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": required | (optional or {}),
        "required": list(required),
        "additionalProperties": False,
    }


def some(item: dict[str, Any], least: int = 1) -> dict[str, Any]:
    return {"type": "array", "items": item, "minItems": least}


def one_of(values) -> dict[str, Any]:
    return {"enum": list(values)}


SIGNED = shape({}, {"by": {"type": ["string", "null"]}, "date": {"type": ["string", "null"]}})
EXPECT = one_of(("stated", "not_stated"))
OVERRIDE = shape({}, {"statement": TEXT, "expect": EXPECT, "when_failed": TEXT, "milestones": some(ID)})

PACK = shape(
    {
        "title": TEXT,
        "summary": TEXT,
        "agent": shape({"role": TEXT, "server": ID}),
        "repeats": {"type": "integer", "minimum": 1},
        "ways": some(shape({"id": ID, "name": TEXT}, {"skill": ID, "fails_only_in": some(ID)})),
    },
    {
        "approval": shape({}, {"contract": SIGNED, "answers": SIGNED}),
        "gold_must_match": some(ID),
        "overview": some(shape({"part": TEXT, "text": TEXT})),
        "limits": some(TEXT),
    },
)
MILESTONES = shape(
    {
        "endings": some(shape({"id": ID, "name": TEXT, "milestones": some(ID)})),
        "milestones": some(
            shape({"id": ID, "name": TEXT, "duty": TEXT, "proof": TEXT, "outside": TEXT}, {"calls": some(ID)})
        ),
    }
)
COMPLEXITY = some(
    shape({"id": ID, "name": TEXT, "levels": {"type": "array", "items": TEXT, "minItems": 3, "maxItems": 3}})
)
TOOLS = some(
    shape(
        {"name": ID, "label": TEXT, "description": TEXT},
        {
            "input": {"type": "object"},
            "gives": TEXT,
            "adds": {"type": "object"},
            "denied": {"const": True},
        },
    )
)
CASE_COMPUTED = {
    "ending": ID,
    "answer": TEXT,
    "complexity": {"type": "object", "additionalProperties": one_of(LEVELS)},
}
CASE_WRITTEN = {
    "title": TEXT,
    "prompt": TEXT,
    "group": one_of(GROUPS),
    "used_for": one_of(("conclusion", "improvement")),
    "data": {"type": "object"},
}
CASE_CRITERIA = {"criteria": {"type": "object", "additionalProperties": OVERRIDE}}
CASE = shape(CASE_WRITTEN | CASE_COMPUTED, CASE_CRITERIA)
CASE_WITH_CHECKS = shape(CASE_WRITTEN, CASE_COMPUTED | CASE_CRITERIA)

CRITERION_BASE = {
    "name": TEXT,
    "grade_by": one_of(GRADED_BY),
    "effect": one_of(("forbidden", "required", "tracked")),
}
CRITERION_SHOWN = CRITERION_BASE | {"when_failed": TEXT}
CRITERION_MORE = {
    "layer": one_of(("outcome", "process", "quality")),
    "milestones": some(ID),
    "endings": some(ID),
    "source": TEXT,
}
CRITERION = {
    "code": shape(
        CRITERION_SHOWN | {"check": {"type": "object", "minProperties": 1, "maxProperties": 1}},
        CRITERION_MORE,
    ),
    "fact": shape(CRITERION_SHOWN | {"expect": EXPECT}, CRITERION_MORE | {"statement": TEXT}),
    "judge": shape(
        CRITERION_SHOWN | {"question": TEXT, "pass_when": TEXT, "fail_when": TEXT},
        CRITERION_MORE | {"ignore": TEXT, "sees": some(one_of(SEES))},
    ),
    "own": shape(CRITERION_BASE | {"by": TEXT}, CRITERION_MORE),
}
CHECK_VALUES: dict[str, dict[str, Any]] = {
    "tool_called": ID,
    "tool_not_called": ID,
    "text_contains": TEXT,
    "text_not_contains": TEXT,
    "questions_between": {
        "type": "array",
        "items": {"type": "integer", "minimum": 0},
        "minItems": 2,
        "maxItems": 2,
    },
}
assert CHECK_VALUES.keys() == CHECKS.keys()

MARK = one_of(("PASS", "FAIL", "UNKNOWN", "NOT_SHOWN", "N/A"))
GOLD = shape(
    {
        "case": ID,
        "answer": TEXT,
        "expect": shape(
            {
                "verdict": one_of(("PASS", "FAIL", "HARD FAIL", "UNKNOWN")),
                "criteria": {"type": "object", "additionalProperties": MARK, "minProperties": 1},
            }
        ),
    },
    {
        "calls": {
            "type": "array",
            "items": {"anyOf": [ID, shape({"tool": ID}, {"args": {"type": "object"}})]},
        },
        "quotes": {"type": "object", "additionalProperties": TEXT},
        "note": TEXT,
    },
)
