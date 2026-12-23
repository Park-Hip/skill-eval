import json

import pytest

from skill_eval.earlier import changed_since, is_earlier, upgrade_gold, upgrade_run
from skill_eval.packs import ROOT, load_pack

PACK = load_pack("bao-gia")
ARTIFACTS = ROOT / "artifacts" / "bao-gia"
MILESTONES = {"M1": "kiem-tra", "M2": "sang-loc", "M3": "so-sanh", "M4": "ket-luan"}
LEVELS = {"SIMPLE": "easy", "MODERATE": "medium", "COMPLEX": "hard"}


def stored(folder):
    (path,) = (ARTIFACTS / folder).glob("*/run.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("folder", "count"), [("batches", 54), ("probes", 18)])
def test_the_new_engine_grades_every_earlier_trial_as_it_was_graded(folder, count):
    before = stored(folder)
    after = upgrade_run(before, PACK)
    assert is_earlier(before) and not is_earlier(after)
    assert len(before["trials"]) == len(after["trials"]) == count
    for old, new in zip(before["trials"], after["trials"], strict=True):
        marks = {name: found["mark"] for name, found in new["criteria"].items()}
        judged = {name: one["verdict"] for name, one in old["judge_results"].items()}
        asked = old["rule_results"] | judged | {"outcome": old["outcome"]}
        assert new["trial_id"] == old["trial_id"]
        assert new["verdict"] == old["verdict"]
        assert new["layers"] == old["layers"]
        assert new["milestones"] == old["milestones"]
        assert {name: marks[name] for name in asked} == asked
        assert {name: marks.get(own, "N/A") for name, own in MILESTONES.items()} == old["milestones"]
        assert new["details"] == {"extraction": old["extraction"], "r05_causes": old["r05_causes"]}
        assert new["complexity"] == LEVELS[old["complexity"]]


@pytest.mark.parametrize("folder", ["batches", "probes"])
def test_the_totals_of_the_earlier_runs_do_not_change(folder):
    before = stored(folder)
    after = upgrade_run(before, PACK)["summary"]
    assert after["conclusions"] == before["summary"]["conclusions"]
    assert {LEVELS[name] for name in before["summary"]["by_complexity"]} == set(after["by_complexity"])
    for config, old in before["summary"]["configs"].items():
        new = after["configs"][config]
        milestones = new.pop("milestones")
        assert {name: value for name, value in old.items() if name != "milestones"} == new
        for name, counts in old["milestones"].items():
            assert milestones[name] == counts | {"broken": 0}


def test_the_earlier_gold_answers_are_still_graded_right():
    before = json.loads((ARTIFACTS / "gold.json").read_text(encoding="utf-8"))
    after = upgrade_gold(before, PACK)
    assert [one["id"] for one in after["fixtures"]] == [f"G{number:02}" for number in range(1, 13)]
    for old, new in zip(before["fixtures"], after["fixtures"], strict=True):
        assert new["actual"]["verdict"] == old["actual"]["verdict"] == new["expected"]["verdict"]
        assert (new["gate_match"], new["mismatch"]) == (True, [])


@pytest.mark.parametrize("folder", ["batches", "probes"])
def test_the_pack_holds_the_very_inputs_the_earlier_runs_used(folder):
    before = stored(folder)
    assert changed_since(before, PACK) == []
    assert {skill["config"]: skill["body"] for skill in before["skills"]} == {
        skill["config"]: PACK.way(skill["config"]).body for skill in before["skills"]
    }
    engine = json.loads((ROOT / "archive" / "v0.2" / "engine.json").read_text(encoding="utf-8"))
    assert PACK.tool_list == engine["executor"]["tools"]
    assert PACK.agent_prompt("NO_SKILL") == engine["executor"]["prompt"]


def test_an_input_that_differs_from_the_earlier_run_is_named():
    before = stored("batches")
    before["metadata"]["input_hashes"]["judge_prompt"] = "0" * 64
    before["cases"][0]["prompt"] = "Câu khác."
    assert changed_since(before, PACK) == ["judge_prompt", f"case:{before['cases'][0]['case_id']}"]
