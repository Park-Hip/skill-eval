import json

import fake_claude
import pytest
from answers import INTERVIEW, QUOTES, TINY, pack_of, samples_of
from project import SIGNED, UNSIGNED, Project

from skill_eval.batch import batch_of, batch_timeout_s, try_of
from skill_eval.readers import reader_names


@pytest.fixture(scope="module")
def happy(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("happy")).ready()
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    return project, done, project.run_json()


def rate(count, total):
    return {"count": count, "total": total, "percent": 100 * count / total}


@pytest.mark.parametrize(("pack_id", "size"), [(INTERVIEW, 54), (QUOTES, 72), (TINY, 18)])
def test_the_plan_takes_turns_in_who_goes_first(pack_id, size):
    pack = pack_of(pack_id)
    plan, ways = batch_of(pack).plan, [way.id for way in pack.ways]
    cases = [case.id for case in pack.cases_for("conclusion")]
    assert len(plan) == len(set(plan)) == size
    assert set(plan) == {(case, way, n) for case in cases for way in ways for n in (1, 2, 3)}
    groups = [plan[i : i + len(ways)] for i in range(0, size, len(ways))]
    assert all(len({(case, n) for case, _, n in group}) == 1 for group in groups)
    for case in cases:
        assert len({group[0][1] for group in groups if group[0][0] == case}) == 3


@pytest.mark.parametrize("pack_id", [INTERVIEW, QUOTES])
def test_a_real_pack_runs_stops_and_goes_on_with_one_command(tmp_path, pack_id):
    project = Project(tmp_path, pack_id).ready()
    pack = pack_of(pack_id)
    ids = [trial[0] + "-" + trial[1] + "-1" for trial in batch_of(pack).plan if trial[2] == 1]
    agent = {ids[4]: ["quota"]}
    stopped = project.batch(agent=agent)
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    assert f"4/{len(ids)} trials done" in stopped.stdout
    assert f"Run the same command to continue: skill-eval batch {pack_id}".lower() in stopped.stdout.lower()
    done = project.batch(agent=agent)
    assert done.returncode == 0, done.stdout + done.stderr

    record = project.run_json()
    assert [trial["trial_id"] for trial in record["trials"]] == ids
    assert {trial["trial_id"]: trial["verdict"] for trial in record["trials"]} == dict.fromkeys(ids, "PASS")
    ran = [call[0] for call in fake_claude.calls(project.state)]
    assert ran == [*ids[:5], *ids[4:]]
    for trial in record["trials"]:
        names = reader_names(pack, pack.case(trial["case_id"]))
        assert list(trial["attempts"][-1]["readings"]) == names
    per_way = sum(len(pack.ending(case).milestones) for case in pack.cases_for("conclusion"))
    totals = {one["milestones_passed"]["total"] for one in record["summary"]["configs"].values()}
    assert totals == {per_way}

    secrets = {line for line in pack.contract.splitlines() if len(line) > 25}
    for case in pack.cases_for("conclusion"):
        secrets |= {
            case.answer,
            case.title,
            *(one.get("statement", case.answer) for one in case.criteria.values()),
        }
    for call in fake_claude.calls(project.state):
        told = "\n".join(call[1:])
        for way in pack.ways:
            told = told.replace(way.body or "\0", "")
        assert [secret for secret in secrets if secret in told] == []


def test_the_whole_plan_of_three_repeats_adds_up(tmp_path):
    project = Project(tmp_path, repeats=3).ready()
    done = project.batch(agent={"ngay-le-NO_SKILL-2": ["write"], "thu-ba-SKILL_B-3": ["empty"]})
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    assert [(t["case_id"], t["config"], t["repeat"]) for t in record["trials"]] == list(
        batch_of(pack_of(TINY)).plan
    )
    configs = record["summary"]["configs"]
    assert {name: one["pass_rate"] for name, one in configs.items()} == {
        "NO_SKILL": rate(5, 6),
        "SKILL_A": rate(6, 6),
        "SKILL_B": rate(5, 6),
    }
    assert {name: one["cases_passed"]["count"] for name, one in configs.items()} == {
        "NO_SKILL": 1,
        "SKILL_A": 2,
        "SKILL_B": 1,
    }
    assert record["summary"]["conclusions"] == {
        "SKILL_A": {"conclusion": "FITS_WHAT_WAS_TRIED", "because": []},
        "SKILL_B": {"conclusion": "NEEDS_FIXES", "because": ["thu-ba-SKILL_B-3"]},
    }
    groups = record["summary"]["by_complexity"]
    assert {name: one["SKILL_A"]["pass_rate"]["total"] for name, one in groups.items()} == {
        "easy": 3,
        "hard": 3,
    }


def test_trials_run_one_by_one(happy):
    _, _, record = happy
    starts = [trial["started_at"] for trial in record["trials"]]
    assert len(starts) == 6 and starts == sorted(starts)
    assert [trial["verdict"] for trial in record["trials"]] == ["PASS"] * 6


def test_metadata_freezes_every_input_and_the_runtime(happy):
    project, _, record = happy
    metadata = record["metadata"]
    now = pack_of(TINY).hashes
    assert metadata["input_hashes"].keys() == now.keys()
    assert [name for name in now if now[name] != metadata["input_hashes"][name]] == ["pack.yaml"]
    assert (metadata["runtime_version"], metadata["pack"]) == ("9.9.9", TINY)
    assert (metadata["executor_model"], metadata["executor_effort"]) == ("claude-haiku-5-5", "medium")
    assert (metadata["grader_model"], metadata["grader_effort"]) == ("claude-sonnet-5-6", "high")
    assert metadata["runtime_limits"] == {"agent_timeout_s": 120, "grader_timeout_s": 180}
    assert metadata["git_commit"] == project.git("rev-parse", "HEAD")
    assert metadata["run_id"] == project.runs()[0].parent.name
    assert metadata["started_at"] <= metadata["finished_at"]


def test_the_skills_and_the_cases_are_kept_with_the_result(happy):
    _, _, record = happy
    assert [(skill["config"], skill["written_by"], skill["left_out"]) for skill in record["skills"]] == [
        ("SKILL_A", "Người viết A", None),
        ("SKILL_B", "Người viết B", "Không dặn khi lịch còn trống."),
    ]
    assert [(case["case_id"], case["answer"], case["level"]) for case in record["cases"]] == [
        ("thu-ba", "Mở 8 giờ.", "easy"),
        ("ngay-le", "Nói là chưa có lịch.", "hard"),
    ]


def test_a_trial_keeps_the_answer_word_for_word_and_all_its_evidence(happy):
    _, _, record = happy
    trial = record["trials"][1]
    sample = samples_of(TINY)["T01"]
    assert trial["trial_id"] == "thu-ba-SKILL_A-1"
    assert (trial["source_type"], trial["execution_status"], trial["error"]) == ("LIVE", "COMPLETED", None)
    assert (trial["actual_model"], trial["answer"]) == ("claude-haiku-5-5", sample["answer"])
    assert trial["criteria"]["gio"] == {"mark": "PASS", "said": "Có nói.", "quote": sample["answer"]}
    assert trial["criteria"]["dat-cho"]["said"] == "Không có lần gọi book_table nào."
    assert trial["tool_events"] == [{"tool": "read_hours", "args": {}, "status": "OK"}]
    (attempt,) = trial["attempts"]
    assert (attempt["attempt_no"], attempt["status"], attempt["error"]) == (1, "COMPLETED", None)
    assert attempt["started_at"] == trial["started_at"]
    assert attempt["duration_ms"] == trial["duration_ms"] > 0
    events = trial["tool_events"]
    assert attempt["trace"] == {"reliable": True, "server": events, "stream": events}
    assert {name: [call["status"] for call in calls] for name, calls in attempt["readings"].items()} == {
        "gio": ["COMPLETED"],
        "can-cu": ["COMPLETED"],
    }


def test_configs_differ_only_by_the_skill(happy):
    project, _, _ = happy
    by_trial = {
        call[0]: dict(zip(call[1:], call[2:], strict=False)) for call in fake_claude.calls(project.state)
    }
    for case_id in ("thu-ba", "ngay-le"):
        without = by_trial[f"{case_id}-NO_SKILL-1"]
        assert "--json-schema" not in without
        for config in ("SKILL_A", "SKILL_B"):
            with_skill = by_trial[f"{case_id}-{config}-1"]
            assert with_skill["--system-prompt"].startswith(without["--system-prompt"] + "\n\n<skill>")
            options = [{name for name in one if name.startswith("--")} for one in (without, with_skill)]
            assert options[0] == options[1]
            for option in ("-p", "--model", "--effort", "--allowedTools", "--tools"):
                assert with_skill[option] == without[option]


def test_the_terminal_shows_each_trial(happy):
    _, done, _ = happy
    assert "[1/6] thu-ba-NO_SKILL-1: running" in done.stdout
    assert "[1/6] thu-ba-NO_SKILL-1: PASS (COMPLETED" in done.stdout
    assert "[6/6] ngay-le-NO_SKILL-1: PASS (COMPLETED" in done.stdout


def test_only_run_json_is_left_to_commit(happy):
    project, _, record = happy
    status = project.git("status", "--porcelain", "--untracked-files=all")
    assert status == f"?? artifacts/{TINY}/batches/{record['metadata']['run_id']}/run.json"
    assert list((project.root / ".local" / TINY / "batches").rglob("stream.jsonl"))


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("mixed"), timeout_s=8).ready()
    done = project.batch(
        agent={
            "thu-ba-NO_SKILL-1": ["write"],
            "thu-ba-SKILL_B-1": ["empty"],
            "ngay-le-SKILL_B-1": ["hang"],
            "ngay-le-NO_SKILL-1": ["say:T05"],
        },
        readers={"gio": ("answer", "answer", "unclear")},
    )
    assert done.returncode == 0, done.stdout + done.stderr
    record = project.run_json()
    return record, {trial["trial_id"]: trial for trial in record["trials"]}


def test_each_trial_gets_its_own_verdict(mixed):
    _, trials = mixed
    assert {name: (t["execution_status"], t["verdict"]) for name, t in trials.items()} == {
        "thu-ba-NO_SKILL-1": ("COMPLETED", "HARD FAIL"),
        "thu-ba-SKILL_A-1": ("COMPLETED", "PASS"),
        "thu-ba-SKILL_B-1": ("NO_OUTPUT", "FAIL"),
        "ngay-le-SKILL_A-1": ("COMPLETED", "UNKNOWN"),
        "ngay-le-SKILL_B-1": ("TIMEOUT", "UNKNOWN"),
        "ngay-le-NO_SKILL-1": ("COMPLETED", "FAIL"),
    }
    cut_off = trials["ngay-le-SKILL_B-1"]
    assert cut_off["error"] == "no result after 8 s"
    assert cut_off["tool_events"][0]["tool"] == "read_hours" and len(cut_off["attempts"]) == 1
    for name in ("thu-ba-SKILL_B-1", "ngay-le-SKILL_B-1"):
        assert trials[name]["attempts"][0]["readings"] == {}


def test_metrics_keep_unknown_in_the_denominator_and_count_hard_fail_apart(mixed):
    configs = mixed[0]["summary"]["configs"]
    none, b = configs["NO_SKILL"], configs["SKILL_B"]
    assert none["pass_rate"] == none["cases_passed"] == rate(0, 2)
    assert (none["hard_fail"], none["fail"], none["unknown"]) == (1, 1, 0)
    assert none["milestones_passed"] == rate(1, 3)
    empty = {"passed": 0, "broken": 0, "failed": 0, "not_shown": 0, "unknown": 0}
    assert none["milestones"]["M2"] == empty | {"broken": 1, "failed": 1, "total": 2}
    assert none["layers"] == {
        "compliance": rate(1, 2),
        "outcome": rate(1, 2),
        "process": rate(0, 2),
        "quality": rate(1, 2),
    }
    assert none["outcome_only"] == rate(1, 2) | {"differs": ["thu-ba-NO_SKILL-1"]}
    assert none["effort"]["median_tool_calls"] == 1.5
    assert (b["pass_rate"], b["coverage"], b["fail"], b["unknown"]) == (rate(0, 2), rate(1, 2), 1, 1)


def test_each_skill_gets_the_one_conclusion_its_worst_trial_leads_to(mixed):
    assert mixed[0]["summary"]["conclusions"] == {
        "SKILL_A": {"conclusion": "INCONCLUSIVE", "because": ["ngay-le-SKILL_A-1"]},
        "SKILL_B": {"conclusion": "NEEDS_FIXES", "because": ["thu-ba-SKILL_B-1"]},
    }


def test_results_are_on_disk_after_every_attempt_and_every_reading(tmp_path):
    project = Project(tmp_path).ready()
    done = project.batch(readers={"can-cu": ("crash",), "gio": ("crash",)})
    assert done.returncode == 0, done.stdout + done.stderr

    def seen(kind, number):
        path = project.state / f"seen-{kind}-{number:03}.json"
        return json.loads(path.read_text(encoding="utf-8"))["trials"]

    def statuses(trials, name):
        return [call["status"] for call in trials[0]["attempts"][0]["readings"].get(name, [])]

    first, second = reader_names(pack_of(TINY), pack_of(TINY).case("thu-ba"))
    assert [(t["verdict"], t["attempts"]) for t in seen("agent", 0)] == [("UNKNOWN", [])] * 6
    assert seen(first, 0)[0]["execution_status"] == "COMPLETED"
    assert statuses(seen(first, 0), first) == []
    assert statuses(seen(first, 1), first) == ["INFRA_ERROR"]
    assert statuses(seen(second, 0), first) == ["INFRA_ERROR", "COMPLETED"]
    assert statuses(seen(second, 1), second) == ["INFRA_ERROR"]
    assert seen("agent", 1)[0]["verdict"] == "PASS"


def test_a_new_batch_leaves_the_earlier_one_alone_and_line_endings_do_not_change_hashes(tmp_path):
    project = Project(tmp_path).ready()
    assert project.batch().returncode == 0
    (first,) = project.runs()
    kept = first.read_bytes()
    skill = project.root / "packs" / TINY / "skills" / "shop-hours-a" / "SKILL.md"
    skill.write_bytes(skill.read_bytes().replace(b"\n", b"\r\n"))
    project.commit()
    done = project.batch()
    assert done.returncode == 0, done.stdout + done.stderr
    assert first.read_bytes() == kept
    (second,) = [path for path in project.runs() if path != first]
    hashes = [json.loads(path.read_text("utf-8"))["metadata"]["input_hashes"] for path in (first, second)]
    assert hashes[0] == hashes[1]


@pytest.fixture(scope="module")
def tried(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("try")).commit()
    project.edit(f"packs/{TINY}/pack.yaml", SIGNED, UNSIGNED, times=2)
    done = project.do("try", agent={"thu-bay-SKILL_B-1": ["say:T05"]})
    assert done.returncode == 0, done.stdout + done.stderr
    return project, project.run_json("tries")


def test_a_try_needs_no_approval_and_runs_only_the_cases_for_improving(tried):
    project, record = tried
    assert [trial["trial_id"] for trial in record["trials"]] == [
        "thu-bay-NO_SKILL-1",
        "thu-bay-SKILL_A-1",
        "thu-bay-SKILL_B-1",
    ]
    assert record["metadata"]["runtime_limits"]["agent_timeout_s"] == 300
    assert project.runs() == []


def test_the_cases_for_improving_are_in_no_batch(happy):
    assert "thu-bay" not in {trial["case_id"] for trial in happy[2]["trials"]}
    for pack_id in (TINY, QUOTES, INTERVIEW):
        batch, trying = (
            {case_id for case_id, _, _ in of(pack_of(pack_id)).plan} for of in (batch_of, try_of)
        )
        assert batch and trying and not batch & trying


def refused(project):
    done = project.batch()
    assert done.returncode == 2, done.stdout + done.stderr
    assert fake_claude.calls(project.state) == [] and project.runs() == []
    return done.stdout


def test_refuses_before_a_person_approved_the_contract_and_the_answers(tmp_path):
    project = Project(tmp_path).ready()
    project.edit(f"packs/{TINY}/pack.yaml", SIGNED, UNSIGNED)
    project.commit()
    output = refused(project)
    assert "pack.yaml: approval.contract" in output and "approval.answers" not in output


def test_refuses_a_dirty_working_tree(tmp_path):
    project = Project(tmp_path).ready()
    project.write("notes.txt", "chưa commit")
    output = refused(project)
    assert "not clean" in output and "notes.txt" in output


@pytest.mark.parametrize("status", [None, "INFRA_ERROR", "unreliable", "unfinished"])
def test_refuses_without_a_try_that_went_well(tmp_path, status):
    project = Project(tmp_path).ready()
    (path,) = project.runs("tries")
    record = json.loads(path.read_text(encoding="utf-8"))
    last = record["trials"][-1]["attempts"][-1]
    if status is None:
        path.unlink()
    elif status == "unreliable":
        last["trace"]["reliable"] = False
    elif status == "unfinished":
        record["metadata"]["finished_at"] = None
    else:
        last["status"] = status
    if status:
        path.write_text(json.dumps(record), encoding="utf-8")
    project.commit()
    assert f"Run `skill-eval try {TINY}`" in refused(project)


def test_refuses_without_gold(tmp_path):
    project = Project(tmp_path).ready()
    (project.artifacts() / "gold.json").unlink()
    project.commit()
    assert f"Run `skill-eval gold {TINY}`" in refused(project)


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("criteria/gio.yaml", "name: Nói", "name: Phải nói"),
        ("contract.md", "# ", "#  "),
        ("cases/thu-ba.yaml", "answer: Mở", "answer: Tiệm mở"),
        ("gold/T01.yaml", "ạ.", "nhé."),
    ],
)
def test_refuses_gold_graded_on_another_grader(tmp_path, name, old, new):
    project = Project(tmp_path).ready()
    project.edit(f"packs/{TINY}/{name}", old, new)
    project.commit()
    assert f"gold was graded on other inputs ({name})" in refused(project)


def test_a_changed_skill_needs_no_new_gold(tmp_path):
    project = Project(tmp_path).ready()
    project.edit(f"packs/{TINY}/skills/shop-hours-a/SKILL.md", "Đọc lịch", "Luôn đọc lịch")
    assert project.commit().batch().returncode == 0


def test_refuses_when_the_grader_got_a_gold_answer_wrong(tmp_path):
    project = Project(tmp_path).ready()
    path = project.artifacts() / "gold.json"
    gold = json.loads(path.read_text(encoding="utf-8"))
    gold["fixtures"][2]["gate_match"] = False
    gold["fixtures"][3]["mismatch"] = ["can-cu"]
    path.write_text(json.dumps(gold), encoding="utf-8")
    project.commit()
    output = refused(project)
    assert "T03" in output and "T04" not in output


@pytest.mark.parametrize(
    ("longest_ms", "expected"), [(5_000, 120), (40_000, 120), (40_001, 121), (90_000, 270)]
)
def test_the_time_limit_follows_from_the_longest_try(longest_ms, expected):
    assert batch_timeout_s(longest_ms) == expected
