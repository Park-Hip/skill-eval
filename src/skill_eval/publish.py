"""Build the public site: the viewer and the allowed fields of one batch.

The site is always built whole in memory first. It is written only when everything about it is
acceptable, so a refusal never leaves half a site behind.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_eval import inputs, mock_server, sessions
from skill_eval.artifacts import find_private_data
from skill_eval.batch import BATCH, GROUPS, PROBE, READERS, Refused, Suite, git
from skill_eval.gold import GOLD_ARTIFACT
from skill_eval.grading import CRITERIA, FINISHED, MILESTONES, RULES, Flag, Layer, Verdict
from skill_eval.inputs import CASE_IDS, REPEATS, SKILLS

SITE = inputs.ROOT / "site"
VIEWER = inputs.ROOT / "viewer"
EARLIER = inputs.ROOT / "archive" / "v0.1" / "site"
REVIEWS = inputs.ROOT / "artifacts" / "reviews.json"


def _keys(names: str) -> dict[str, Any]:
    """Fields that are published whole."""
    return dict.fromkeys(names.split(), True)


# What may be published. A dict keeps the named keys, a one-item list applies to every item,
# and True keeps the value as it is. A field that is not named here never leaves the machine.
# Values that are whole are the data itself, such as what an agent answered or passed to a tool.
_CALL = _keys("tool args status")
_SESSION = _keys("status error actual_model effort cli_version duration_ms raw_output output")
_VERDICTS = {name: _keys("verdict reason evidence") for name in CRITERIA}
_RULES = dict.fromkeys(RULES, True)
_MILESTONES = dict.fromkeys(MILESTONES, True)
_LAYERS = dict.fromkeys(Layer, True)
_FLAGS = dict.fromkeys(Flag, True)
_EXTRACTION = {
    "conclusion": _keys("type selected_ids quote"),
    "asked_fields": [_keys("field quote")],
    "figures": [_keys("target kind value quote")],
    "exclusions": [_keys("id reason quote")],
}
_GRADE = _keys("verdict outcome r05_causes") | {
    "layers": _LAYERS,
    "rule_results": _RULES,
    "milestones": _MILESTONES,
    "judge_results": _VERDICTS,
    "flags": _FLAGS,
    "extraction": _EXTRACTION,
}
_READINGS = {kind: [_SESSION] for kind in READERS}
# `evidence` of an attempt is not here: it names a folder on the operator's machine.
_ATTEMPT = (
    _SESSION
    | _READINGS
    | _keys("attempt_no started_at private_data_removed")
    | {"tool_events": [_CALL], "trace": {"reliable": True, "server": [_CALL], "stream": [_CALL]}}
)
_TRIAL = (
    _keys(
        "trial_id case_id config repeat complexity source_type started_at duration_ms execution_status "
        "actual_model answer error"
    )
    | _GRADE
    | {"tool_events": [_CALL], "attempts": [_ATTEMPT]}
)
_CASE = _keys("case_id title prompt") | {
    "snapshot": {"budget": True, "quotes": [_keys("id approved spec_match active price shipping")]},
    "expected": _keys("status blocking_fields best_ids")
    | {"eligible": [_keys("id tco")], "excluded": [_keys("id reasons")]},
    "complexity": _keys("C K I group"),
}
_RATE = _keys("count total percent")
_METRICS = {
    **dict.fromkeys(("pass_rate", "cases_passed", "coverage", "milestones_passed"), _RATE),
    **_keys("hard_fail fail unknown"),
    "milestones": dict.fromkeys(MILESTONES, _keys("passed failed not_shown unknown total")),
    "layers": dict.fromkeys(Layer, _RATE),
    "outcome_only": _RATE | {"differs": True},
    "effort": _keys("median_duration_ms median_tool_calls"),
}
_CONFIGS = dict.fromkeys(BATCH.configs + PROBE.configs, _METRICS)
_MODELS = "extractor_model extractor_effort judge_model judge_effort"
_RUN = {
    "metadata": _keys(
        "run_id started_at finished_at dataset_version contract_version extractor_version rubric_version "
        f"input_hashes runtime_version executor_model executor_effort {_MODELS} git_commit"
    )
    | {
        "runtime_limits": _keys("agent_timeout_s extractor_timeout_s judge_timeout_s"),
        "resumes": [_keys("resumed_at git_commit")],
    },
    "skills": [_keys("config written_by left_out body")],
    "cases": [_CASE],
    "trials": [_TRIAL],
    "summary": {
        "configs": _CONFIGS,
        "conclusions": dict.fromkeys(SKILLS, _keys("conclusion because")),
        "by_complexity": dict.fromkeys(GROUPS, _CONFIGS),
    },
}
_GOLD = _keys(f"source_type started_at input_hashes {_MODELS} interrupted private_data_removed") | {
    "fixtures": [
        _keys("id case_id answer gate_match mismatch")
        | _READINGS
        | {
            "expected": _keys("verdict conclusion selected_ids hard_gate marks"),
            "actual": _GRADE,
            "tool_events": [_CALL],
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
    run, set_aside = _batch_to_report(BATCH)
    data = {
        "engine.json": _engine_of(run),
        "run.json": _shown(run, set_aside),
        "probe.json": _probe_of(run),
        "gold.json": _keep(_gold_of(run), _GOLD),
        "reviews.json": _reviews_of(run),
    }
    files = read_folder(VIEWER)
    if "index.html" not in files:
        raise Refused(f"there is no page to publish in {_name(VIEWER)}/.")
    files |= {f"v0.1/{name}": content for name, content in read_folder(EARLIER).items()}
    for name, value in data.items():
        files[f"data/{name}"] = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if found := private_data_in(files):
        raise Refused("\n".join(["private data found. Remove it where it comes from:", *found]))
    return files, run["metadata"]["run_id"]


def _shown(run: dict[str, Any], set_aside: list[dict[str, Any]]) -> dict[str, Any]:
    shown = _keep(run, _RUN)
    if set_aside:
        # So that a reader can see a result was set aside, why, and what it had found.
        shown["metadata"]["replaced_batches"] = set_aside
    return shown


def _probe_of(run: dict[str, Any]) -> dict[str, Any] | None:
    if not PROBE.folder.exists():
        return None
    probe, set_aside = _batch_to_report(PROBE)
    if changed := [name for name, value in _conditions(run).items() if _conditions(probe)[name] != value]:
        raise Refused(
            f"probe {probe['metadata']['run_id']} did not run under the conditions of the batch "
            f"({', '.join(changed)}). Run `skill-eval probe --new` and write why the old one was set aside."
        )
    return _shown(probe, set_aside)


def _conditions(run: dict[str, Any]) -> dict[str, Any]:
    metadata = run["metadata"]
    names = [f"{who}_{what}" for who in ("executor", "extractor", "judge") for what in ("model", "effort")]
    return {name: metadata[name] for name in ("runtime_version", *names)} | {
        "inputs": inputs.without_skills(metadata["input_hashes"])
    }


def _engine_of(run: dict[str, Any]) -> dict[str, Any]:
    now = inputs.without_skills(inputs.input_hashes())
    then = inputs.without_skills(run["metadata"]["input_hashes"])
    if changed := sorted(name for name in now.keys() | then.keys() if now.get(name) != then.get(name)):
        raise Refused(
            f"the inputs changed since the batch ({', '.join(changed)}), so a skill tried on the page "
            "would not be graded like the batch. Restore them, or run a new batch."
        )
    return engine_inputs()


def engine_inputs() -> dict[str, Any]:
    return {
        "case_ids": list(CASE_IDS),
        "repeats": REPEATS,
        "contract": inputs.read(inputs.CONTRACT),
        "executor": {
            "prompt": inputs.executor_system_prompt("NO_SKILL"),
            "model": sessions.EXECUTOR_MODEL,
            "effort": sessions.EXECUTOR_EFFORT,
            "tools": mock_server.TOOLS,
            "currency_unit": mock_server.CURRENCY_UNIT,
        },
        "extractor": {
            "prompt": inputs.read(inputs.EXTRACT_PROMPT).strip(),
            "schema": json.loads(inputs.read(inputs.EXTRACT_SCHEMA)),
            "model": sessions.EXTRACTOR_MODEL,
            "effort": sessions.EXTRACTOR_EFFORT,
        },
        "judge": {
            "prompt": inputs.read(inputs.JUDGE_PROMPT).strip(),
            "schema": json.loads(inputs.read(inputs.JUDGE_SCHEMA)),
            "model": sessions.JUDGE_MODEL,
            "effort": sessions.JUDGE_EFFORT,
        },
    }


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


def _batch_to_report(suite: Suite) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The first finished batch that was not replaced, and every batch that was set aside.

    A batch is set aside only by writing why in `replaced.md` in its folder. A batch that started
    before the published one and never finished has to be, so that no result disappears unseen.
    """
    set_aside, finished, unfinished = [], [], []
    for folder in sorted(path for path in suite.folder.glob("*") if path.is_dir()):
        path, note = folder / "run.json", folder / "replaced.md"
        record = _read(path) if path.exists() else None
        if note.exists():
            set_aside.append(_set_aside(suite, note, record))
        elif record and record["metadata"]["finished_at"]:
            finished.append((_started(folder, record), path, record))
        else:
            unfinished.append((_started(folder, record), folder))
    if not finished:
        raise Refused(
            f"no {suite.command} has finished. Run `skill-eval {suite.command}` until it says it is done."
        )
    started, path, run = min(finished, key=lambda item: item[0])
    if unexplained := [folder for earlier, folder in unfinished if earlier <= started]:
        notes = "\n".join(f"  {_name(folder / 'replaced.md')}" for folder in unexplained)
        raise Refused(
            f"a {suite.command} that started before {path.parent.name} never finished. "
            f"Write why it was set aside in:\n{notes}"
        )
    sources = (trial["source_type"] for trial in run["trials"])
    _refuse_sample(path, run["metadata"], *(source for source in sources if source != "LIVE"))
    return run, set_aside


def _started(folder: Path, record: dict[str, Any] | None) -> datetime:
    """When a batch started. Its folder is named after that, which is all a batch killed at once leaves."""
    if record:
        return datetime.fromisoformat(record["metadata"]["started_at"])
    try:
        return datetime.strptime(folder.name[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)  # Not a name `batch` gives, so it has to be explained.


def _set_aside(suite: Suite, note: Path, record: dict[str, Any] | None) -> dict[str, Any]:
    """What the site says about a batch that is not the published one: why, and what it had found."""
    reason = inputs.read(note).strip()
    if not reason:
        raise Refused(f"{_name(note)} is empty. Write why the batch was set aside.")
    if record is None:
        _check_nothing_ran(suite, note.parent)
    trials = record["trials"] if record else []
    verdicts = Counter(trial["verdict"] for trial in trials)
    if not record:
        verdicts[Verdict.UNKNOWN] = len(suite.plan)
    return {
        "run_id": note.parent.name,
        "reason": reason,
        "trials": len(suite.plan),
        "completed": sum(trial["execution_status"] in FINISHED for trial in trials),
        "verdicts": {verdict.value: verdicts[verdict] for verdict in Verdict},
    }


def _check_nothing_ran(suite: Suite, folder: Path) -> None:
    """A folder without run.json is a batch killed at once, unless it can be seen that it had one."""
    path = folder / "run.json"
    # run.json is written before any agent starts, so evidence or history means it was taken away.
    if (suite.evidence / folder.name).exists() or git("log", "--all", "--format=%h", "--", _name(path)):
        raise Refused(f"{_name(path)} is missing. A replaced batch is kept.")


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
    """The notes on the trials. A mistake in the file would hide a note, so it is refused."""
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
    texts = [reviews.get("written_by", ""), reviews.get("what_to_fix", ""), *notes.values()]
    if not all(isinstance(text, str) for text in texts):
        raise Refused(f'{name}: "written_by", "what_to_fix" and every note in "trials" must be text.')
    return _keep(reviews, _keys("written_by what_to_fix trials"))
