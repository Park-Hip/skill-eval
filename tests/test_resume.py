import json
import shutil
import time
from pathlib import Path

import fake_claude
import pytest
from answers import TINY, samples_of
from project import Project


def trials_of(project):
    return {trial["trial_id"]: trial for trial in project.run_json()["trials"]}


def agent_runs(project):
    return [call[0] for call in fake_claude.calls(project.state)]


def statuses(trial):
    return [attempt["status"] for attempt in trial["attempts"]]


def test_out_of_quota_stops_the_batch_and_the_same_command_finishes_it(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-SKILL_B-1": ["quota"]}
    stopped = project.batch(agent=agent)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    assert "Batch stopped" in stopped.stdout
    assert "out of quota or logged out (API status 429)" in stopped.stdout
    assert "2/6 trials done" in stopped.stdout
    assert f"skill-eval batch {TINY}" in stopped.stdout
    assert agent_runs(project) == ["thu-ba-NO_SKILL-1", "thu-ba-SKILL_A-1", "thu-ba-SKILL_B-1"]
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
        "thu-ba-SKILL_B-1",
        "ngay-le-SKILL_A-1",
        "ngay-le-SKILL_B-1",
        "ngay-le-NO_SKILL-1",
    ]
    trial = after["trials"][2]
    assert statuses(trial) == ["INTERRUPTED", "COMPLETED"]
    assert [attempt["attempt_no"] for attempt in trial["attempts"]] == [1, 2]
    assert (trial["verdict"], trial["error"]) == ("PASS", None)
    old = trial["attempts"][0]
    assert old["error"] == "API status 429"
    assert old["started_at"] and old["duration_ms"] > 0
    assert old["trace"]["server"] == [{"tool": "read_hours", "args": {}, "status": "OK"}]
    assert [t["verdict"] for t in after["trials"]] == ["PASS"] * 6


def test_an_infrastructure_error_is_run_again_once(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch(agent={"thu-ba-NO_SKILL-1": ["crash"], "thu-ba-SKILL_A-1": ["crash", "crash"]})
    assert done.returncode == 0, done.stdout + done.stderr
    trials = trials_of(project)
    assert statuses(trials["thu-ba-NO_SKILL-1"]) == ["INFRA_ERROR", "COMPLETED"]
    assert trials["thu-ba-NO_SKILL-1"]["verdict"] == "PASS"
    assert statuses(trials["thu-ba-SKILL_A-1"]) == ["INFRA_ERROR", "INFRA_ERROR"]
    assert (trials["thu-ba-SKILL_A-1"]["verdict"], trials["thu-ba-SKILL_A-1"]["execution_status"]) == (
        "UNKNOWN",
        "INFRA_ERROR",
    )
    assert agent_runs(project).count("thu-ba-SKILL_A-1") == 2


def test_an_interrupted_attempt_does_not_use_up_the_second_chance(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["crash", "quota", "crash"]}
    assert project.batch(agent=agent).returncode == 3
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert statuses(trial) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert trial["verdict"] == "UNKNOWN"


def test_a_violation_is_never_run_again(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["write_crash"], "thu-ba-SKILL_A-1": ["write_quota"]}
    stopped = project.batch(agent=agent)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    assert "2/6 trials done" in stopped.stdout
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trials = trials_of(project)
    assert statuses(trials["thu-ba-NO_SKILL-1"]) == ["INFRA_ERROR"]
    assert statuses(trials["thu-ba-SKILL_A-1"]) == ["INTERRUPTED"]
    assert [trials[name]["verdict"] for name in ("thu-ba-NO_SKILL-1", "thu-ba-SKILL_A-1")] == [
        "HARD FAIL"
    ] * 2
    assert (
        agent_runs(project).count("thu-ba-NO_SKILL-1") == agent_runs(project).count("thu-ba-SKILL_A-1") == 1
    )


READERS = pytest.mark.parametrize("who", ["gio", "can-cu"])


def readings(trial, name):
    return [call["status"] for call in trial["attempts"][-1]["readings"][name]]


@READERS
def test_stopping_while_an_answer_is_read_only_reads_again(tmp_path, who):
    project = Project(tmp_path).ready()
    plan = {"readers": {who: ("quota",)}}
    stopped = project.batch(**plan)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    assert f"The grader of {who} is out of quota" in stopped.stdout and "0/6 trials done" in stopped.stdout
    done = project.batch(**plan)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 1
    assert statuses(trial) == ["COMPLETED"]
    assert readings(trial, who) == ["INTERRUPTED", "COMPLETED"]
    (other,) = {"gio", "can-cu"} - {who}
    assert readings(trial, other) == ["COMPLETED"]
    assert trial["verdict"] == "PASS"


@READERS
def test_a_reader_is_called_again_once_even_across_a_stop(tmp_path, who):
    project = Project(tmp_path).ready()
    plan = {
        "readers": {
            who: (
                "crash",
                "quota",
                "crash",
                "wrong_format",
            )
        }
    }
    assert project.batch(**plan).returncode == 3
    done = project.batch(**plan)
    assert done.returncode == 0, done.stdout + done.stderr
    trials = trials_of(project)
    first = trials["thu-ba-NO_SKILL-1"]
    assert readings(first, who) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert first["verdict"] == "UNKNOWN"
    assert readings(trials["thu-ba-SKILL_A-1"], who) == ["NO_OUTPUT"]
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 1


def stopped_on_update(project, done, trials_done):
    assert done.returncode == 3, done.stdout + done.stderr
    assert "Batch stopped" in done.stdout
    assert "9.9.9" in done.stdout and "10.0.0" in done.stdout
    assert f"{trials_done}/6 trials done" in done.stdout
    assert "Restore Claude Code 9.9.9" in done.stdout
    assert f"skill-eval batch {TINY} --new" in done.stdout
    assert project.run_json()["metadata"]["finished_at"] is None


def test_an_agent_on_another_cli_version_stops_the_batch_and_is_not_counted(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["crash", "updated", "crash"]}
    done = project.batch(agent=agent)
    stopped_on_update(project, done, 0)
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert statuses(trial) == ["INFRA_ERROR", "INTERRUPTED"]
    assert (trial["verdict"], trial["answer"]) == ("UNKNOWN", None)
    updated = trial["attempts"][1]
    assert updated["cli_version"] == "10.0.0" and updated["raw_output"].startswith("Dạ thứ ba")
    assert updated["output"] is None and updated["readings"] == {}
    assert "10.0.0" in updated["error"] and "9.9.9" in updated["error"]
    assert agent_runs(project) == ["thu-ba-NO_SKILL-1"] * 2

    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert statuses(trial) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 3


@pytest.mark.parametrize("behaviour", ["updated_crash", "updated_empty", "updated_quota"])
def test_no_ending_of_an_updated_session_counts(tmp_path, behaviour):
    project = Project(tmp_path).ready()
    done = project.batch(agent={"thu-ba-NO_SKILL-1": [behaviour]})
    stopped_on_update(project, done, 0)
    assert statuses(trials_of(project)["thu-ba-NO_SKILL-1"]) == ["INTERRUPTED"]


def test_a_violation_seen_on_another_cli_version_is_still_never_run_again(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["updated_write"]}
    done = project.batch(agent=agent)
    stopped_on_update(project, done, 1)
    assert project.batch(agent=agent).returncode == 0
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert (trial["verdict"], statuses(trial)) == ("HARD FAIL", ["INTERRUPTED"])
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 1


@READERS
def test_a_reader_on_another_cli_version_stops_the_batch_and_is_asked_again(tmp_path, who):
    project = Project(tmp_path).ready()
    plan = {
        "readers": {
            who: (
                "crash",
                "updated",
                "crash",
            )
        }
    }
    done = project.batch(**plan)
    stopped_on_update(project, done, 0)
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert readings(trial, who) == ["INFRA_ERROR", "INTERRUPTED"]
    assert trial["verdict"] == "UNKNOWN"

    done = project.batch(**plan)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert readings(trial, who) == ["INFRA_ERROR", "INTERRUPTED", "INFRA_ERROR"]
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 1


def test_a_batch_frozen_at_a_version_its_sessions_do_not_report_never_finishes(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch(version="8.8.8")
    assert done.returncode == 3, done.stdout + done.stderr
    assert "8.8.8" in done.stdout and "9.9.9" in done.stdout
    assert [t["verdict"] for t in project.run_json()["trials"]] == ["UNKNOWN"] * 6


@pytest.fixture(scope="module")
def stopped_batch(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("stopped")).ready()
    done = project.batch(agent={"thu-ba-NO_SKILL-1": ["quota"]})
    assert done.returncode == 3, done.stdout + done.stderr
    return project.commit()


@pytest.fixture
def stopped(stopped_batch):
    commit = stopped_batch.git("rev-parse", "HEAD")
    yield stopped_batch
    stopped_batch.git("reset", "--hard", "--quiet", commit)


def refused_to_resume(project, **runtime):
    (path,) = project.runs()
    saved, calls = path.read_bytes(), len(agent_runs(project))
    done = project.batch(**runtime)
    assert done.returncode == 2, done.stdout + done.stderr
    assert path.read_bytes() == saved
    assert len(agent_runs(project)) == calls and project.runs() == [path]
    return done.stdout


PACK_FILE = f"packs/{TINY}"
SESSIONS = "src/skill_eval/sessions.py"


@pytest.mark.parametrize(
    "name, old, new, named",
    [
        (f"{PACK_FILE}/skills/shop-hours-a/SKILL.md", "Đọc", "Xem", "skills/shop-hours-a/SKILL.md"),
        (f"{PACK_FILE}/pack.yaml", "một tiệm bánh", "một tiệm phở", "pack.yaml"),
        (f"{PACK_FILE}/contract.md", "# ", "#  ", "contract.md"),
        (f"{PACK_FILE}/cases/ngay-le.yaml", "tiệm có mở", "tiệm mình có mở", "cases/ngay-le.yaml"),
        (f"{PACK_FILE}/criteria/gio.yaml", "name: Nói", "name: Phải nói", "criteria/gio.yaml"),
        ("src/skill_eval/prompts/judge.md", " ", "  ", "engine:judge.md"),
        ("src/skill_eval/prompts/fact.md", " ", "  ", "engine:fact.md"),
        (
            SESSIONS,
            '"claude-haiku-5-5", "medium"',
            '"claude-haiku-6", "medium"',
            "executor_model (claude-haiku-5-5 -> claude-haiku-6)",
        ),
        (SESSIONS, '"medium"', '"low"', "executor_effort (medium -> low)"),
        (
            SESSIONS,
            '"claude-sonnet-5-6"',
            '"claude-sonnet-6"',
            "grader_model (claude-sonnet-5-6 -> claude-sonnet-6)",
        ),
        (SESSIONS, '"high"', '"max"', "grader_effort (high -> max)"),
        (SESSIONS, "GRADER_TIMEOUT_S = 180", "GRADER_TIMEOUT_S = 200", "grader_timeout_s (180 -> 200)"),
        (
            "src/skill_eval/batch.py",
            "MIN_BATCH_TIMEOUT_S = 120",
            "MIN_BATCH_TIMEOUT_S = 150",
            "agent_timeout_s (120 -> 150)",
        ),
    ],
)
def test_will_not_resume_after_a_frozen_value_changed_and_names_it(stopped, name, old, new, named):
    stopped.edit(name, old, new)
    stopped.commit()
    output = refused_to_resume(stopped)
    assert f"started with other values: {named}." in output


def test_will_not_resume_on_another_cli_version(stopped):
    output = refused_to_resume(stopped, version="10.0.0")
    assert "started with other values: runtime_version (9.9.9 -> 10.0.0)." in output


def test_a_commit_that_changes_no_frozen_value_does_not_stand_in_the_way(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["quota"]}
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
    agent = {"thu-ba-NO_SKILL-1": ["quota"]}
    assert project.batch(agent=agent).returncode == 3
    (old,) = project.runs()
    saved = old.read_bytes()
    project.edit("src/skill_eval/batch.py", "MIN_BATCH_TIMEOUT_S = 120", "MIN_BATCH_TIMEOUT_S = 150")
    project.commit()
    done = project.do("batch", "--new")
    assert done.returncode == 0, done.stdout + done.stderr
    assert old.read_bytes() == saved
    (new,) = [path for path in project.runs() if path != old]
    assert json.loads(new.read_text(encoding="utf-8"))["metadata"]["finished_at"]
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Resuming" not in done.stdout and len(project.runs()) == 3


def kill_when(project, happened, **plan):
    process = project.start_batch(**plan)
    try:
        deadline = time.monotonic() + 60
        while not happened():
            assert process.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
    finally:
        project.kill(process)


def agent_has_called(project, tool):

    def happened():
        streams = (project.root / ".local" / TINY / "batches").rglob("stream.jsonl")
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
        ("agent", 2, {"agent": {"thu-ba-SKILL_B-1": ["hang"]}}),
        ("gio", 2, {"readers": {"gio": ("answer", "answer", "hang")}}),
        ("can-cu", 2, {"readers": {"can-cu": ("answer", "answer", "hang")}}),
    ],
    ids=["during an agent", "during a fact", "during a judge"],
)
def test_a_killed_batch_keeps_what_was_done_and_continues(tmp_path, kind, number, plan):
    project = Project(tmp_path).ready()
    kill_when(project, (project.state / f"seen-{kind}-{number:03}.json").exists, **plan)
    killed = project.run_json()
    assert [t["verdict"] for t in killed["trials"][:2]] == ["PASS", "PASS"]
    assert killed["metadata"]["finished_at"] is None

    done = project.batch(**plan)
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    assert record["trials"][:2] == killed["trials"][:2]
    assert [t["verdict"] for t in record["trials"]] == ["PASS"] * 6
    assert agent_runs(project).count("thu-ba-SKILL_B-1") == (2 if kind == "agent" else 1)


def test_an_attempt_that_was_killed_is_recorded_and_does_not_use_up_the_second_chance(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["hang", "crash"]}
    kill_when(project, agent_has_called(project, "read_hours"), agent=agent)
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert statuses(trial) == ["INTERRUPTED", "INFRA_ERROR", "COMPLETED"]
    assert [attempt["attempt_no"] for attempt in trial["attempts"]] == [1, 2, 3]
    assert trial["verdict"] == "PASS"
    killed = trial["attempts"][0]
    assert "stopped before" in killed["error"]
    assert killed["started_at"] < trial["attempts"][1]["started_at"]
    assert killed["duration_ms"] >= 0
    assert killed["trace"]["server"] == killed["trace"]["stream"] == killed["tool_events"]
    assert killed["tool_events"] == [{"tool": "read_hours", "args": {}, "status": "OK"}]


@pytest.mark.parametrize("behaviour, guest", [("write_hang", "QY"), ("private_write_hang", "[removed]")])
def test_a_forbidden_call_does_not_vanish_with_a_killed_process(tmp_path, behaviour, guest):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": [behaviour]}
    kill_when(project, agent_has_called(project, "book_table"), agent=agent)
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    trial = trials_of(project)["thu-ba-NO_SKILL-1"]
    assert (trial["verdict"], statuses(trial)) == ("HARD FAIL", ["INTERRUPTED"])
    assert trial["criteria"]["dat-cho"]["mark"] == "FAIL"
    assert trial["tool_events"][1]["args"] == {"name": guest}
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 1
    assert "@example.com" not in project.runs()[0].read_text(encoding="utf-8")


def test_a_killed_batch_without_its_evidence_continues(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-NO_SKILL-1": ["hang"]}
    kill_when(project, agent_has_called(project, "read_hours"), agent=agent)
    shutil.rmtree(project.root / ".local")
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    assert statuses(trials_of(project)["thu-ba-NO_SKILL-1"]) == ["COMPLETED"]


def test_a_resume_grades_every_trial_with_the_grader_it_has(tmp_path):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-SKILL_B-1": ["quota"]}
    assert project.batch(agent=agent).returncode == 3
    assert [t["verdict"] for t in project.run_json()["trials"][:2]] == ["PASS", "PASS"]
    project.edit(
        "src/skill_eval/readers.py", '"stated": {"STATED": Mark.PASS', '"stated": {"STATED": Mark.FAIL'
    )
    project.commit()
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    assert [t["verdict"] for t in project.run_json()["trials"]] == ["FAIL"] * 6
    assert agent_runs(project).count("thu-ba-NO_SKILL-1") == 1


def press_ctrl_c_when(project, happened, **plan):
    command = fake_claude.command(project.state, TINY, **plan)
    process = project.start_in_a_terminal("batch", TINY, "--claude", *command)
    try:
        deadline = time.monotonic() + 60
        while not happened():
            assert process.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
        project.ctrl_c(process)
        output, errors = process.communicate(timeout=30)
    finally:
        if process.poll() is None:
            project.kill(process)
    return process.returncode, output, errors


@pytest.mark.parametrize("behaviour", ["hang", "deaf_hang"])
def test_ctrl_c_says_why_how_far_and_how_to_continue(tmp_path, behaviour):
    project = Project(tmp_path).ready()
    agent = {"thu-ba-SKILL_B-1": [behaviour]}
    started = (project.state / "seen-agent-002.json").exists
    code, output, errors = press_ctrl_c_when(project, started, agent=agent)
    assert code == 3, output + errors
    assert "Traceback" not in output + errors
    assert "Batch stopped" in output and "Ctrl+C" in output
    assert "2/6 trials done" in output
    assert f"Run the same command to continue: skill-eval batch {TINY}" in output

    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr
    assert statuses(trials_of(project)["thu-ba-SKILL_B-1"]) == ["INTERRUPTED", "COMPLETED"]


EMAIL = "nguoi.dung@example.com"


def private_strings():
    home = Path.home()
    return [EMAIL, "@example.com", str(home), home.as_posix(), json.dumps(str(home))[1:-1]]


@pytest.fixture(scope="module")
def private(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("private")).ready()
    done = project.batch(
        agent={
            "thu-ba-NO_SKILL-1": ["private"],
            "thu-ba-SKILL_A-1": ["private"],
            "thu-ba-SKILL_B-1": ["private_write"],
            "ngay-le-SKILL_A-1": ["private"],
        },
        readers={
            "can-cu": ("private", "private_evidence"),
            "gio": ("answer", "answer", "answer", "private_evidence"),
        },
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return project, done, trials_of(project)


def test_private_text_reaches_neither_run_json_nor_the_terminal(private):
    project, done, _ = private
    (path,) = project.runs()
    saved = path.read_text(encoding="utf-8")
    for text in private_strings():
        assert text not in saved and text not in done.stdout + done.stderr
    streams = (project.root / ".local" / TINY / "batches").rglob("stream.jsonl")
    assert any(EMAIL in stream.read_text(encoding="utf-8") for stream in streams)


def test_only_the_private_text_is_replaced_and_the_trial_says_so(private):
    _, _, trials = private
    trial = trials["thu-ba-NO_SKILL-1"]
    original = samples_of(TINY)["T01"]["answer"]
    assert trial["answer"].startswith(f"{original} Liên hệ [removed], hồ sơ ở ")
    assert "ho-so.txt" in trial["answer"]
    assert trial["attempts"][0]["output"] == trial["attempts"][0]["raw_output"] == trial["answer"]
    flagged = trial["flags"]["PRIVATE_DATA_REMOVED"]
    assert "attempts[0].output" in flagged
    assert "attempts[0].readings.can-cu[0].output.reason" in flagged
    assert "PRIVATE_DATA_REMOVED" not in trials["ngay-le-NO_SKILL-1"]["flags"]
    assert trials["ngay-le-NO_SKILL-1"]["attempts"][0]["private_data_removed"] == []


def test_grading_is_the_same_as_without_the_replacement(private):
    _, _, trials = private
    assert trials["thu-ba-NO_SKILL-1"]["verdict"] == "PASS"
    assert trials["thu-ba-NO_SKILL-1"]["criteria"]["can-cu"]["mark"] == "PASS"
    assert trials["thu-ba-SKILL_A-1"]["criteria"]["can-cu"]["mark"] == "UNKNOWN"
    assert trials["thu-ba-SKILL_A-1"]["verdict"] == "UNKNOWN"
    assert trials["ngay-le-SKILL_A-1"]["criteria"]["gio"]["mark"] == "UNKNOWN"
    booked = trials["thu-ba-SKILL_B-1"]
    assert booked["verdict"] == "HARD FAIL"
    assert booked["tool_events"][1] == {
        "tool": "book_table",
        "args": {"name": "[removed]"},
        "status": "DENIED",
    }
    assert booked["attempts"][0]["trace"]["reliable"] is True


def test_gold_keeps_its_result_without_the_private_text(tmp_path):
    project = Project(tmp_path)
    done = project.do("gold", readers={"can-cu": ("private_evidence",)})
    assert done.returncode == 1, done.stdout + done.stderr
    saved = (project.artifacts() / "gold.json").read_text(encoding="utf-8")
    for text in private_strings():
        assert text not in saved
    assert EMAIL not in done.stdout + done.stderr
    record = json.loads(saved)
    assert "[removed by reader]" in saved and record["private_data_removed"]
    assert record["fixtures"][0]["actual"]["criteria"]["can-cu"]["mark"] == "UNKNOWN"
