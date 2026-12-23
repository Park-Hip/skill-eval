from __future__ import annotations

import re
from dataclasses import asdict
from typing import Any

from skill_eval import sessions
from skill_eval.batch import case_record
from skill_eval.pack_shapes import GROUPS, LEVELS
from skill_eval.packs import PROMPTS, Criterion, Pack, not_approved, read
from skill_eval.readers import judge_prompt

SECTION = re.compile(r"^## (.+)$", re.MULTILINE)


def pack_view(pack: Pack) -> dict[str, Any]:
    concluding = pack.cases_for("conclusion")
    groups = {case.group for case in concluding}
    levels = {(name, level) for case in concluding for name, level in case.complexity.items()}
    return {
        "id": pack.id,
        "title": pack.title,
        "summary": pack.summary,
        "contract": pack.contract,
        "overview": list(pack.overview) or _parts(pack.contract),
        "limits": list(pack.limits),
        "approved": not not_approved(pack),
        "approval": pack.approval,
        "repeats": pack.repeats,
        "endings": [asdict(ending) for ending in pack.endings],
        "milestones": [asdict(milestone) for milestone in pack.milestones],
        "dimensions": list(pack.dimensions),
        "criteria": [_criterion(criterion) for criterion in pack.criteria],
        "ways": [asdict(way) for way in pack.ways],
        "cases": [case_record(case) for case in pack.cases],
        "gold": [asdict(one) for one in pack.gold],
        "not_tried": {
            "groups": [group for group in GROUPS if group not in groups],
            "dimensions": [
                one["id"]
                for one in pack.dimensions
                if not any((one["id"], level) in levels for level in LEVELS[1:])
            ],
        },
        "agent": {
            "prompt": pack.role,
            "model": sessions.EXECUTOR_MODEL,
            "effort": sessions.EXECUTOR_EFFORT,
            "tools": [
                shown
                | {"label": tool["label"], "denied": "denied" in tool}
                | {"gives": tool.get("gives"), "adds": tool.get("adds", {})}
                for shown, tool in zip(pack.tool_list, pack.tools, strict=True)
            ],
        },
        "grader": {
            "model": sessions.GRADER_MODEL,
            "effort": sessions.GRADER_EFFORT,
            "readers": {
                name: {"prompt": pack.checks.PROMPTS[name], "schema": pack.checks.SCHEMAS[name]}
                for name in (pack.checks.READERS if pack.checks else ())
            },
        },
    }


def _criterion(criterion: Criterion) -> dict[str, Any]:
    prompts = {"fact": lambda one: read(PROMPTS / "fact.md").strip(), "judge": judge_prompt}
    prompt = prompts.get(criterion.grade_by)
    return asdict(criterion) | {"prompt": prompt(criterion) if prompt else None}


def _parts(contract: str) -> list[dict[str, str]]:
    pieces = SECTION.split(contract)[1:]
    return [
        {"part": name.strip(), "text": text.strip()}
        for name, text in zip(pieces[::2], pieces[1::2], strict=True)
    ]
