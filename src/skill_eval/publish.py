"""Build the public site: the viewer and the allowed fields of one batch.

The site is always built whole in memory first. It is written only when everything about it is
acceptable, so a refusal never leaves half a site behind.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from skill_eval import inputs
from skill_eval.artifacts import find_private_data
from skill_eval.batch import BATCHES, CONFIGS, GROUPS, Refused
from skill_eval.gold import GOLD_ARTIFACT

SITE = inputs.ROOT / "site"
VIEWER = inputs.ROOT / "viewer"
REVIEWS = inputs.ROOT / "artifacts" / "reviews.json"


def _keys(names: str) -> dict[str, Any]:
    """Fields that are published whole."""
    return dict.fromkeys(names.split(), True)


# What may be published. A dict keeps the named keys, a one-item list applies to every item,
# and True keeps the value as it is. A field that is not named here never leaves the machine.
# Values that are whole are the data itself, such as what an agent answered or passed to a tool.
_CALL = _keys("tool args status")
_SESSION = _keys("status error actual_model effort cli_version duration_ms raw_output output")
_VERDICTS = {name: _keys("verdict reason evidence") for name in ("J1", "J2")}
_RULES = _keys("schema source R01 R02 R03 R04 R05 R06")
_MILESTONES = _keys("M1 M2 M3 M4")
_FLAGS = _keys("EXTRA_FIELDS MENTIONS_SKILL UNGRADED_LISTS PRIVATE_DATA_REMOVED")
# `evidence` of an attempt is not here: it names a folder on the operator's machine.
_ATTEMPT = _SESSION | {
    **_keys("attempt_no started_at private_data_removed"),
    "tool_events": [_CALL],
    "trace": {"reliable": True, "server": [_CALL], "stream": [_CALL]},
    "judge_calls": [_SESSION],
}
_TRIAL = _keys(
    "trial_id case_id config complexity source_type started_at duration_ms execution_status "
    "actual_model raw_output parsed_output verdict error"
) | {
    "tool_events": [_CALL],
    "rule_results": _RULES,
    "milestones": _MILESTONES,
    "judge_results": _VERDICTS,
    "flags": _FLAGS,
    "attempts": [_ATTEMPT],
}
_CASE = _keys("case_id title prompt") | {
    "snapshot": {"budget": True, "quotes": [_keys("id approved spec_match active price shipping")]},
    "expected": _keys("status blocking_fields best_ids")
    | {"eligible": [_keys("id tco")], "excluded": [_keys("id reasons")]},
    "complexity": _keys("C K I group"),
}
_METRICS = {
    **{name: _keys("count total percent") for name in ("pass_rate", "coverage", "milestones_passed")},
    **_keys("hard_fail unknown"),
}
_SIDES = dict.fromkeys(CONFIGS, _METRICS) | {"pass_rate_delta": True}
_RUN = {
    "metadata": _keys(
        "run_id started_at finished_at dataset_version contract_version skill_hash input_hashes "
        "runtime_version executor_model executor_effort judge_model judge_effort rubric_version git_commit"
    )
    | {
        "runtime_limits": _keys("agent_timeout_s judge_timeout_s"),
        "resumes": [_keys("resumed_at git_commit")],
    },
    "cases": [_CASE],
    "trials": [_TRIAL],
    "summary": _SIDES | {"by_complexity": dict.fromkeys(GROUPS, _SIDES)},
}
_GOLD = _keys("source_type started_at input_hashes judge_model judge_effort judge_interrupted") | {
    "private_data_removed": True,
    "fixtures": [
        _keys("id case_id code_match")
        | {
            "expected": {"hard_gate": True, "judge": _keys("J1 J2")},
            "actual": {
                "verdict": True,
                "rule_results": _RULES,
                "milestones": _MILESTONES,
                "judge_results": _VERDICTS,
                "flags": _FLAGS,
                "output": True,
            },
            "tool_events": [_CALL],
            "judge": {"calls": [_SESSION], "mismatch": True},
        }
    ],
}


def publish() -> str:
    """Write the site folder from the batch to report. Return that batch's run id."""
    files, run_id = build()
    draft = SITE.with_name(SITE.name + ".tmp")
    shutil.rmtree(draft, ignore_errors=True)
    for name, content in files.items():
        (draft / name).parent.mkdir(parents=True, exist_ok=True)
        (draft / name).write_bytes(content)
    if SITE.exists():
        shutil.rmtree(SITE)
    draft.rename(SITE)
    return run_id


def build() -> tuple[dict[str, bytes], str]:
    """Every file of the site by its path, and the batch it shows. Raises Refused when it may not be."""
    run, replaced = _batch_to_report()
    shown = _keep(run, _RUN)
    if replaced:
        # So that a reader can see a result was set aside, and why.
        shown["metadata"]["replaced_batches"] = replaced
    data = {
        "run.json": shown,
        "gold.json": _keep(_gold_of(run), _GOLD),
        "reviews.json": _reviews_of(run),
    }
    files = read_folder(VIEWER)
    for name, value in data.items():
        files[f"data/{name}"] = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if found := private_data_in(files):
        raise Refused("\n".join(["private data found. Remove it where it comes from:", *found]))
    return files, run["metadata"]["run_id"]


def private_data_in(files: dict[str, bytes]) -> list[str]:
    """One line per file that holds private data: its path and the kinds, never the data."""
    return [
        f"{name}: {', '.join(found)}"
        for name, content in sorted(files.items())
        if (found := find_private_data(content.decode(errors="replace")))
    ]


def read_folder(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()
    }


def out_of_date() -> list[str]:
    """The files of the site that differ from what `publish` would write now."""
    fresh, there = build()[0], read_folder(SITE)
    return sorted(name for name in fresh.keys() | there.keys() if fresh.get(name) != there.get(name))


def _keep(value: Any, allowed: Any) -> Any:
    if allowed is True or value is None:
        return value
    if isinstance(allowed, list):
        return [_keep(item, allowed[0]) for item in value]
    return {name: _keep(item, allowed[name]) for name, item in value.items() if name in allowed}


def _name(path: Path) -> str:
    return path.relative_to(inputs.ROOT).as_posix()


def _read(path: Path) -> Any:
    try:
        return json.loads(inputs.read(path))
    except ValueError as error:
        raise Refused(f"{_name(path)} is not valid JSON: {error}") from None


def _refuse_sample(path: Path, data: dict[str, Any], *other_sources: str) -> None:
    """Sample files say so in a note, and their results are not labelled as what they claim to be."""
    if "sample_note" in data or other_sources:
        raise Refused(f"{_name(path)} holds sample data, which is never published.")


def _batch_to_report() -> tuple[dict[str, Any], list[dict[str, str]]]:
    """The first finished batch that was not replaced, and the replaced ones with their reasons.

    A batch is replaced only by writing the technical error in `replaced.md` beside its run.json.
    """
    replaced = []
    for note in sorted(BATCHES.glob("*/replaced.md")):
        reason = inputs.read(note).strip()
        if not reason:
            raise Refused(f"{_name(note)} is empty. Write the technical error that made the batch unusable.")
        if not note.with_name("run.json").exists():
            raise Refused(f"{_name(note.with_name('run.json'))} is missing. A replaced batch is kept.")
        replaced.append({"run_id": note.parent.name, "reason": reason})
    left_out = {entry["run_id"] for entry in replaced}
    finished = [
        (path, record)
        for path in BATCHES.glob("*/run.json")
        if path.parent.name not in left_out and (record := _read(path))["metadata"]["finished_at"]
    ]
    if not finished:
        raise Refused("no batch has finished. Run `skill-eval batch` until it says it is done.")
    path, run = min(finished, key=lambda item: item[1]["metadata"]["started_at"])
    sources = (trial["source_type"] for trial in run["trials"])
    _refuse_sample(path, run["metadata"], *(source for source in sources if source != "LIVE"))
    return run, replaced


def _gold_of(run: dict[str, Any]) -> dict[str, Any]:
    name = _name(GOLD_ARTIFACT)
    if not GOLD_ARTIFACT.exists():
        raise Refused(f"no gold result in {name}. Put back the one the batch started on.")
    gold = _read(GOLD_ARTIFACT)
    _refuse_sample(GOLD_ARTIFACT, gold, *([] if gold.get("source_type") == "GOLD" else ["not GOLD"]))
    if gold["input_hashes"] != run["metadata"]["input_hashes"]:
        raise Refused(f"{name} was graded on other inputs than the batch. Put back the one it started on.")
    return gold


def _reviews_of(run: dict[str, Any]) -> dict[str, Any]:
    """The reviewer's hand-written notes. A mistake in the file would hide a note, so it is refused."""
    if not REVIEWS.exists():
        return {"trials": {}}
    reviews = _read(REVIEWS)
    name, run_id = _name(REVIEWS), run["metadata"]["run_id"]
    if not isinstance(reviews, dict) or not isinstance(reviews.get("trials", {}), dict):
        raise Refused(f'{name} must be an object with "run_id", "what_to_fix" and "trials".')
    _refuse_sample(REVIEWS, reviews)
    if reviews.get("run_id") != run_id:
        raise Refused(f'{name} is not about the batch being published. Its "run_id" must be "{run_id}".')
    notes = reviews.get("trials", {})
    if unknown := sorted(notes.keys() - {trial["trial_id"] for trial in run["trials"]}):
        raise Refused(f"{name} has notes on trials that do not exist: {', '.join(unknown)}")
    if not all(isinstance(text, str) for text in [reviews.get("what_to_fix", ""), *notes.values()]):
        raise Refused(f'{name}: "what_to_fix" and every note in "trials" must be text.')
    return _keep(reviews, _keys("what_to_fix trials"))
