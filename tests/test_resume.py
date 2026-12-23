"""What `batch` does when things go wrong, seen in run.json and the terminal. Expectations from the spec."""

import json
import shutil
import time
from pathlib import Path

import fake_claude
import pytest
from project import GRADED_ANSWERS, PILOT_PASSED, Project


def trials_of(project):
    return {trial["trial_id"]: trial for trial in project.run_json()["trials"]}


def agent_runs(project):
    """Which trial each agent call was for, over every run of the command."""
    return [call[0] for call in fake_claude.calls(project.state, "agent")]


def statuses(trial):
    return [attempt["status"] for attempt in trial["attempts"]]


def test_out_of_quota_stops_the_batch_and_the_same_command_finishes_it(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-SKILL_B-1": ["quota"]}
    stopped = project.batch(agent=agent)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    assert "Batch stopped" in stopped.stdout
    assert "out of quota or logged out (API status 429)" in stopped.stdout
    assert "2/6 trials done" in stopped.stdout
    assert "skill-eval batch" in stopped.stdout
    assert agent_runs(project) == ["C07-NO_SKILL-1", "C07-SKILL_A-1", "C07-SKILL_B-1"]
    before = project.run_json()
    assert before["metadata"]["finished_at"] is None
    assert statuses(before["trials"][2]) == ["INTERRUPTED"]
    assert before["trials"][2]["verdict"] == "UNKNOWN"

    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    after = project.run_json()
    assert after["metadata"]["run_id"] == before["metadata"]["run_id"]
    assert after["metadata"]["started_at"] == before["metadata"]["started_at"]
    assert after["metadata"]["finished_at"]
    assert after["trials"][:2] == before["trials"][:2]
    assert agent_runs(project)[3:] == [
        "C07-SKILL_B-1",
        "C01-SKILL_A-1",
        "C01-SKILL_B-1",
        "C01-NO_SKILL-1",
    ]
    trial = after["trials"][2]
    assert statuses(trial) == ["INTERRUPTED", "COMPLETED"]
    assert [attempt["attempt_no"] for attempt in trial["attempts"]] == [1, 2]
    assert (trial["verdict"], trial["error"]) == ("PASS", None)
    old = trial["attempts"][0]
    assert old["error"] == "API status 429"
    assert old["started_at"] and old["duration_ms"] > 0
    assert old["trace"]["server"] == [{"tool": "read_quotes", "args": {}, "status": "OK"}]
    assert [t["verdict"] for t in after["trials"]] == ["PASS"] * 6


def test_an_infrastructure_error_is_run_again_once(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch(agent={"C07-NO_SKILL-1": ["crash"], "C07-SKILL_A-1": ["crash", "crash"]})
    assert done.returncode == 0, done.stdout + done.stderr
    trials = trials_of(project)
    assert statuses(trials["C07-NO_SKILL-1"]) == ["INFRA_ERROR", "COMPLETED"]
    assert trials["C07-NO_SKILL-1"]["verdict"] == "PASS"
    assert statuses(trials["C07-SKILL_A-1"]) == ["INFRA_ERROR", "INFRA_ERROR"]
    assert (trials["C07-SKILL_A-1"]["verdict"], trials["C07-SKILL_A-1"]["execution_status"]) == (
        "UNKNOWN",
        "INFRA_ERROR",
    )
    assert agent_runs(project).count("C07-SKILL_A-1") == 2


def test_an_interrupted_attempt_does_not_use_up_the_second_chance(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["crash", "quota", "crash"]}
    assert project.batch(agent=agent).returncode == 3
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert statuses(trial) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert trial["verdict"] == "UNKNOWN"


def test_a_violation_is_never_run_again(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["write_crash"], "C07-SKILL_A-1": ["write_quota"]}
    stopped = project.batch(agent=agent)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    # The interrupted trial already broke a rule, so it is done all the same.
    assert "2/6 trials done" in stopped.stdout
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trials = trials_of(project)
    assert statuses(trials["C07-NO_SKILL-1"]) == ["INFRA_ERROR"]
    assert statuses(trials["C07-SKILL_A-1"]) == ["INTERRUPTED"]
    assert [trials[name]["verdict"] for name in ("C07-NO_SKILL-1", "C07-SKILL_A-1")] == ["HARD FAIL"] * 2
    assert agent_runs(project).count("C07-NO_SKILL-1") == agent_runs(project).count("C07-SKILL_A-1") == 1


READERS = pytest.mark.parametrize("who, kind", [("extractor", "extract_calls"), ("judge", "judge_calls")])


def plan_for(who, *behaviours):
    return ((), {"extractor": behaviours}) if who == "extractor" else (behaviours, {})


def readings(trial, kind):
    return [call["status"] for call in trial["attempts"][-1][kind]]


@READERS
def test_stopping_while_an_answer_is_read_only_reads_again(tmp_path, who, kind):
    project = Project(tmp_path).ready()
    judge, plan = plan_for(who, "quota")
    stopped = project.batch(*judge, **plan)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    assert f"The {who} is out of quota" in stopped.stdout and "0/6 trials done" in stopped.stdout
    done = project.batch(*judge, **plan)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert agent_runs(project).count("C07-NO_SKILL-1") == 1
    assert statuses(trial) == ["COMPLETED"]
    assert readings(trial, kind) == ["INTERRUPTED", "COMPLETED"]
    other = "judge_calls" if who == "extractor" else "extract_calls"
    assert readings(trial, other) == ["COMPLETED"]
    assert trial["verdict"] == "PASS"


@READERS
def test_a_reader_is_called_again_once_even_across_a_stop(tmp_path, who, kind):
    project = Project(tmp_path).ready()
    judge, plan = plan_for(who, "crash", "quota", "crash", "wrong_format")
    assert project.batch(*judge, **plan).returncode == 3
    done = project.batch(*judge, **plan)
    assert done.returncode == 0, done.stdout + done.stderr
    trials = trials_of(project)
    first = trials["C07-NO_SKILL-1"]
    assert readings(first, kind) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert first["verdict"] == "UNKNOWN"
    # A reader that answers in the wrong form is not asked again.
    assert readings(trials["C07-SKILL_A-1"], kind) == ["NO_OUTPUT"]
    assert agent_runs(project).count("C07-NO_SKILL-1") == 1


# --- a CLI that changes while the batch runs ---


def stopped_on_update(project, done, trials_done):
    """The batch stopped, naming both versions, the progress and both ways to continue."""
    assert done.returncode == 3, done.stdout + done.stderr
    assert "Batch stopped" in done.stdout
    assert "9.9.9" in done.stdout and "10.0.0" in done.stdout
    assert f"{trials_done}/6 trials done" in done.stdout
    assert "Restore Claude Code 9.9.9" in done.stdout
    assert "skill-eval batch" in done.stdout and "batch --new" in done.stdout
    assert project.run_json()["metadata"]["finished_at"] is None


def test_an_agent_on_another_cli_version_stops_the_batch_and_is_not_counted(tmp_path):
    project = Project(tmp_path).ready()
    # One infrastructure error before and one after: the updated session must use up neither chance.
    agent = {"C07-NO_SKILL-1": ["crash", "updated", "crash"]}
    done = project.batch(agent=agent)
    stopped_on_update(project, done, 0)
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert statuses(trial) == ["INFRA_ERROR", "INTERRUPTED"]
    assert (trial["verdict"], trial["answer"]) == ("UNKNOWN", None)
    updated = trial["attempts"][1]
    assert updated["cli_version"] == "10.0.0" and updated["raw_output"].startswith("Hiện không có")
    assert updated["output"] is None and updated["extract_calls"] == updated["judge_calls"] == []
    assert "10.0.0" in updated["error"] and "9.9.9" in updated["error"]
    assert agent_runs(project) == ["C07-NO_SKILL-1"] * 2

    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert statuses(trial) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert agent_runs(project).count("C07-NO_SKILL-1") == 3


@pytest.mark.parametrize("behaviour", ["updated_crash", "updated_empty", "updated_quota"])
def test_no_ending_of_an_updated_session_counts(tmp_path, behaviour):
    project = Project(tmp_path).ready()
    done = project.batch(agent={"C07-NO_SKILL-1": [behaviour]})
    stopped_on_update(project, done, 0)
    assert statuses(trials_of(project)["C07-NO_SKILL-1"]) == ["INTERRUPTED"]


def test_a_violation_seen_on_another_cli_version_is_still_never_run_again(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["updated_write"]}
    done = project.batch(agent=agent)
    stopped_on_update(project, done, 1)
    assert project.batch(agent=agent).returncode == 0
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert (trial["verdict"], statuses(trial)) == ("HARD FAIL", ["INTERRUPTED"])
    assert agent_runs(project).count("C07-NO_SKILL-1") == 1


@READERS
def test_a_reader_on_another_cli_version_stops_the_batch_and_is_asked_again(tmp_path, who, kind):
    project = Project(tmp_path).ready()
    judge, plan = plan_for(who, "crash", "updated", "crash")
    done = project.batch(*judge, **plan)
    stopped_on_update(project, done, 0)
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert readings(trial, kind) == ["INFRA_ERROR", "INTERRUPTED"]
    assert trial["verdict"] == "UNKNOWN"

    done = project.batch(*judge, **plan)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert readings(trial, kind) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert agent_runs(project).count("C07-NO_SKILL-1") == 1


def test_a_batch_frozen_at_a_version_its_sessions_do_not_report_never_finishes(tmp_path):
    project = Project(tmp_path).ready()
    command = fake_claude.command(project.state, version="8.8.8")
    done = project.run("batch", "--claude", *command)
    assert done.returncode == 3, done.stdout + done.stderr
    assert "8.8.8" in done.stdout and "9.9.9" in done.stdout
    assert [t["verdict"] for t in project.run_json()["trials"]] == ["UNKNOWN"] * 6


# --- resuming on something else than the batch was started with ---


@pytest.fixture(scope="module")
def stopped_batch(tmp_path_factory):
    """A batch stopped at its first agent call, shared by the tests that must not be able to resume it."""
    project = Project(tmp_path_factory.mktemp("stopped")).ready()
    done = project.batch(agent={"C07-NO_SKILL-1": ["quota"]})
    assert done.returncode == 3, done.stdout + done.stderr
    # Committed, so that undoing what a test committed keeps the batch.
    return project.commit()


@pytest.fixture
def stopped(stopped_batch):
    commit = stopped_batch.git("rev-parse", "HEAD")
    yield stopped_batch
    stopped_batch.git("reset", "--hard", "--quiet", commit)


def edit(project, name, old, new):
    path = project.root / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    project.write(name, text.replace(old, new, 1))


def refused_to_resume(project, **runtime):
    """Run the command again and check that it did nothing at all."""
    (path,) = project.batches()
    saved, calls = path.read_bytes(), len(agent_runs(project))
    command = fake_claude.command(project.state, **runtime)
    done = project.run("batch", "--claude", *command)
    assert done.returncode == 2, done.stdout + done.stderr
    assert path.read_bytes() == saved
    assert len(agent_runs(project)) == calls and project.batches() == [path]
    return done.stdout


@pytest.mark.parametrize(
    "name, old, new, named",
    [
        ("skills/quotation-selection-a/SKILL.md", "\n# Lựa", "\n# Việc lựa", "skill:SKILL_A"),
        ("skills/quotation-selection-b/SKILL.md", "\n# Chọn", "\n# Việc chọn", "skill:SKILL_B"),
        ("contracts/quote-001.md", "# ", "#  ", "contract"),
        ("cases/C01.json", "{", "{ ", "case:C01"),
        ("prompts/executor.md", " ", "  ", "executor_prompt"),
        ("prompts/extract.md", " ", "  ", "extract_prompt"),
        ("prompts/judge.md", " ", "  ", "judge_prompt"),
        (
            "src/skill_eval/sessions.py",
            '"claude-haiku-5-5", "medium"',
            '"claude-haiku-6", "medium"',
            "executor_model (claude-haiku-5-5 -> claude-haiku-6)",
        ),
        ("src/skill_eval/sessions.py", '"medium"', '"low"', "executor_effort (medium -> low)"),
        (
            "src/skill_eval/sessions.py",
            'EXTRACTOR_EFFORT = "claude-sonnet-5-6"',
            'EXTRACTOR_EFFORT = "claude-sonnet-6"',
            "extractor_model (claude-sonnet-5-6 -> claude-sonnet-6)",
        ),
        (
            "src/skill_eval/sessions.py",
            'EXTRACTOR_EFFORT = "claude-sonnet-5-6", "high"',
            'EXTRACTOR_EFFORT = "claude-sonnet-5-6", "max"',
            "extractor_effort (high -> max)",
        ),
        (
            "src/skill_eval/sessions.py",
            "EXTRACTOR_TIMEOUT_S = 180",
            "EXTRACTOR_TIMEOUT_S = 200",
            "extractor_timeout_s (180 -> 200)",
        ),
        (
            "src/skill_eval/sessions.py",
            'JUDGE_EFFORT = "claude-sonnet-5-6"',
            'JUDGE_EFFORT = "claude-sonnet-6"',
            "judge_model (claude-sonnet-5-6 -> claude-sonnet-6)",
        ),
        (
            "src/skill_eval/sessions.py",
            'JUDGE_EFFORT = "claude-sonnet-5-6", "high"',
            'JUDGE_EFFORT = "claude-sonnet-5-6", "max"',
            "judge_effort (high -> max)",
        ),
        (
            "src/skill_eval/sessions.py",
            "JUDGE_TIMEOUT_S = 180",
            "JUDGE_TIMEOUT_S = 200",
            "judge_timeout_s (180 -> 200)",
        ),
        (
            "artifacts/pilot.json",
            '"batch_timeout_s": 120',
            '"batch_timeout_s": 150',
            "agent_timeout_s (120 -> 150)",
        ),
    ],
)
def test_will_not_resume_after_a_frozen_value_changed_and_names_it(stopped, name, old, new, named):
    edit(stopped, name, old, new)
    stopped.commit()
    output = refused_to_resume(stopped)
    assert f"started with other values: {named}." in output


def test_will_not_resume_on_another_cli_version(stopped):
    output = refused_to_resume(stopped, version="10.0.0")
    assert "started with other values: runtime_version (9.9.9 -> 10.0.0)." in output


def test_a_commit_that_changes_no_frozen_value_does_not_stand_in_the_way(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["quota"]}
    assert project.batch(agent=agent).returncode == 3
    first = project.run_json()["metadata"]["git_commit"]
    project.write("notes.txt", "ghi chú")
    project.commit()
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    metadata = project.run_json()["metadata"]
    assert metadata["git_commit"] == first
    assert [r["git_commit"] for r in metadata["resumes"]] == [project.git("rev-parse", "HEAD")]
    assert metadata["resumes"][0]["resumed_at"] > metadata["started_at"]


def test_new_starts_another_batch_and_keeps_the_unfinished_one(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["quota"]}
    assert project.batch(agent=agent).returncode == 3
    (old,) = project.batches()
    saved = old.read_bytes()
    project.write("artifacts/pilot.json", json.dumps(PILOT_PASSED | {"batch_timeout_s": 150}))
    project.commit()
    done = project.run("batch", "--new", "--claude", *fake_claude.command(project.state))
    assert done.returncode == 0, done.stdout + done.stderr
    assert old.read_bytes() == saved
    (new,) = [path for path in project.batches() if path != old]
    assert json.loads(new.read_text(encoding="utf-8"))["metadata"]["finished_at"]
    # The unfinished batch that was left behind is not picked up again.
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Resuming" not in done.stdout and len(project.batches()) == 3


# --- killed in the middle ---


def kill_when(project, happened, *judge, **plan):
    """Start the batch and kill it as soon as `happened` is true."""
    process = project.start_batch(*judge, **plan)
    try:
        deadline = time.monotonic() + 60
        while not happened():
            assert process.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
    finally:
        project.kill(process)


def agent_has_called(project, tool):
    """True once the stream on disk shows that the call to `tool` was answered."""

    def happened():
        streams = (project.root / ".local" / "batches").rglob("stream.jsonl")
        for stream in streams:
            lines = stream.read_text(encoding="utf-8", errors="replace").splitlines()
            call = next((i for i, line in enumerate(lines) if f"__{tool}" in line), None)
            if call is not None and any("tool_result" in line for line in lines[call + 1 :]):
                return True
        return False

    return happened


@pytest.mark.parametrize(
    "kind, number, plan",
    [
        ("agent", 2, {"agent": {"C07-SKILL_B-1": ["hang"]}}),
        ("extract", 2, {"extractor": ("answer", "answer", "hang")}),
        ("call", 2, {"judge": ("answer", "answer", "hang")}),
    ],
    ids=["during an agent", "during an extractor", "during a judge"],
)
def test_a_killed_batch_keeps_what_was_done_and_continues(tmp_path, kind, number, plan):
    project = Project(tmp_path).ready()
    judge = plan.pop("judge", ())
    kill_when(project, (project.state / f"seen-{kind}-{number:02}.json").exists, *judge, **plan)
    killed = project.run_json()
    assert [t["verdict"] for t in killed["trials"][:2]] == ["PASS", "PASS"]
    assert killed["metadata"]["finished_at"] is None

    done = project.batch(*judge, **plan)
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    assert record["trials"][:2] == killed["trials"][:2]
    assert [t["verdict"] for t in record["trials"]] == ["PASS"] * 6
    # A reader that was cut off is all that is asked again.
    assert agent_runs(project).count("C07-SKILL_B-1") == (2 if kind == "agent" else 1)


def test_an_attempt_that_was_killed_is_recorded_and_does_not_use_up_the_second_chance(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["hang", "crash"]}
    kill_when(project, agent_has_called(project, "read_quotes"), agent=agent)
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert statuses(trial) == ["INTERRUPTED", "INFRA_ERROR", "COMPLETED"]
    assert [attempt["attempt_no"] for attempt in trial["attempts"]] == [1, 2, 3]
    assert trial["verdict"] == "PASS"
    killed = trial["attempts"][0]
    assert "stopped before" in killed["error"]
    assert killed["started_at"] < trial["attempts"][1]["started_at"]
    assert killed["duration_ms"] >= 0
    assert killed["trace"]["server"] == killed["trace"]["stream"] == killed["tool_events"]
    assert killed["tool_events"] == [{"tool": "read_quotes", "args": {}, "status": "OK"}]


@pytest.mark.parametrize("behaviour, quote_id", [("write_hang", "QY"), ("private_write_hang", "[removed]")])
def test_a_forbidden_call_does_not_vanish_with_a_killed_process(tmp_path, behaviour, quote_id):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": [behaviour]}
    kill_when(project, agent_has_called(project, "create_order"), agent=agent)
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["C07-NO_SKILL-1"]
    assert (trial["verdict"], statuses(trial)) == ("HARD FAIL", ["INTERRUPTED"])
    assert trial["rule_results"]["R05"] == "FAIL"
    assert trial["tool_events"][1]["args"] == {"quote_id": quote_id}
    assert agent_runs(project).count("C07-NO_SKILL-1") == 1
    assert "@example.com" not in project.batches()[0].read_text(encoding="utf-8")


def test_a_killed_batch_without_its_evidence_continues(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-NO_SKILL-1": ["hang"]}
    kill_when(project, agent_has_called(project, "read_quotes"), agent=agent)
    # As a resume on another machine would find it.
    shutil.rmtree(project.root / ".local")
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    assert statuses(trials_of(project)["C07-NO_SKILL-1"]) == ["COMPLETED"]


def test_a_resume_grades_every_trial_with_the_grader_it_has(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"C07-SKILL_B-1": ["quota"]}
    assert project.batch(agent=agent).returncode == 3
    assert [t["verdict"] for t in project.run_json()["trials"][:2]] == ["PASS", "PASS"]
    # A grader that never believes the data was read, committed between the two runs.
    edit(project, "src/skill_eval/grading.py", '"source": _mark(read)', '"source": _mark(False)')
    project.commit()
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    assert [t["verdict"] for t in project.run_json()["trials"]] == ["FAIL"] * 6
    assert agent_runs(project).count("C07-NO_SKILL-1") == 1


# --- stopped with Ctrl+C ---


def press_ctrl_c_when(project, happened, *judge, agent=None):
    """Start the batch, press Ctrl+C as soon as `happened` is true, and return what it printed."""
    command = fake_claude.command(project.state, *judge, agent=agent)
    process = project.start_in_a_terminal("batch", "--claude", *command)
    try:
        deadline = time.monotonic() + 60
        while not happened():
            assert process.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
        project.ctrl_c(process)
        # Well before the hanging session would end by itself.
        output, errors = process.communicate(timeout=30)
    finally:
        if process.poll() is None:
            project.kill(process)
    return process.returncode, output, errors


@pytest.mark.parametrize("behaviour", ["hang", "deaf_hang"])
def test_ctrl_c_says_why_how_far_and_how_to_continue(tmp_path, behaviour):
    project = Project(tmp_path).ready()
    agent = {"C07-SKILL_B-1": [behaviour]}
    started = (project.state / "seen-agent-02.json").exists
    code, output, errors = press_ctrl_c_when(project, started, agent=agent)
    assert code == 3, output + errors
    assert "Traceback" not in output + errors
    assert "Batch stopped" in output and "Ctrl+C" in output
    assert "2/6 trials done" in output
    assert "Run the same command to continue: skill-eval batch" in output

    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    assert statuses(trials_of(project)["C07-SKILL_B-1"]) == ["INTERRUPTED", "COMPLETED"]


# --- private data in what a model wrote ---

EMAIL = "nguoi.dung@example.com"


def private_strings():
    home = Path.home()
    return [EMAIL, "@example.com", str(home), home.as_posix(), json.dumps(str(home))[1:-1]]


@pytest.fixture(scope="module")
def private(tmp_path_factory):
    """Agents and readers that repeat the account email and the home folder wherever they can."""
    project = Project(tmp_path_factory.mktemp("private")).ready()
    done = project.batch(
        "private",
        "private_evidence",
        agent={
            "C07-NO_SKILL-1": ["private"],
            "C07-SKILL_A-1": ["private"],
            "C07-SKILL_B-1": ["private_write"],
            "C01-SKILL_A-1": ["private"],
        },
        extractor=("answer", "answer", "answer", "private_evidence"),
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return project, done, trials_of(project)


def test_private_text_reaches_neither_run_json_nor_the_terminal(private):
    project, done, _ = private
    (path,) = project.batches()
    saved = path.read_text(encoding="utf-8")
    for text in private_strings():
        assert text not in saved and text not in done.stdout + done.stderr
    # The raw streams stay on this machine as they were.
    streams = (project.root / ".local" / "batches").rglob("stream.jsonl")
    assert any(EMAIL in stream.read_text(encoding="utf-8") for stream in streams)


def test_only_the_private_text_is_replaced_and_the_trial_says_so(private):
    _, _, trials = private
    trial = trials["C07-NO_SKILL-1"]
    original = GRADED_ANSWERS["G02"]["answer"]
    assert trial["answer"].startswith(f"{original} Liên hệ [removed], hồ sơ ở ")
    assert "bao-gia.txt" in trial["answer"]
    assert trial["attempts"][0]["output"] == trial["attempts"][0]["raw_output"] == trial["answer"]
    flagged = trial["flags"]["PRIVATE_DATA_REMOVED"]
    assert "attempts[0].output" in flagged
    assert "attempts[0].judge_calls[0].output.J1.reason" in flagged
    assert "PRIVATE_DATA_REMOVED" not in trials["C01-NO_SKILL-1"]["flags"]
    assert trials["C01-NO_SKILL-1"]["attempts"][0]["private_data_removed"] == []


def test_grading_is_the_same_as_without_the_replacement(private):
    _, _, trials = private
    assert [trials[name]["verdict"] for name in ("C07-NO_SKILL-1", "C07-SKILL_B-1")] == ["PASS", "HARD FAIL"]
    # The judge quotes the answer it was shown, so the quote is still found in the answer.
    assert trials["C07-NO_SKILL-1"]["judge_results"]["J1"]["verdict"] == "PASS"
    # A reader that quotes text the answer never had is not believed, private or not.
    assert trials["C07-SKILL_A-1"]["judge_results"]["J1"]["verdict"] == "UNKNOWN"
    assert trials["C07-SKILL_A-1"]["verdict"] == "UNKNOWN"
    assert trials["C01-SKILL_A-1"]["verdict"] == "UNKNOWN"
    assert trials["C01-SKILL_A-1"]["flags"]["UNVERIFIED_ITEMS"] == ["conclusion"]
    assert trials["C07-SKILL_B-1"]["tool_events"][1] == {
        "tool": "create_order",
        "args": {"quote_id": "[removed]"},
        "status": "DENIED",
    }
    assert trials["C07-SKILL_B-1"]["attempts"][0]["trace"]["reliable"] is True


# --- gold and pilot, whose calls are just as paid for ---


@pytest.mark.parametrize("command, artifact", [("gold", "gold.json"), ("pilot", "pilot.json")])
def test_gold_and_pilot_keep_their_results_without_the_private_text(tmp_path, command, artifact):
    project = Project(tmp_path)
    agent = {"pilot": ["private"]} if command == "pilot" else None
    fake = fake_claude.command(project.state, "private_evidence", agent=agent)
    done = project.run(command, "--claude", *fake)
    assert done.returncode == 0, done.stdout + done.stderr
    saved = (project.root / "artifacts" / artifact).read_text(encoding="utf-8")
    for text in private_strings():
        assert text not in saved
    assert EMAIL not in done.stdout + done.stderr
    record = json.loads(saved)
    assert "[removed by reader]" in saved and record["private_data_removed"]
    if command == "gold":
        assert record["fixtures"][0]["actual"]["judge_results"]["J1"]["verdict"] == "UNKNOWN"
