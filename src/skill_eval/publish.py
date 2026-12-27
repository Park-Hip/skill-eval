from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_eval.artifacts import find_private_data
from skill_eval.batch import Refused, Suite, batch_of, git, try_of
from skill_eval.earlier import changed_since, is_earlier, upgrade_gold, upgrade_run
from skill_eval.gold import gold_path
from skill_eval.grading import FINISHED, FLAGS
from skill_eval.marks import Layer, Verdict
from skill_eval.pack_shapes import LEVELS
from skill_eval.pack_view import pack_view
from skill_eval.packs import ROOT, Pack, grader_hashes, load_pack, pack_ids, read

SITE = ROOT / "site"
VIEWER = ROOT / "viewer"
EARLIER = ROOT / "archive" / "v0.1" / "site"


def _keys(names: str) -> dict[str, Any]:
    return dict.fromkeys(names.split(), True)


_CALL = _keys("tool args status")
_SESSION = _keys("status error actual_model effort cli_version duration_ms raw_output output")
_FOUND = _keys("mark said quote")
_LAYERS = dict.fromkeys(Layer, True)
_RATE = _keys("count total percent")
_GRADER = "grader_model grader_effort"


def _run_fields(pack: Pack) -> dict[str, Any]:
    readings = _reading_fields(pack)
    trace = {"reliable": True, "server": [_CALL], "stream": [_CALL]}
    attempt = _SESSION | _keys("attempt_no started_at private_data_removed")
    trial = _keys(
        "trial_id case_id config repeat complexity source_type started_at duration_ms execution_status "
        "actual_model answer error verdict details"
    )
    flags = (*FLAGS, *(pack.checks.FLAGS if pack.checks else ()))
    names = [milestone.id for milestone in pack.milestones]
    metrics = {
        **dict.fromkeys(("pass_rate", "cases_passed", "coverage", "milestones_passed"), _RATE),
        **_keys("hard_fail fail unknown"),
        "milestones": dict.fromkeys(names, _keys("passed broken failed not_shown unknown total")),
        "layers": dict.fromkeys(Layer, _RATE),
        "outcome_only": _RATE | {"differs": True},
        "effort": _keys("median_duration_ms median_tool_calls"),
    }
    configs = {way.id: metrics for way in pack.ways}
    return {
        "metadata": _keys(
            "run_id pack started_at finished_at input_hashes runtime_version executor_model executor_effort "
            f"{_GRADER} git_commit"
        )
        | {
            "runtime_limits": _keys("agent_timeout_s grader_timeout_s"),
            "resumes": [_keys("resumed_at git_commit")],
        },
        "skills": [_keys("config written_by left_out body")],
        "cases": [
            _keys("case_id title prompt data group used_for ending answer complexity level details")
            | {
                "criteria": dict.fromkeys(
                    _criteria_fields(pack), _keys("statement expect when_failed milestones")
                )
            }
        ],
        "trials": [
            trial
            | {
                "layers": _LAYERS,
                "criteria": _criteria_fields(pack),
                "flags": dict.fromkeys(flags, True),
                "milestones": dict.fromkeys(names, True),
                "tool_events": [_CALL],
                "attempts": [attempt | {"tool_events": [_CALL], "trace": trace, "readings": readings}],
            }
        ],
        "summary": {
            "configs": configs,
            "conclusions": {way.id: _keys("conclusion because") for way in pack.ways if way.skill},
            "by_complexity": dict.fromkeys(LEVELS, configs),
        },
    }


def _criteria_fields(pack: Pack) -> dict[str, Any]:
    return {criterion.id: _FOUND for criterion in pack.criteria}


def _reading_fields(pack: Pack) -> dict[str, Any]:
    own = pack.checks.READERS if pack.checks else ()
    return {name: [_SESSION] for name in (*own, *(criterion.id for criterion in pack.criteria))}


def _gold_fields(pack: Pack) -> dict[str, Any]:
    return _keys(f"source_type pack started_at input_hashes {_GRADER} interrupted private_data_removed") | {
        "fixtures": [
            _keys("id case_id answer gate_match mismatch")
            | {
                "expected": _keys("verdict criteria"),
                "actual": {"verdict": True, "criteria": _criteria_fields(pack)},
                "tool_events": [_CALL],
                "readings": _reading_fields(pack),
            }
        ],
    }


def publish() -> list[str]:
    files, shown = build()
    draft = SITE.with_name(SITE.name + ".tmp")
    shutil.rmtree(draft, ignore_errors=True)
    for name, content in files.items():
        (draft / name).parent.mkdir(parents=True, exist_ok=True)
        (draft / name).write_bytes(content)
    if SITE.exists():
        shutil.rmtree(SITE)
    draft.rename(SITE)
    return shown


def build() -> tuple[dict[str, bytes], list[str]]:
    packs = [load_pack(pack_id) for pack_id in pack_ids()]
    data = {pack.id: data_of(pack) for pack in packs}
    if not any(one["run"] for one in data.values()):
        raise Refused("no batch has finished. Run `skill-eval batch <pack>` until it says it is done.")
    files = read_folder(VIEWER)
    if "index.html" not in files:
        raise Refused(f"there is no page to publish in {_name(VIEWER)}/.")
    files |= {f"v0.1/{name}": content for name, content in read_folder(EARLIER).items()}
    files |= data_files(data, catalog=files.get("data/packs.json"))
    if found := private_data_in(files):
        raise Refused("\n".join(["private data found. Remove it where it comes from:", *found]))
    shown = [
        f"{name}: {one['run']['metadata']['run_id'] if one['run'] else 'not run yet'}"
        for name, one in data.items()
    ]
    return files, shown


def data_files(data: dict[str, dict[str, Any]], *, catalog: bytes | None = None) -> dict[str, bytes]:
    listed = [
        {name: one["pack"][name] for name in ("id", "title", "summary")}
        | {"started_at": one["run"] and one["run"]["metadata"]["started_at"], "ways": _concluded(one)}
        | ({"sample": True} if one["run"] and "sample_note" in one["run"]["metadata"] else {})
        for one in data.values()
    ]
    files = {"data/packs.json": catalog if catalog is not None else _json(listed)}
    for pack_id, one in data.items():
        files |= {f"data/{pack_id}/{name}.json": _json(value) for name, value in one.items()}
    return files


def _concluded(data: dict[str, Any]) -> list[dict[str, Any]]:
    found = {}
    for run in filter(None, (data["run"], data["probe"])):
        found |= run["summary"]["conclusions"]
    return [
        {"name": way["name"], "left_out": way["left_out"], "conclusion": found[way["id"]]["conclusion"]}
        for way in data["pack"]["ways"]
        if way["id"] in found
    ]


def _json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def data_of(pack: Pack) -> dict[str, Any]:
    suite = batch_of(pack)
    run, set_aside = _batch_to_report(suite) if _folders(suite.folder) else (None, [])
    if run and (changed := _changed(run, pack)):
        raise Refused(
            f"{pack.id}: the inputs changed since the batch ({', '.join(changed)}), so the page would not "
            "show what the batch was graded by. Restore them, or run a new batch."
        )
    gold = _gold_of(pack, run)
    shown = run and _shown(pack, run, set_aside)
    probe = run and _probe_of(pack, run)
    reviews = _reviews_of(pack, shown, probe)
    return {
        "pack": pack_view(pack),
        "run": shown,
        "probe": probe,
        "try": _latest_try(pack),
        "gold": gold and _keep(gold, _gold_fields(pack)),
        "reviews": reviews,
    }


def _changed(run: dict[str, Any], pack: Pack) -> list[str]:
    if is_earlier(run):
        return changed_since(run, pack)
    then, now = grader_hashes(run["metadata"]["input_hashes"]), grader_hashes(pack.hashes)
    return sorted(name for name in now.keys() | then.keys() if now.get(name) != then.get(name))


def _shown(pack: Pack, run: dict[str, Any], set_aside: list[dict[str, Any]]) -> dict[str, Any]:
    shown = _keep(upgrade_run(run, pack) if is_earlier(run) else run, _run_fields(pack))
    if set_aside:
        shown["metadata"]["replaced_batches"] = set_aside
    return shown


def _latest_try(pack: Pack) -> dict[str, Any] | None:
    runs = [_read(path) for path in try_of(pack).folder.glob("*/run.json")]
    done = [run for run in runs if run["metadata"]["finished_at"]]
    if not done:
        return None
    return _keep(max(done, key=lambda run: run["metadata"]["started_at"]), _run_fields(pack))


def _probe_of(pack: Pack, run: dict[str, Any]) -> dict[str, Any] | None:
    suite = Suite(pack, "probe", "probes", "conclusion", pack.repeats)
    if not _folders(suite.folder):
        return None
    probe, set_aside = _batch_to_report(suite)
    if changed := [name for name, value in _conditions(run).items() if _conditions(probe)[name] != value]:
        raise Refused(
            f"{pack.id}: probe {probe['metadata']['run_id']} did not run under the conditions of the batch "
            f"({', '.join(changed)})."
        )
    return _shown(pack, probe, set_aside)


def _conditions(run: dict[str, Any]) -> dict[str, Any]:
    metadata = run["metadata"]
    names = [name for name in metadata if name.endswith(("_model", "_effort"))]
    hashes = metadata["input_hashes"].items()
    return {name: metadata[name] for name in ("runtime_version", *names)} | {
        "inputs": {name: value for name, value in hashes if not name.startswith(("skill:", "skills/"))}
    }


def _folders(folder: Path) -> list[Path]:
    return sorted(path for path in folder.glob("*") if path.is_dir())


def private_data_in(files: dict[str, bytes]) -> list[str]:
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
    fresh, there = build()[0], read_folder(SITE)
    return sorted(name for name in fresh.keys() | there.keys() if fresh.get(name) != there.get(name))


def _keep(value: Any, allowed: Any) -> Any:
    if allowed is True or value is None:
        return value
    if isinstance(allowed, list):
        return [_keep(item, allowed[0]) for item in value]
    return {name: _keep(item, allowed[name]) for name, item in value.items() if name in allowed}


def _name(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _read(path: Path) -> Any:
    try:
        return json.loads(read(path))
    except ValueError as error:
        raise Refused(f"{_name(path)} is not valid JSON: {error}") from None


def _refuse_sample(path: Path, data: dict[str, Any], *other_sources: str) -> None:
    if "sample_note" in data or other_sources:
        raise Refused(f"{_name(path)} holds sample data, which is never published.")


def _batch_to_report(suite: Suite) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    set_aside, finished, unfinished = [], [], []
    for folder in _folders(suite.folder):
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
            f"{suite.pack.id}: no {suite.command} has finished. Run `{suite.again}` until it says it is done."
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
    if record:
        return datetime.fromisoformat(record["metadata"]["started_at"])
    try:
        return datetime.strptime(folder.name[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)


def _set_aside(suite: Suite, note: Path, record: dict[str, Any] | None) -> dict[str, Any]:
    reason = read(note).strip()
    if not reason:
        raise Refused(f"{_name(note)} is empty. Write why the batch was set aside.")
    if record is None:
        _check_nothing_ran(suite, note.parent)
    trials = record["trials"] if record else []
    planned = len(trials) or len(suite.plan)
    verdicts = Counter(trial["verdict"] for trial in trials)
    if not record:
        verdicts[Verdict.UNKNOWN] = planned
    return {
        "run_id": note.parent.name,
        "reason": reason,
        "trials": planned,
        "completed": sum(trial["execution_status"] in FINISHED for trial in trials),
        "verdicts": {verdict.value: verdicts[verdict] for verdict in Verdict},
    }


def _check_nothing_ran(suite: Suite, folder: Path) -> None:
    path = folder / "run.json"
    if (suite.evidence / folder.name).exists() or git("log", "--all", "--format=%h", "--", _name(path)):
        raise Refused(f"{_name(path)} is missing. A replaced batch is kept.")


def _gold_of(pack: Pack, run: dict[str, Any] | None) -> dict[str, Any] | None:
    path = gold_path(pack)
    if not path.exists():
        if run:
            raise Refused(f"no gold result in {_name(path)}. Put back the one the batch started on.")
        return None
    gold = _read(path)
    _refuse_sample(path, gold, *([] if gold.get("source_type") == "GOLD" else ["not GOLD"]))
    if run and grader_hashes(gold["input_hashes"]) != grader_hashes(run["metadata"]["input_hashes"]):
        raise Refused(
            f"{_name(path)} was graded on other inputs than the batch. Put back the one it started on."
        )
    return upgrade_gold(gold, pack) if is_earlier(gold) else gold


def _reviews_of(pack: Pack, run: dict[str, Any] | None, probe: dict[str, Any] | None) -> dict[str, Any]:
    path = ROOT / "artifacts" / pack.id / "reviews.json"
    if not path.exists() or not run:
        return {"trials": {}}
    reviews = _read(path)
    name, run_id = _name(path), run["metadata"]["run_id"]
    if not isinstance(reviews, dict) or not isinstance(reviews.get("trials", {}), dict):
        raise Refused(f'{name} must be an object with "run_id", "fixes" and "trials".')
    _refuse_sample(path, reviews)
    if "what_to_fix" in reviews:
        raise Refused(f'{name}: "what_to_fix" is no longer read. Write the advice in "fixes".')
    if reviews.get("run_id") != run_id:
        raise Refused(f'{name} is not about the batch being published. Its "run_id" must be "{run_id}".')
    notes = reviews.get("trials", {})
    trials = {trial["trial_id"]: trial for one in (run, probe) if one for trial in one["trials"]}
    if unknown := sorted(notes.keys() - trials.keys()):
        raise Refused(f"{name} has notes on trials that do not exist: {', '.join(unknown)}")
    texts = [reviews.get("written_by", ""), *notes.values()]
    if not all(isinstance(text, str) for text in texts):
        raise Refused(f'{name}: "written_by" and every note in "trials" must be text.')
    if "fixes" in reviews:
        _check_fixes(pack, name, reviews["fixes"], trials)
    return _keep(
        reviews,
        _keys("written_by trials")
        | {"fixes": [_keys("config cause fix trials") | {"example": _keys("trial quote why")}]},
    )


def _check_fixes(pack: Pack, name: str, fixes: Any, trials: dict[str, dict[str, Any]]) -> None:
    if not isinstance(fixes, list) or not all(isinstance(entry, dict) for entry in fixes):
        raise Refused(f'{name}: "fixes" must be a list of objects.')
    with_skill = {way.id for way in pack.ways if way.skill}
    explained = set()
    for number, entry in enumerate(fixes, 1):
        where = f"{name}: fix {number}"
        for field in ("config", "cause", "fix"):
            if not _is_text(entry.get(field)):
                raise Refused(f'{where} needs "{field}" as text that is not empty.')
        config, cause, named = entry["config"], entry["cause"], entry.get("trials")
        if not isinstance(named, list) or not named or not all(map(_is_text, named)):
            raise Refused(f'{where} needs "trials" as a list of trial ids that is not empty.')
        if config not in with_skill:
            raise Refused(f'{where} is for "{config}", which is not a way of the pack that has a skill.')
        for trial_id in named:
            if trial_id not in trials:
                raise Refused(f"{where} names a trial that does not exist: {trial_id}")
            if trials[trial_id]["config"] != config:
                raise Refused(f"{where} is for {config} and names a trial of another way: {trial_id}")
            if trials[trial_id]["verdict"] not in (Verdict.FAIL, Verdict.HARD_FAIL):
                raise Refused(f"{where} names a trial that did not fail: {trial_id}")
            if (config, cause, trial_id) in explained:
                raise Refused(f"{where} lists a trial twice for the same cause: {trial_id}")
            explained.add((config, cause, trial_id))
        if "example" in entry:
            _check_example(where, entry["example"], named, trials)


def _check_example(where: str, example: Any, named: list[str], trials: dict[str, dict[str, Any]]) -> None:
    fields = ("trial", "quote", "why")
    if not isinstance(example, dict) or not all(_is_text(example.get(field)) for field in fields):
        raise Refused(f'{where} needs "trial", "quote" and "why" in its "example" as text that is not empty.')
    if example["trial"] not in named:
        raise Refused(f"{where} takes its example from a trial it does not name: {example['trial']}")
    if example["quote"] not in (trials[example["trial"]]["answer"] or ""):
        raise Refused(f"{where} quotes a sentence that is not in the answer of {example['trial']}.")


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())
