from __future__ import annotations

from typing import Any

from skill_eval.batch import case_record, grade_trial, stored_result, summarize
from skill_eval.claude_cli import Result, Status
from skill_eval.gold import gold_record
from skill_eval.grading import grade
from skill_eval.packs import Pack
from skill_eval.trace import ToolEvent, Trace

CALLS = "_calls"
RENAMED = {
    "judge_model": "grader_model",
    "judge_effort": "grader_effort",
    "judge_timeout_s": "grader_timeout_s",
}
DROPPED = ("extractor_model", "extractor_effort", "extractor_timeout_s")
REWRITTEN = ("case:", "skill:", "mock_server", "mcp_config")


def is_earlier(record: dict[str, Any]) -> bool:
    return "pack" not in record.get("metadata", record)


def upgrade_run(record: dict[str, Any], pack: Pack) -> dict[str, Any]:
    trials = [_upgraded_trial(trial, pack) for trial in record["trials"]]
    metadata = _renamed(record["metadata"])
    return {
        "metadata": metadata | {"pack": pack.id, "runtime_limits": _renamed(metadata["runtime_limits"])},
        "skills": record["skills"],
        "cases": [case_record(pack.case(case["case_id"])) for case in record["cases"]],
        "trials": trials,
        "summary": summarize(pack, trials),
    }


def upgrade_gold(record: dict[str, Any], pack: Pack) -> dict[str, Any]:
    fixtures = [_upgraded_gold(fixture, pack) for fixture in record["fixtures"]]
    return _renamed(record) | {"pack": pack.id, "fixtures": fixtures}


def changed_since(record: dict[str, Any], pack: Pack) -> list[str]:
    now = set(pack.hashes.values())
    changed = [
        name
        for name, value in record["metadata"]["input_hashes"].items()
        if not name.startswith(REWRITTEN) and name != "executor_prompt" and value not in now
    ]
    for case in record["cases"]:
        current = pack.case(case["case_id"])
        if (case["title"], case["prompt"], case["snapshot"]) != (current.title, current.prompt, current.data):
            changed.append(f"case:{case['case_id']}")
    return changed


def _renamed(record: dict[str, Any]) -> dict[str, Any]:
    return {RENAMED.get(name, name): value for name, value in record.items() if name not in DROPPED}


def _upgraded_trial(trial: dict[str, Any], pack: Pack) -> dict[str, Any]:
    kept = ("trial_id", "case_id", "config", "repeat", "source_type")
    upgraded = {name: trial[name] for name in kept} | {
        "complexity": pack.case(trial["case_id"]).level,
        "attempts": [_with_readings(attempt) for attempt in trial["attempts"]],
    }
    grade_trial(pack, upgraded)
    return upgraded


def _with_readings(holder: dict[str, Any]) -> dict[str, Any]:
    kept = {name: value for name, value in holder.items() if not name.endswith(CALLS)}
    calls = {name.removesuffix(CALLS): value for name, value in holder.items() if name.endswith(CALLS)}
    return kept | {"readings": calls}


def _upgraded_gold(fixture: dict[str, Any], pack: Pack) -> dict[str, Any]:
    one = next(gold for gold in pack.gold if gold.id == fixture["id"])
    events = tuple(ToolEvent(**event) for event in fixture["tool_events"])
    readings = _with_readings(fixture)["readings"]
    answer = fixture["answer"]
    result = grade(
        pack,
        pack.case(one.case_id),
        Result(Status.COMPLETED, None, answer, answer, events, None, None, 0),
        Trace(events, events),
        {name: stored_result(calls[-1]) for name, calls in readings.items() if calls},
    )
    return gold_record(pack, one, result) | {"tool_events": fixture["tool_events"], "readings": readings}
