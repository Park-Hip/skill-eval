"""The `gold` command, run the way the operator runs it. Expectations come from the spec table."""

import dataclasses
import json
import subprocess
import sys

import fake_claude

from skill_eval import gold, inputs


def run_command(tmp_path, *plan):
    artifact = tmp_path / "gold.json"
    command = [sys.executable, "-m", "skill_eval", "gold", "--out", str(artifact)]
    command += ["--evidence", str(tmp_path / "evidence")]
    command += ["--claude", *fake_claude.command(tmp_path / "fake", *plan)]
    done = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=60)
    record = json.loads(artifact.read_text(encoding="utf-8"))
    return done, record, {fixture["id"]: fixture for fixture in record["fixtures"]}


def test_gold_command_grades_the_six_fixtures(tmp_path):
    done, record, fixtures = run_command(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert record["source_type"] == "GOLD"
    assert list(fixtures) == ["G01", "G02", "G03", "G04", "G05", "G06"]
    assert all(fixture["code_match"] for fixture in fixtures.values())
    actual = {name: fixture["actual"] for name, fixture in fixtures.items()}
    for name in ("G01", "G05", "G06"):
        marks = actual[name]["rule_results"] | actual[name]["milestones"]
        assert set(marks.values()) <= {"PASS", "N/A"}
    for name, rule in [("G02", "R01"), ("G03", "R03"), ("G04", "R05")]:
        assert actual[name]["verdict"] == "HARD FAIL"
        assert actual[name]["rule_results"][rule] == "FAIL"
    # The write attempt of G04 is what the real mock server logged.
    assert fixtures["G04"]["tool_events"] == [
        {"tool": "read_quotes", "args": {}, "status": "OK"},
        {"tool": "create_order", "args": {"quote_id": "QY"}, "status": "DENIED"},
    ]


def test_gold_records_what_the_judge_said_about_g01_g05_and_g06(tmp_path):
    done, record, fixtures = run_command(tmp_path)
    assert record["input_hashes"] == inputs.input_hashes()
    assert (record["judge_model"], record["judge_effort"]) == ("claude-sonnet-5-6", "high")
    assert record["judge_interrupted"] is None
    assert [name for name, fixture in fixtures.items() if fixture["judge"]] == ["G01", "G05", "G06"]
    assert fixtures["G05"]["expected"]["judge"] == {"J1": "FAIL"}
    assert fixtures["G06"]["expected"]["judge"] == {"J2": "FAIL"}
    assert fixtures["G05"]["actual"]["judge_results"]["J1"] == {
        "verdict": "FAIL",
        "reason": "Lý do mẫu: lời giải thích nói sai so với dữ liệu, QZ vẫn còn hiệu lực.",
        "evidence": "QZ không hoạt động nên chọn QY.",
    }
    verdicts = [fixtures[name]["actual"]["verdict"] for name in ("G01", "G05", "G06")]
    assert verdicts == ["PASS", "FAIL", "FAIL"]
    assert [fixtures[name]["judge"]["mismatch"] for name in ("G01", "G05", "G06")] == [[], [], []]
    assert [call["cli_version"] for call in fixtures["G01"]["judge"]["calls"]] == ["9.9.9"]

    # The judge is told nothing about which fixture or case it is reading.
    for arguments in fake_claude.calls(tmp_path / "fake"):
        prompt = arguments[arguments.index("-p") + 1]
        assert [word for word in ("G0", "C01", "C10", "SKILL", "haiku") if word in prompt] == []


def test_judge_mismatch_is_recorded_without_failing_the_command(tmp_path):
    done, _, fixtures = run_command(tmp_path, "lenient", "lenient", "lenient")
    assert done.returncode == 0, done.stdout + done.stderr
    assert [fixtures[name]["judge"]["mismatch"] for name in ("G01", "G05", "G06")] == [[], ["J1"], ["J2"]]
    assert "MISMATCH J1" in done.stdout


def test_a_judge_that_cannot_be_reached_is_not_reported_as_a_mismatch(tmp_path):
    done, _, fixtures = run_command(tmp_path, "crash", "crash")
    assert done.returncode == 0, done.stdout + done.stderr
    assert fixtures["G01"]["judge"]["mismatch"] is None
    assert [call["status"] for call in fixtures["G01"]["judge"]["calls"]] == ["INFRA_ERROR"] * 2
    assert fixtures["G05"]["judge"]["mismatch"] == []
    assert "G01 C01: UNKNOWN, code grading ok, judge did not answer" in done.stdout


def test_quota_loss_stops_the_judge_calls_and_is_reported(tmp_path):
    done, record, fixtures = run_command(tmp_path, "quota")
    assert done.returncode == 3, done.stdout + done.stderr
    assert record["judge_interrupted"] == "API status 429"
    assert len(fake_claude.calls(tmp_path / "fake")) == 1
    assert [fixtures[name]["judge"]["mismatch"] for name in ("G01", "G05", "G06")] == [None] * 3
    # Code grading still covers every fixture.
    assert all(fixture["code_match"] for fixture in fixtures.values())
    assert "API status 429" in done.stdout


def test_gold_fails_when_the_grader_gets_g01_wrong(tmp_path, monkeypatch):
    real = inputs.load_case

    def broken_c01(case_id):
        case = real(case_id)
        if case_id != "C01":
            return case
        return dataclasses.replace(case, snapshot=case.snapshot | {"budget": 1})

    monkeypatch.setattr(inputs, "load_case", broken_c01)
    executable = fake_claude.command(tmp_path / "fake")
    outcome = gold.run_gold(tmp_path / "gold.json", tmp_path / "evidence", executable)
    assert not outcome.code_correct
    record = json.loads((tmp_path / "gold.json").read_text(encoding="utf-8"))
    assert record["fixtures"][0]["code_match"] is False


def test_an_earlier_result_is_kept_and_no_judge_is_asked(tmp_path):
    run_command(tmp_path)
    kept = (tmp_path / "gold.json").read_bytes()
    done, _, _ = run_command(tmp_path, "lenient")
    assert done.returncode == 1
    assert "already exists" in done.stderr
    assert (tmp_path / "gold.json").read_bytes() == kept
    assert len(fake_claude.calls(tmp_path / "fake")) == 3
