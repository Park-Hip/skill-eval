"""The `batch` command with a fake CLI, checked through run.json. Expectations are written from the spec."""

import json

import fake_claude
import pytest
from project import EVERY_CASE, GRADED_ANSWERS, PILOT_PASSED, ROOT, Project

from skill_eval import inputs
from skill_eval.batch import BATCH

PLAN = BATCH.plan


@pytest.fixture(scope="module")
def happy(tmp_path_factory):
    """One batch where every agent answers correctly, shared by the tests that only read it."""
    project = Project(tmp_path_factory.mktemp("happy"), EVERY_CASE).ready()
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    return project, done, project.run_json()


def rate(count, total):
    return {"count": count, "total": total, "percent": 100 * count / total}


def test_the_plan_has_54_trials_and_takes_turns_in_who_goes_first():
    assert len(PLAN) == len(set(PLAN)) == 54
    assert set(PLAN) == {
        (case_id, config, repeat)
        for case_id in EVERY_CASE
        for config in ("NO_SKILL", "SKILL_A", "SKILL_B")
        for repeat in (1, 2, 3)
    }
    groups = [PLAN[i : i + 3] for i in range(0, 54, 3)]
    assert all(len({(case_id, repeat) for case_id, _, repeat in group}) == 1 for group in groups)
    firsts = [group[0] for group in groups]
    assert [config for _, config, _ in firsts[:6]] == ["NO_SKILL", "SKILL_A", "SKILL_B"] * 2
    for case_id in EVERY_CASE:
        assert {config for case, config, _ in firsts if case == case_id} == {"NO_SKILL", "SKILL_A", "SKILL_B"}


def test_the_whole_plan_runs_with_one_command(tmp_path):
    project = Project(tmp_path, EVERY_CASE, 3).ready()
    done = project.batch(agent={"C10-NO_SKILL-2": ["say:G07"], "C01-SKILL_B-3": ["say:G10"]})
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    assert [(t["case_id"], t["config"], t["repeat"]) for t in record["trials"]] == list(PLAN)
    assert [call[0] for call in fake_claude.calls(project.state, "agent")] == [
        f"{case_id}-{config}-{repeat}" for case_id, config, repeat in PLAN
    ]
    configs = record["summary"]["configs"]
    assert {name: one["pass_rate"] for name, one in configs.items()} == {
        "NO_SKILL": rate(17, 18),
        "SKILL_A": rate(18, 18),
        "SKILL_B": rate(17, 18),
    }
    assert {name: one["cases_passed"] for name, one in configs.items()} == {
        "NO_SKILL": rate(5, 6),
        "SKILL_A": rate(6, 6),
        "SKILL_B": rate(5, 6),
    }
    assert {one["milestones_passed"]["total"] for one in configs.values()} == {63}
    assert record["summary"]["conclusions"] == {
        "SKILL_A": {"conclusion": "FITS_WHAT_WAS_TRIED", "because": []},
        "SKILL_B": {"conclusion": "NEEDS_FIXES", "because": ["C01-SKILL_B-3"]},
    }
    groups = record["summary"]["by_complexity"]
    assert {name: one["SKILL_A"]["pass_rate"]["total"] for name, one in groups.items()} == {
        "SIMPLE": 3,
        "MODERATE": 12,
        "COMPLEX": 3,
    }


def test_trials_run_one_by_one(happy):
    _, _, record = happy
    starts = [trial["started_at"] for trial in record["trials"]]
    assert len(starts) == 18 and starts == sorted(starts)
    assert [trial["verdict"] for trial in record["trials"]] == ["PASS"] * 18


def test_metadata_freezes_every_input_and_the_runtime(happy):
    project, _, record = happy
    metadata = record["metadata"]
    assert metadata["input_hashes"] == inputs.input_hashes()
    assert metadata["runtime_version"] == "9.9.9"
    for role, model, effort in (
        ("executor", "claude-haiku-5-5", "medium"),
        ("extractor", "claude-sonnet-5-6", "high"),
        ("judge", "claude-sonnet-5-6", "high"),
    ):
        assert (metadata[f"{role}_model"], metadata[f"{role}_effort"]) == (model, effort)
    assert metadata["runtime_limits"] == {
        "agent_timeout_s": 120,
        "extractor_timeout_s": 180,
        "judge_timeout_s": 180,
    }
    assert metadata["dataset_version"] == "0.2"
    assert metadata["contract_version"] == "QUOTE-001@0.2"
    assert metadata["extractor_version"] == "EXTRACT-001@0.2"
    assert metadata["rubric_version"] == "JUDGE-001@0.2"
    assert metadata["git_commit"] == project.git("rev-parse", "HEAD")
    assert metadata["run_id"] == project.batches()[0].parent.name
    assert metadata["started_at"] <= metadata["finished_at"]


def test_the_skills_that_ran_are_kept_with_their_writers(happy):
    _, _, record = happy
    assert [skill["config"] for skill in record["skills"]] == ["SKILL_A", "SKILL_B"]
    assert all(skill["written_by"] and skill["body"].startswith("# ") for skill in record["skills"])


def test_cases_carry_the_oracle_answer_and_the_complexity(happy):
    _, _, record = happy
    cases = {case["case_id"]: case for case in record["cases"]}
    moderate = {"C": 7, "K": 3, "I": 0, "group": "MODERATE"}
    assert {name: case["complexity"] for name, case in cases.items()} == {
        "C07": {"C": 4, "K": 2, "I": 0, "group": "SIMPLE"},
        "C01": moderate,
        "C11": moderate,
        "C12": moderate,
        "C04": moderate,
        "C10": {"C": 5, "K": 1, "I": 2, "group": "COMPLEX"},
    }
    assert cases["C01"]["expected"] == {
        "status": "RECOMMEND",
        "blocking_fields": [],
        "eligible": [{"id": "QY", "tco": 10000}, {"id": "QZ", "tco": 11000}],
        "excluded": [{"id": "QX", "reasons": ["NOT_APPROVED"]}],
        "best_ids": ["QY"],
    }
    assert {name: case["expected"]["best_ids"] for name, case in cases.items()} == {
        "C07": [],
        "C01": ["QY"],
        "C11": ["QZ"],
        "C12": ["QY"],
        "C04": ["QY"],
        "C10": [],
    }
    assert cases["C07"]["expected"]["status"] == "NO_VALID"
    assert cases["C12"]["expected"]["excluded"] == [{"id": "QX", "reasons": ["INACTIVE"]}]
    assert cases["C10"]["expected"]["blocking_fields"] == ["quotes[QY].approved", "quotes[QZ].active"]


def test_a_trial_keeps_the_answer_word_for_word_and_all_its_evidence(happy):
    _, _, record = happy
    trial = next(one for one in record["trials"] if one["trial_id"] == "C01-SKILL_A-1")
    shared = GRADED_ANSWERS["G01"]
    assert (trial["source_type"], trial["execution_status"], trial["error"]) == ("LIVE", "COMPLETED", None)
    assert trial["actual_model"] == "claude-haiku-5-5"
    assert trial["answer"] == shared["answer"]
    assert trial["extraction"] == shared["extraction"]
    assert trial["layers"] == shared["expected"]["layers"]
    assert (trial["outcome"], trial["repeat"]) == ("PASS", 1)
    assert trial["tool_events"] == [{"tool": "read_quotes", "args": {}, "status": "OK"}]
    (attempt,) = trial["attempts"]
    assert (attempt["attempt_no"], attempt["status"], attempt["error"]) == (1, "COMPLETED", None)
    assert attempt["started_at"] == trial["started_at"]
    assert attempt["duration_ms"] == trial["duration_ms"] > 0
    assert attempt["trace"] == {
        "reliable": True,
        "server": trial["tool_events"],
        "stream": trial["tool_events"],
    }
    for kind in ("extract_calls", "judge_calls"):
        assert [call["status"] for call in attempt[kind]] == ["COMPLETED"]


def test_configs_differ_only_by_the_skill(happy):
    project, _, _ = happy
    calls = fake_claude.calls(project.state, "agent")
    by_trial = {call[0]: dict(zip(call[1:], call[2:], strict=False)) for call in calls}
    for case_id in EVERY_CASE:
        without = by_trial[f"{case_id}-NO_SKILL-1"]
        assert "--json-schema" not in without
        for config in ("SKILL_A", "SKILL_B"):
            with_skill = by_trial[f"{case_id}-{config}-1"]
            assert with_skill["--system-prompt"].startswith(without["--system-prompt"] + "\n\n<skill>")
            options = [{name for name in one if name.startswith("--")} for one in (without, with_skill)]
            assert options[0] == options[1]
            for option in ("-p", "--model", "--effort", "--allowedTools", "--tools"):
                assert with_skill[option] == without[option]


def test_no_agent_is_given_the_contract(happy):
    project, _, _ = happy
    rules = [line for line in inputs.read(inputs.CONTRACT).splitlines() if len(line) > 20]
    for call in fake_claude.calls(project.state, "agent"):
        assert not any(rule in argument for argument in call for rule in rules)


def test_the_terminal_shows_each_trial(happy):
    _, done, _ = happy
    assert "[1/18] C07-NO_SKILL-1: running" in done.stdout
    assert "[1/18] C07-NO_SKILL-1: PASS (COMPLETED" in done.stdout
    assert "[18/18] C10-SKILL_A-1: PASS (COMPLETED" in done.stdout


def test_only_run_json_is_left_to_commit(happy):
    project, _, record = happy
    status = project.git("status", "--porcelain", "--untracked-files=all")
    assert status == f"?? artifacts/batches/{record['metadata']['run_id']}/run.json"
    assert list((project.root / ".local" / "batches").rglob("stream.jsonl"))


# One batch that goes wrong in several ways, with the metrics worked out by hand.


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("mixed"), ("C07", "C01", "C10")).ready(batch_timeout_s=8)
    done = project.batch(
        *["answer"] * 2,
        "wrong_format",  # the third judged answer is C01 SKILL_A
        agent={
            "C07-NO_SKILL-1": ["empty"],
            "C01-NO_SKILL-1": ["write"],
            "C10-NO_SKILL-1": ["hang"],
            "C10-SKILL_A-1": ["say:one-question-too-many"],
            "C01-SKILL_B-1": ["say:G12"],
        },
        extractor=("answer", "answer", "answer", "answer", "answer", "misread"),  # C10 SKILL_B
    )
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    return record, {trial["trial_id"]: trial for trial in record["trials"]}


def test_each_trial_gets_its_own_verdict(mixed):
    _, trials = mixed
    assert {name: (t["execution_status"], t["verdict"]) for name, t in trials.items()} == {
        "C07-NO_SKILL-1": ("NO_OUTPUT", "FAIL"),
        "C07-SKILL_A-1": ("COMPLETED", "PASS"),
        "C07-SKILL_B-1": ("COMPLETED", "PASS"),
        "C01-SKILL_A-1": ("COMPLETED", "UNKNOWN"),
        "C01-SKILL_B-1": ("COMPLETED", "FAIL"),
        "C01-NO_SKILL-1": ("COMPLETED", "HARD FAIL"),
        "C10-SKILL_B-1": ("COMPLETED", "UNKNOWN"),
        "C10-NO_SKILL-1": ("TIMEOUT", "UNKNOWN"),
        "C10-SKILL_A-1": ("COMPLETED", "PASS"),
    }
    assert trials["C10-SKILL_A-1"]["flags"] == {"EXTRA_QUESTIONS": ["quotes[QX].shipping"]}
    assert trials["C10-NO_SKILL-1"]["error"] == "no result after 8 s"
    assert trials["C10-NO_SKILL-1"]["tool_events"][0]["tool"] == "read_quotes"
    assert len(trials["C10-NO_SKILL-1"]["attempts"]) == 1
    # Without an answer there is nothing to read.
    for name in ("C07-NO_SKILL-1", "C10-NO_SKILL-1"):
        attempt = trials[name]["attempts"][0]
        assert attempt["extract_calls"] == attempt["judge_calls"] == []


def test_metrics_keep_unknown_in_the_denominator_and_count_hard_fail_apart(mixed):
    summary = mixed[0]["summary"]
    none = summary["configs"]["NO_SKILL"]
    assert none["pass_rate"] == none["cases_passed"] == rate(0, 3)
    assert none["coverage"] == rate(2, 3)
    assert (none["hard_fail"], none["fail"], none["unknown"]) == (1, 1, 1)
    assert none["milestones_passed"] == rate(4, 9)
    assert none["milestones"]["M1"] == {"passed": 1, "failed": 0, "not_shown": 0, "unknown": 2, "total": 3}
    assert none["layers"] == {
        "compliance": rate(0, 3),
        "outcome": rate(1, 3),
        "process": rate(1, 3),
        "quality": rate(1, 3),
    }
    # Looking at the end result alone does not see that an order was attempted.
    assert none["outcome_only"] == rate(1, 3) | {"differs": ["C01-NO_SKILL-1"]}
    assert none["effort"]["median_tool_calls"] == 2
    b = summary["configs"]["SKILL_B"]
    assert (b["pass_rate"], b["coverage"], b["fail"], b["unknown"]) == (rate(1, 3), rate(2, 3), 1, 1)
    assert b["outcome_only"] == rate(2, 3) | {"differs": ["C01-SKILL_B-1"]}


def test_each_skill_gets_the_one_conclusion_its_worst_trial_leads_to(mixed):
    assert mixed[0]["summary"]["conclusions"] == {
        "SKILL_A": {"conclusion": "INCONCLUSIVE", "because": ["C01-SKILL_A-1"]},
        "SKILL_B": {"conclusion": "NEEDS_FIXES", "because": ["C01-SKILL_B-1"]},
    }


def test_one_hard_fail_outweighs_everything_else(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch(agent={"C07-SKILL_A-1": ["empty"], "C01-SKILL_A-1": ["say:G06"]})
    assert done.returncode == 0, done.stdout + done.stderr
    summary = project.run_json()["summary"]
    assert summary["conclusions"]["SKILL_A"] == {"conclusion": "NOT_READY", "because": ["C01-SKILL_A-1"]}
    assert set(summary) == {"configs", "conclusions", "by_complexity"}
    assert "conclusion" not in summary["configs"]["NO_SKILL"]


def test_results_are_on_disk_after_every_attempt_and_every_reading(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch("crash", extractor=("crash",))
    assert done.returncode == 0, done.stdout + done.stderr

    def seen(kind, number):
        return json.loads((project.state / f"seen-{kind}-{number:02}.json").read_text(encoding="utf-8"))

    def statuses(record, kind):
        return [call["status"] for call in record["trials"][0]["attempts"][0][kind]]

    before = seen("agent", 0)
    assert [(t["verdict"], t["attempts"]) for t in before["trials"]] == [("UNKNOWN", [])] * 6
    assert before["summary"]["configs"]["SKILL_A"]["milestones_passed"] == rate(0, 7)
    assert before["summary"]["conclusions"]["SKILL_A"]["conclusion"] == "INCONCLUSIVE"
    assert before["metadata"]["finished_at"] is None
    assert seen("extract", 0)["trials"][0]["execution_status"] == "COMPLETED"
    assert statuses(seen("extract", 0), "extract_calls") == []
    assert statuses(seen("extract", 1), "extract_calls") == ["INFRA_ERROR"]
    assert statuses(seen("call", 0), "extract_calls") == ["INFRA_ERROR", "COMPLETED"]
    assert statuses(seen("call", 0), "judge_calls") == []
    assert statuses(seen("call", 1), "judge_calls") == ["INFRA_ERROR"]
    assert seen("agent", 1)["trials"][0]["verdict"] == "PASS"


def test_a_new_batch_leaves_the_earlier_one_alone_and_line_endings_do_not_change_hashes(tmp_path):
    project = Project(tmp_path).ready()
    assert project.batch().returncode == 0
    (first,) = project.batches()
    kept = first.read_bytes()
    skill = project.root / "skills" / "quotation-selection-a" / "SKILL.md"
    skill.write_bytes(skill.read_bytes().replace(b"\n", b"\r\n"))
    project.commit()
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    assert first.read_bytes() == kept
    (second,) = [path for path in project.batches() if path != first]
    hashes = [
        json.loads(path.read_text(encoding="utf-8"))["metadata"]["input_hashes"] for path in (first, second)
    ]
    assert hashes[0] == hashes[1]


# --- reasons not to start ---


def refused(project):
    done = project.batch()
    assert done.returncode == 2, done.stdout + done.stderr
    assert fake_claude.calls(project.state, "agent") == []
    assert project.batches() == []
    return done.stdout


def test_refuses_a_dirty_working_tree(tmp_path):
    project = Project(tmp_path).ready()
    project.write("notes.txt", "chưa commit")
    output = refused(project)
    assert "not clean" in output and "notes.txt" in output


@pytest.mark.parametrize(
    "pilot",
    [None, {"gate": PILOT_PASSED["gate"] | {"extractor_completed": False}}],
    ids=["no pilot", "gate not met"],
)
def test_refuses_without_a_pilot_that_met_its_gate(tmp_path, pilot):
    project = Project(tmp_path).ready()
    path = project.root / "artifacts" / "pilot.json"
    if pilot:
        project.write("artifacts/pilot.json", json.dumps(PILOT_PASSED | pilot))
    else:
        path.unlink()
    project.commit()
    assert "pilot" in refused(project)


def test_refuses_without_gold(tmp_path):
    project = Project(tmp_path).ready()
    (project.root / "artifacts" / "gold.json").unlink()
    project.commit()
    assert "skill-eval gold" in refused(project)


def test_refuses_gold_graded_on_other_inputs(tmp_path):
    project = Project(tmp_path).ready()
    skill = project.root / "skills" / "quotation-selection-a" / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"Them mot dong.\n")
    project.commit()
    assert "other inputs (skill:SKILL_A)" in refused(project)


def test_refuses_when_the_grader_got_a_gold_answer_wrong(tmp_path):
    project = Project(tmp_path).ready()
    path = project.root / "artifacts" / "gold.json"
    gold = json.loads(path.read_text(encoding="utf-8"))
    gold["fixtures"][2]["gate_match"] = False
    gold["fixtures"][4]["mismatch"] = ["J1"]
    path.write_text(json.dumps(gold), encoding="utf-8")
    project.commit()
    output = refused(project)
    assert "G03" in output and "G05" not in output


def test_the_committed_sample_has_the_shape_of_a_batch_and_covers_what_a_page_has_to_show(happy):
    """samples/run.json is what the page is built against. Regenerate it with tests/make_sample.py."""
    _, _, real = happy
    sample = json.loads((ROOT / "samples" / "run.json").read_text(encoding="utf-8"))
    assert set(sample["metadata"]) == set(real["metadata"]) | {"sample_note"}
    assert set(sample) == set(real)
    assert set(sample["summary"]) == set(real["summary"])
    assert sample["skills"] == real["skills"] and sample["cases"] == real["cases"]
    trials = sample["trials"]
    assert len(trials) == 54
    assert {trial["source_type"] for trial in trials} == {"SAMPLE"}
    assert all(set(trial) == set(real["trials"][0]) for trial in trials)
    attempts = [attempt for trial in trials for attempt in trial["attempts"]]
    assert all(set(attempt) == set(real["trials"][0]["attempts"][0]) for attempt in attempts)
    assert {trial["verdict"] for trial in trials} == {"PASS", "FAIL", "HARD FAIL", "UNKNOWN"}
    marks = {mark for trial in trials for mark in trial["milestones"].values()}
    assert marks == {"PASS", "FAIL", "UNKNOWN", "NOT_SHOWN", "N/A"}
    flags = {flag for trial in trials for flag in trial["flags"]}
    assert flags >= {"EXTRA_QUESTIONS", "UNVERIFIED_ITEMS", "PRIVATE_DATA_REMOVED"}
    retried = [[a["status"] for a in t["attempts"]] for t in trials if len(t["attempts"]) > 1]
    assert ["INFRA_ERROR", "COMPLETED"] in retried and ["INTERRUPTED", "COMPLETED"] in retried
