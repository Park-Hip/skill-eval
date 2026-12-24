import json
from pathlib import Path
from typing import Any

SAVED = Path(__file__).resolve().parents[1] / "site" / "data" / "phong-van"
WAYS = {"SKILL_FULL": "a", "SKILL_CUT": "b", "NO_SKILL": "none"}
MARKS = {"PASS": "pass", "FAIL": "fail", "UNKNOWN": "unclear"}
MILESTONE_MARKS = {
    "PASS": "pass",
    "FAIL": "fail",
    "BROKEN": "broken",
    "UNKNOWN": "unclear",
    "NOT_SHOWN": "not_proven",
}
REQUIREMENTS = {"Bắt buộc": "required", "Điều cấm": "forbidden"}


def _saved(name: str) -> Any:
    return json.loads((SAVED / f"{name}.json").read_text(encoding="utf-8"))


PAGE_CHECKS = ("questions_between", "items_between", "words_between", "contains_all", "contains_none")


def _grader(criterion: dict[str, Any]) -> str:
    if criterion["check"] and criterion["check"][0] in PAGE_CHECKS:
        return "code"
    return "fact" if criterion["effect"] == "forbidden" else "judge"


def _requirements(contract: str) -> list[dict[str, str]]:
    lines = contract.split("## Yêu cầu nghiệp vụ")[1].split("\n## ")[0].splitlines()
    found = []
    for line in lines:
        kind, _, text = line.removeprefix("- ").partition(": ")
        if line.startswith("- "):
            found.append(
                {"id": f"Y{len(found) + 1}", "text": text or kind, "kind": REQUIREMENTS.get(kind, "flexible")}
            )
    return found


def interview() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    pack, saved = _saved("pack"), _saved("run")
    metadata = saved["metadata"]
    cases = [case for case in pack["cases"] if case["used_for"] == "conclusion"]
    situation_ids = {case["case_id"]: f"S{n}" for n, case in enumerate(cases, 1)}
    criterion_ids = {one["id"]: f"T{n}" for n, one in enumerate(pack["criteria"], 1)}
    applied = {trial["case_id"]: frozenset(trial["criteria"]) for trial in saved["trials"]}

    endings: dict[tuple[str, frozenset[str] | None], str] = {}
    ending_of = {}
    for case in cases:
        key = (case["ending"], applied.get(case["case_id"]))
        if case["case_id"] in applied:
            ending_of[case["case_id"]] = endings.setdefault(key, f"K{len(endings) + 1}")
    named = {one["id"]: one for one in pack["endings"]}
    for case in cases:
        if case["case_id"] not in ending_of:
            ending_of[case["case_id"]] = next(
                id for (ending, _), id in endings.items() if ending == case["ending"]
            )

    def endings_where(test) -> list[str]:
        return [id for (ending, criteria), id in endings.items() if test(ending, criteria)]

    criteria = [
        {
            "id": criterion_ids[one["id"]],
            "name": one["name"],
            "kind": "nice" if one["effect"] == "tracked" else one["effect"],
            "layer": one["layer"],
            "grade_by": _grader(one),
            "levels": {
                "pass": one["pass_when"] or one["name"],
                "partial": None,
                "fail": one["fail_when"] or one["when_failed"] or f"Không đạt: {one['name']}",
            },
            "check": {"name": one["check"][0], "value": one["check"][1], "partial_within": None}
            if one["check"] and one["check"][0] in PAGE_CHECKS
            else None,
            "sees": [],
            "milestones": one["milestones"]
            or sorted(
                {
                    milestone
                    for case in cases
                    for milestone in case["criteria"].get(one["id"], {}).get("milestones", [])
                }
            ),
            "endings": endings_where(lambda _, used, name=one["id"]: name in used),
            "from": None,
        }
        for one in pack["criteria"]
    ]
    ways = {way["id"]: way for way in pack["ways"]}
    project = {
        "version": 2,
        "id": pack["id"],
        "name": pack["title"],
        "created_at": metadata["started_at"],
        "updated_at": metadata["started_at"],
        "model": metadata["executor_model"],
        "makes_files": False,
        "skills": [
            {
                "id": WAYS[config],
                "name": ways[config]["name"],
                "description": pack["summary"],
                "body": ways[config]["body"],
                "files": [],
            }
            for config in ("SKILL_FULL", "SKILL_CUT")
        ],
        "interview": {"good": "", "mistakes": "", "never": ""},
        "contract": {
            "goal": pack["summary"],
            "input": "",
            "output": "",
            "requirements": _requirements(pack["contract"]),
            "exceptions": "",
            "duties": "",
            "evidence": "",
        },
        "dimensions": [
            {"id": one["id"], "levels": dict(zip(("easy", "medium", "hard"), one["levels"], strict=True))}
            for one in pack["dimensions"]
        ],
        "endings": [{"id": id, "name": named[ending]["name"]} for (ending, _), id in endings.items()],
        "milestones": [
            {
                "id": one["id"],
                "name": one["name"],
                "duty": one["duty"],
                "proof": one["proof"],
                "outside": one["outside"],
                "endings": endings_where(
                    lambda ending, _, name=one["id"]: name in named[ending]["milestones"]
                ),
            }
            for one in pack["milestones"]
        ],
        "criteria": criteria,
        "situations": [
            {
                "id": situation_ids[case["case_id"]],
                "title": case["title"],
                "group": case["group"],
                "prompt": case["prompt"],
                "data": "\n\n".join(case["data"].values()),
                "ending": ending_of[case["case_id"]],
                "answer": case["answer"],
                "complexity": case["complexity"],
            }
            for case in cases
        ],
        "written": {},
        "approved": dict.fromkeys(("contract", "milestones", "situations"), metadata["started_at"]),
        "locked": metadata["run_id"],
        "ran": metadata["run_id"],
    }
    run = {
        "id": metadata["run_id"],
        "project": project["id"],
        "kind": "full",
        "started_at": metadata["started_at"],
        "finished_at": metadata["finished_at"],
        "frozen": project,
        "ways": ["a", "b", "none"],
        "situations": [one["id"] for one in project["situations"]],
        "repeats": pack["repeats"],
        "suggestions": {},
    }
    trials = [
        {
            "id": f"{situation_ids[one['case_id']]}/{WAYS[one['config']]}/{one['repeat']}",
            "run": run["id"],
            "situation": situation_ids[one["case_id"]],
            "way": WAYS[one["config"]],
            "repeat": one["repeat"],
            "state": "graded",
            "answer": one["answer"],
            "files": [],
            "cut_short": False,
            "opened": None,
            "model": one["actual_model"],
            "ms": one["duration_ms"],
            "calls": 1,
            "error": None,
            "marks": {
                criterion_ids[name]: {
                    "mark": MARKS[found["mark"]],
                    "said": found["said"],
                    "quote": found["quote"],
                }
                for name, found in one["criteria"].items()
            },
            "milestones": {
                name: MILESTONE_MARKS[mark] for name, mark in one["milestones"].items() if mark != "N/A"
            },
        }
        for one in saved["trials"]
    ]
    return run, trials
