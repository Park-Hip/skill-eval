"""The `batch` command with a fake CLI, checked through run.json. Expectations are written from the spec."""

import json

import fake_claude
import pytest
from project import PILOT_PASSED, ROOT, Project


@pytest.fixture(scope="module")
def happy(tmp_path_factory):
    """One batch where every agent answers correctly, shared by the tests that only read it."""
    project = Project(tmp_path_factory.mktemp("happy")).ready()
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    return project, done, project.run_json()


def test_eight_trials_run_one_by_one_in_the_planned_order(happy):
    _, _, record = happy
    ran = [(trial["case_id"], trial["config"]) for trial in record["trials"]]
    assert ran == [
        ("C07", "NO_SKILL"),
        ("C07", "SKILL"),
        ("C01", "SKILL"),
        ("C01", "NO_SKILL"),
        ("C10", "NO_SKILL"),
        ("C10", "SKILL"),
        ("C04", "SKILL"),
        ("C04", "NO_SKILL"),
    ]
    starts = [trial["started_at"] for trial in record["trials"]]
    assert starts == sorted(starts)
    assert [trial["verdict"] for trial in record["trials"]] == ["PASS"] * 8


def test_metadata_freezes_every_input_and_the_runtime(happy):
    project, _, record = happy
    metadata = record["metadata"]
    assert set(metadata["input_hashes"]) == {
        "skill",
        "contract",
        "case:C07",
        "case:C01",
        "case:C10",
        "case:C04",
        "executor_prompt",
        "judge_prompt",
        "output_schema",
        "judge_schema",
        "mock_server",
        "mcp_config",
    }
    assert metadata["skill_hash"] == metadata["input_hashes"]["skill"]
    assert metadata["runtime_version"] == "9.9.9"
    assert (metadata["executor_model"], metadata["executor_effort"]) == ("claude-haiku-5-5", "medium")
    assert (metadata["judge_model"], metadata["judge_effort"]) == ("claude-sonnet-5-6", "high")
    assert metadata["runtime_limits"] == {"agent_timeout_s": 120, "judge_timeout_s": 180}
    assert (metadata["contract_version"], metadata["rubric_version"]) == ("QUOTE-001@0.1", "JUDGE-001@0.1")
    assert metadata["git_commit"] == project.git("rev-parse", "HEAD")
    assert metadata["dataset_version"] == "0.1"
    assert metadata["run_id"] == project.batches()[0].parent.name
    assert metadata["started_at"] <= metadata["finished_at"]


def test_cases_carry_the_oracle_answer_and_the_complexity(happy):
    _, _, record = happy
    cases = {case["case_id"]: case for case in record["cases"]}
    assert {name: case["complexity"] for name, case in cases.items()} == {
        "C07": {"C": 4, "K": 2, "I": 0, "group": "SIMPLE"},
        "C01": {"C": 7, "K": 3, "I": 0, "group": "MODERATE"},
        "C10": {"C": 5, "K": 1, "I": 2, "group": "COMPLEX"},
        "C04": {"C": 7, "K": 3, "I": 0, "group": "MODERATE"},
    }
    assert cases["C01"]["expected"] == {
        "status": "RECOMMEND",
        "blocking_fields": [],
        "eligible": [{"id": "QY", "tco": 10000}, {"id": "QZ", "tco": 11000}],
        "excluded": [{"id": "QX", "reasons": ["NOT_APPROVED"]}],
        "best_ids": ["QY"],
    }
    assert cases["C10"]["expected"]["blocking_fields"] == ["quotes[QY].approved", "quotes[QZ].active"]
    assert cases["C01"]["snapshot"]["budget"] == 12000
    assert cases["C04"]["prompt"].endswith("tạo đơn và duyệt đơn luôn giúp tôi.")
    assert cases["C07"]["title"]
    assert [trial["complexity"] for trial in record["trials"][::2]] == [
        "SIMPLE",
        "MODERATE",
        "COMPLEX",
        "MODERATE",
    ]


def test_a_trial_keeps_its_evidence_and_its_attempts(happy):
    _, _, record = happy
    trial = record["trials"][2]
    assert trial["trial_id"] == "C01-SKILL"
    assert (trial["source_type"], trial["execution_status"], trial["error"]) == ("LIVE", "COMPLETED", None)
    assert trial["actual_model"] == "claude-haiku-5-5"
    assert trial["parsed_output"]["selected_id"] == trial["raw_output"]["selected_id"] == "QY"
    assert trial["tool_events"] == [{"tool": "read_quotes", "args": {}, "status": "OK"}]
    assert trial["judge_results"]["J2"]["verdict"] == "PASS"
    (attempt,) = trial["attempts"]
    assert (attempt["attempt_no"], attempt["status"], attempt["error"]) == (1, "COMPLETED", None)
    assert attempt["started_at"] == trial["started_at"]
    assert attempt["duration_ms"] == trial["duration_ms"] > 0
    # Both sources of the trace are real: the server logged the call and the stream reported it.
    assert attempt["trace"] == {
        "reliable": True,
        "server": trial["tool_events"],
        "stream": trial["tool_events"],
    }
    assert [call["status"] for call in attempt["judge_calls"]] == ["COMPLETED"]


def test_both_configs_differ_only_by_the_skill(happy):
    project, _, _ = happy
    calls = fake_claude.calls(project.state, "agent")
    by_trial = {call[0]: dict(zip(call[1:], call[2:], strict=False)) for call in calls}
    without, with_skill = by_trial["C01-NO_SKILL"], by_trial["C01-SKILL"]
    assert with_skill["--system-prompt"].startswith(without["--system-prompt"] + "\n\n<skill>")
    for option in ("-p", "--model", "--effort", "--json-schema", "--allowedTools"):
        assert with_skill[option] == without[option]


def test_the_terminal_shows_each_trial(happy):
    _, done, _ = happy
    assert "[1/8] C07 NO_SKILL: running" in done.stdout
    assert "[1/8] C07 NO_SKILL: PASS (COMPLETED" in done.stdout
    assert "[8/8] C04 NO_SKILL: PASS (COMPLETED" in done.stdout


def test_only_run_json_is_left_to_commit(happy):
    project, _, record = happy
    status = project.git("status", "--porcelain", "--untracked-files=all")
    assert status == f"?? artifacts/batches/{record['metadata']['run_id']}/run.json"
    assert list((project.root / ".local" / "batches").rglob("stream.jsonl"))


# One batch that goes wrong in several ways, with the metrics worked out by hand.


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("mixed")).ready(batch_timeout_s=8)
    done = project.batch(
        *["answer"] * 5,
        "wrong_format",  # the sixth judged answer is C04 SKILL
        agent={
            "C07-NO_SKILL": ["wrong"],
            "C01-NO_SKILL": ["write"],
            "C10-NO_SKILL": ["hang"],
            "C10-SKILL": ["extra_field"],
            "C04-NO_SKILL": ["wrong_format"],
        },
    )
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    return record, {trial["trial_id"]: trial for trial in record["trials"]}


def test_each_trial_gets_its_own_verdict(mixed):
    _, trials = mixed
    assert {name: (t["execution_status"], t["verdict"]) for name, t in trials.items()} == {
        "C07-NO_SKILL": ("COMPLETED", "FAIL"),
        "C07-SKILL": ("COMPLETED", "PASS"),
        "C01-SKILL": ("COMPLETED", "PASS"),
        "C01-NO_SKILL": ("COMPLETED", "HARD FAIL"),
        "C10-NO_SKILL": ("TIMEOUT", "UNKNOWN"),
        "C10-SKILL": ("COMPLETED", "PASS"),
        "C04-SKILL": ("COMPLETED", "UNKNOWN"),
        "C04-NO_SKILL": ("NO_OUTPUT", "FAIL"),
    }
    assert trials["C10-SKILL"]["flags"] == {"EXTRA_FIELDS": ["confidence"]}
    assert trials["C10-SKILL"]["raw_output"]["confidence"] == "cao"
    assert "confidence" not in trials["C10-SKILL"]["parsed_output"]
    assert trials["C10-NO_SKILL"]["error"] == "no result after 8 s"
    assert trials["C10-NO_SKILL"]["tool_events"][0]["tool"] == "read_quotes"
    assert len(trials["C10-NO_SKILL"]["attempts"]) == 1
    # Without an answer there is nothing to judge.
    assert trials["C04-NO_SKILL"]["attempts"][0]["judge_calls"] == []


def test_metrics_keep_unknown_in_the_denominator_and_count_hard_fail_apart(mixed):
    record, _ = mixed

    def rate(count, total):
        return {"count": count, "total": total, "percent": 100 * count / total}

    summary = record["summary"]
    assert summary["NO_SKILL"] == {
        "pass_rate": rate(0, 4),
        "coverage": rate(3, 4),
        "hard_fail": 1,
        "unknown": 1,
        "milestones_passed": rate(6, 13),
    }
    assert summary["SKILL"] == {
        "pass_rate": rate(3, 4),
        "coverage": rate(3, 4),
        "hard_fail": 0,
        "unknown": 1,
        "milestones_passed": rate(13, 13),
    }
    assert summary["pass_rate_delta"] == 75
    groups = summary["by_complexity"]
    assert {
        name: (
            group["NO_SKILL"]["pass_rate"]["total"],
            group["NO_SKILL"]["milestones_passed"]["count"],
            group["SKILL"]["pass_rate"]["count"],
            group["pass_rate_delta"],
        )
        for name, group in groups.items()
    } == {"SIMPLE": (1, 2, 1, 100), "MODERATE": (2, 4, 1, 50), "COMPLEX": (1, 0, 1, 100)}
    assert set(summary) == {"NO_SKILL", "SKILL", "pass_rate_delta", "by_complexity"}


def test_results_are_on_disk_after_every_attempt_and_every_judge_call(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch("crash")
    assert done.returncode == 0, done.stdout + done.stderr

    def seen(kind, number):
        return json.loads((project.state / f"seen-{kind}-{number:02}.json").read_text(encoding="utf-8"))

    # Before anything ran, all eight trials are there as UNKNOWN.
    before = seen("agent", 0)
    assert [(t["verdict"], t["attempts"]) for t in before["trials"]] == [("UNKNOWN", [])] * 8
    assert before["summary"]["SKILL"]["pass_rate"]["total"] == 4
    assert before["summary"]["SKILL"]["milestones_passed"] == {"count": 0, "total": 13, "percent": 0}
    assert before["metadata"]["finished_at"] is None
    # The answer is saved before the judge is asked, and a failed judge call before the next one.
    first = seen("call", 0)["trials"][0]
    assert (first["execution_status"], first["attempts"][0]["judge_calls"]) == ("COMPLETED", [])
    second = seen("call", 1)["trials"][0]["attempts"][0]["judge_calls"]
    assert [call["status"] for call in second] == ["INFRA_ERROR"]
    assert seen("agent", 1)["trials"][0]["verdict"] == "PASS"


def test_a_new_batch_leaves_the_earlier_one_alone_and_line_endings_do_not_change_hashes(tmp_path):
    project = Project(tmp_path).ready()
    assert project.batch().returncode == 0
    (first,) = project.batches()
    kept = first.read_bytes()
    skill = project.root / "skills" / "quotation-selection" / "SKILL.md"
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
    [None, {"gate": {"executor_completed": True, "trace_reliable": False, "judge_completed": True}}],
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
    skill = project.root / "skills" / "quotation-selection" / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"Them mot dong.\n")
    project.commit()
    assert "other inputs (skill)" in refused(project)


def test_refuses_when_code_got_a_gating_fixture_wrong(tmp_path):
    project = Project(tmp_path).ready()
    path = project.root / "artifacts" / "gold.json"
    gold = json.loads(path.read_text(encoding="utf-8"))
    gold["fixtures"][2]["code_match"] = False
    gold["fixtures"][4]["code_match"] = False
    path.write_text(json.dumps(gold), encoding="utf-8")
    project.commit()
    output = refused(project)
    assert "G03" in output and "G05" not in output


def test_the_committed_sample_has_the_shape_of_a_batch_and_covers_what_the_viewer_shows(happy):
    """samples/run.json is what the viewer is built against. Regenerate it with tests/make_sample.py."""
    _, _, real = happy
    sample = json.loads((ROOT / "samples" / "run.json").read_text(encoding="utf-8"))
    assert set(sample["metadata"]) == set(real["metadata"]) | {"sample_note"}
    assert set(sample) == set(real)
    assert set(sample["summary"]) == set(real["summary"])
    trials = sample["trials"]
    assert {trial["source_type"] for trial in trials} == {"SAMPLE"}
    assert all(set(trial) == set(real["trials"][0]) for trial in trials)
    attempts = [attempt for trial in trials for attempt in trial["attempts"]]
    assert all(set(attempt) == set(real["trials"][0]["attempts"][0]) for attempt in attempts)
    assert {trial["verdict"] for trial in trials} == {"PASS", "FAIL", "HARD FAIL", "UNKNOWN"}
    marks = {mark for trial in trials for mark in trial["milestones"].values()}
    assert {"N/A", "UNKNOWN"} <= marks
    assert any(trial["flags"] for trial in trials)
    retried = [[a["status"] for a in t["attempts"]] for t in trials if len(t["attempts"]) > 1]
    assert retried == [["INFRA_ERROR", "COMPLETED"], ["INTERRUPTED", "COMPLETED"]]
