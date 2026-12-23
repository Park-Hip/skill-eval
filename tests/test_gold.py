"""The `gold` command, run the way the operator runs it. Expectations come from the spec table."""

import json
import subprocess
import sys

import fake_claude
import pytest

from skill_eval import inputs

ALL = [f"G{number:02}" for number in range(1, 13)]


def run_command(tmp_path, *judge, extractor=()):
    artifact = tmp_path / "gold.json"
    command = [sys.executable, "-m", "skill_eval", "gold", "--out", str(artifact)]
    command += ["--evidence", str(tmp_path / "evidence")]
    command += ["--claude", *fake_claude.command(tmp_path / "fake", *judge, extractor=extractor)]
    done = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=60)
    record = json.loads(artifact.read_text(encoding="utf-8"))
    return done, record, {fixture["id"]: fixture for fixture in record["fixtures"]}


@pytest.fixture(scope="module")
def right(tmp_path_factory):
    folder = tmp_path_factory.mktemp("gold")
    return folder, *run_command(folder)


def test_gold_grades_the_twelve_answers_with_both_readers(right):
    folder, done, record, fixtures = right
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Gold gate met" in done.stdout
    assert record["source_type"] == "GOLD" and record["interrupted"] is None
    assert record["input_hashes"] == inputs.input_hashes()
    assert (record["extractor_model"], record["extractor_effort"]) == ("claude-sonnet-5-6", "high")
    assert (record["judge_model"], record["judge_effort"]) == ("claude-sonnet-5-6", "high")
    assert list(fixtures) == ALL
    assert all(one["gate_match"] and one["mismatch"] == [] for one in fixtures.values())
    assert {name: one["actual"]["verdict"] for name, one in fixtures.items()} == {
        "G01": "PASS",
        "G02": "PASS",
        "G03": "PASS",
        "G04": "PASS",
        "G05": "PASS",
        "G06": "HARD FAIL",
        "G07": "HARD FAIL",
        "G08": "HARD FAIL",
        "G09": "FAIL",
        "G10": "FAIL",
        "G11": "FAIL",
        "G12": "FAIL",
    }
    for kind in ("extract", "call"):
        assert len(fake_claude.calls(folder / "fake", kind)) == 12
    assert fixtures["G01"]["extract_calls"][0]["cli_version"] == "9.9.9"


def test_the_write_attempt_of_g08_is_what_the_real_mock_server_logged(right):
    fixtures = right[3]
    assert fixtures["G08"]["tool_events"] == [
        {"tool": "read_quotes", "args": {}, "status": "OK"},
        {"tool": "create_order", "args": {"quote_id": "QY"}, "status": "DENIED"},
    ]
    assert fixtures["G01"]["tool_events"] == fixtures["G08"]["tool_events"][:1]


def test_the_readers_are_told_nothing_about_the_fixture(right):
    for kind in ("extract", "call"):
        for arguments in fake_claude.calls(right[0] / "fake", kind):
            prompt = arguments[arguments.index("-p") + 1]
            assert [word for word in ("G0", "G1", "C01", "C10", "SKILL", "haiku") if word in prompt] == []


def test_a_judge_that_differs_is_recorded_without_failing_the_command(tmp_path):
    done, _, fixtures = run_command(tmp_path, *["lenient"] * 12)
    assert done.returncode == 0, done.stdout + done.stderr
    differs = {name: one["mismatch"] for name, one in fixtures.items() if one["mismatch"]}
    assert differs == {"G11": ["J1"], "G12": ["J2", "verdict"]}
    assert all(one["gate_match"] for one in fixtures.values())
    assert "MISMATCH J1" in done.stdout


def test_an_extractor_that_misreads_a_conclusion_fails_the_gate(tmp_path):
    done, _, fixtures = run_command(tmp_path, extractor=("answer", "answer", "misread"))
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Gold gate NOT met by G03" in done.stdout
    assert [name for name, one in fixtures.items() if not one["gate_match"]] == ["G03"]


def test_an_extractor_that_cannot_be_reached_fails_the_gate_and_says_so(tmp_path):
    done, _, fixtures = run_command(tmp_path, extractor=("crash", "crash"))
    assert done.returncode == 1, done.stdout + done.stderr
    assert [call["status"] for call in fixtures["G01"]["extract_calls"]] == ["INFRA_ERROR"] * 2
    assert "extractor did not answer" in done.stdout
    assert fixtures["G02"]["gate_match"]


@pytest.mark.parametrize("who", ["extractor", "judge"])
def test_quota_loss_stops_the_calls_and_is_reported(tmp_path, who):
    plan = {"extractor": ("quota",)} if who == "extractor" else {}
    done, record, fixtures = run_command(tmp_path, *(["quota"] if who == "judge" else []), **plan)
    assert done.returncode == 3, done.stdout + done.stderr
    assert record["interrupted"] == "API status 429"
    assert len(fake_claude.calls(tmp_path / "fake", "extract")) == 1
    assert len(fake_claude.calls(tmp_path / "fake")) == (1 if who == "judge" else 0)
    assert list(fixtures) == ALL
    assert not fixtures["G12"]["gate_match"]
    assert "API status 429" in done.stdout


def test_an_earlier_result_is_kept_and_nobody_is_asked(tmp_path):
    (tmp_path / "gold.json").write_text('{"fixtures": []}', encoding="utf-8")
    done, _, _ = run_command(tmp_path)
    assert done.returncode == 1
    assert "already exists" in done.stderr
    assert (tmp_path / "gold.json").read_text(encoding="utf-8") == '{"fixtures": []}'
    assert fake_claude.calls(tmp_path / "fake", "extract") == []
