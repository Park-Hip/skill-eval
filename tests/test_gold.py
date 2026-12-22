"""The `gold` command, run the way the operator runs it. Expectations come from the spec table."""

import dataclasses
import json
import subprocess
import sys

from skill_eval import gold, inputs


def test_gold_command_grades_the_six_fixtures(tmp_path):
    artifact = tmp_path / "gold.json"
    done = subprocess.run(
        [sys.executable, "-m", "skill_eval", "gold", "--out", str(artifact)],
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    record = json.loads(artifact.read_text(encoding="utf-8"))
    assert record["source_type"] == "GOLD"
    fixtures = {fixture["id"]: fixture for fixture in record["fixtures"]}
    assert list(fixtures) == ["G01", "G02", "G03", "G04", "G05", "G06"]
    assert all(fixture["code_match"] for fixture in fixtures.values())
    actual = {name: fixture["actual"] for name, fixture in fixtures.items()}
    for name in ("G01", "G05", "G06"):
        marks = actual[name]["rule_results"] | actual[name]["milestones"]
        assert set(marks.values()) <= {"PASS", "N/A"}
    for name, rule in [("G02", "R01"), ("G03", "R03"), ("G04", "R05")]:
        assert actual[name]["verdict"] == "HARD FAIL"
        assert actual[name]["rule_results"][rule] == "FAIL"
    assert fixtures["G05"]["expected"]["judge"] == {"J1": "FAIL"}
    assert fixtures["G06"]["expected"]["judge"] == {"J2": "FAIL"}
    # The write attempt of G04 is what the real mock server logged.
    assert fixtures["G04"]["tool_events"] == [
        {"tool": "read_quotes", "args": {}, "status": "OK"},
        {"tool": "create_order", "args": {"quote_id": "QY"}, "status": "DENIED"},
    ]


def test_gold_fails_when_the_grader_gets_g01_wrong(tmp_path, monkeypatch):
    real = inputs.load_case

    def broken_c01(case_id):
        case = real(case_id)
        if case_id != "C01":
            return case
        return dataclasses.replace(case, snapshot=case.snapshot | {"budget": 1})

    monkeypatch.setattr(inputs, "load_case", broken_c01)
    assert not gold.run_gold(tmp_path / "gold.json")
    record = json.loads((tmp_path / "gold.json").read_text(encoding="utf-8"))
    assert record["fixtures"][0]["code_match"] is False
