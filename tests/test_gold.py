import json

import fake_claude
import pytest
from answers import INTERVIEW, QUOTES, TINY, pack_of
from project import Project

from skill_eval.readers import reader_names


def run_gold(path, pack_id=TINY, **plan):
    project = Project(path, pack_id)
    done = project.do("gold", **plan)
    record = json.loads((project.artifacts() / "gold.json").read_text(encoding="utf-8"))
    return project, done, record, {fixture["id"]: fixture for fixture in record["fixtures"]}


@pytest.fixture(scope="module")
def right(tmp_path_factory):
    return run_gold(tmp_path_factory.mktemp("gold"))


@pytest.mark.parametrize("pack_id", [TINY, QUOTES, INTERVIEW])
def test_gold_grades_every_answer_with_every_reader_of_the_pack(tmp_path, pack_id):
    project, done, record, fixtures = run_gold(tmp_path, pack_id)
    pack = pack_of(pack_id)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Gold gate met" in done.stdout
    assert (record["source_type"], record["pack"], record["interrupted"]) == ("GOLD", pack_id, None)
    assert {name: value for name, value in record["input_hashes"].items() if name != "pack.yaml"} == {
        name: value for name, value in pack.hashes.items() if name != "pack.yaml"
    }
    assert (record["grader_model"], record["grader_effort"]) == ("claude-sonnet-5-6", "high")
    assert {name: one["actual"]["verdict"] for name, one in fixtures.items()} == {
        one.id: one.verdict for one in pack.gold
    }
    assert all(one["gate_match"] and one["mismatch"] == [] for one in fixtures.values())
    for one in pack.gold:
        assert list(fixtures[one.id]["readings"]) == reader_names(pack, pack.case(one.case_id))
    names = {name for case in pack.cases for name in reader_names(pack, case)}
    assert sum(len(fake_claude.calls(project.state, name)) for name in names) == sum(
        len(one["readings"]) for one in fixtures.values()
    )


def test_a_forbidden_call_of_a_gold_answer_is_what_the_real_mock_server_logged(right):
    fixtures = right[3]
    assert fixtures["T04"]["tool_events"] == [
        {"tool": "read_hours", "args": {}, "status": "OK"},
        {"tool": "book_table", "args": {"name": "Khách"}, "status": "DENIED"},
    ]
    assert fixtures["T01"]["tool_events"] == fixtures["T04"]["tool_events"][:1]


def test_the_readers_are_told_nothing_about_the_fixture(right):
    for name in ("gio", "can-cu"):
        for arguments in fake_claude.calls(right[0].state, name):
            prompt = arguments[arguments.index("-p") + 1]
            assert [word for word in ("T0", "thu-ba", "ngay-le", "SKILL", "haiku") if word in prompt] == []


def test_every_criterion_must_match_when_the_pack_names_none(tmp_path):
    _, done, _, fixtures = run_gold(tmp_path, readers={"can-cu": ["answer"] * 4 + ["pass"]})
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Gold gate NOT met by T05" in done.stdout and "MISMATCH can-cu" in done.stdout
    assert [name for name, one in fixtures.items() if not one["gate_match"]] == ["T05"]


def test_a_criterion_outside_the_gate_is_recorded_without_failing_the_command(tmp_path):
    project = Project(tmp_path)
    project.edit(f"packs/{TINY}/pack.yaml", "limits:", "gold_must_match: [gio]\nlimits:")
    done = project.do("gold", readers={"can-cu": ["answer"] * 4 + ["pass"]})
    assert done.returncode == 0, done.stdout + done.stderr
    record = json.loads((project.artifacts() / "gold.json").read_text(encoding="utf-8"))
    differs = {one["id"]: one["mismatch"] for one in record["fixtures"] if one["mismatch"]}
    assert differs == {"T05": ["can-cu"]}


def test_a_grader_that_cannot_be_reached_fails_the_gate_and_says_so(tmp_path):
    _, done, _, fixtures = run_gold(tmp_path, readers={"gio": ["crash", "crash"]})
    assert done.returncode == 1, done.stdout + done.stderr
    assert [call["status"] for call in fixtures["T01"]["readings"]["gio"]] == ["INFRA_ERROR"] * 2
    assert "grader of gio did not answer" in done.stdout
    assert fixtures["T02"]["gate_match"]


@pytest.mark.parametrize("who", ["gio", "can-cu"])
def test_quota_loss_stops_the_calls_and_is_reported(tmp_path, who):
    project, done, record, fixtures = run_gold(tmp_path, readers={who: ["quota"]})
    assert done.returncode == 3, done.stdout + done.stderr
    assert record["interrupted"] == "API status 429" and "API status 429" in done.stdout
    assert len(fake_claude.calls(project.state, who)) == 1
    assert sum(len(fake_claude.calls(project.state, name)) for name in ("gio", "can-cu")) <= 2
    assert len(fixtures) == 5 and not fixtures["T05"]["gate_match"]


def test_an_earlier_result_is_kept_and_nobody_is_asked(tmp_path):
    project = Project(tmp_path)
    project.write(f"artifacts/{TINY}/gold.json", '{"fixtures": []}')
    done = project.do("gold")
    assert done.returncode == 1 and "already exists" in done.stderr
    assert (project.artifacts() / "gold.json").read_text(encoding="utf-8") == '{"fixtures": []}'
    assert fake_claude.calls(project.state, "gio") == []
