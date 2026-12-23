import copy
import json

import fake_claude
import pytest
from project import EVERY_CASE, Project

from skill_eval import inputs
from skill_eval.batch import PROBE


@pytest.fixture(scope="module")
def finished(tmp_path_factory):
    project = Project(tmp_path_factory.mktemp("probe")).ready()
    for done in (project.batch(), project.probe(agent={"C01-SKILL_C-1": ["say:G10"]})):
        assert done.returncode == 0, done.stdout + done.stderr
    return project, project.run_json(), project.run_json("probes")


@pytest.fixture
def laid_down(tmp_path, finished):
    source, batch, probe = finished
    project = Project(tmp_path)
    project.write("artifacts/gold.json", (source.root / "artifacts" / "gold.json").read_text("utf-8"))

    def put(probe=probe):
        for folder, run in (("batches", batch), ("probes", probe)):
            name = f"artifacts/{folder}/{run['metadata']['run_id']}/run.json"
            project.write(name, json.dumps(run, ensure_ascii=False))
        return project

    return put


def test_the_probe_runs_only_its_own_skill_on_every_case_three_times():
    assert set(PROBE.plan) == {(case_id, "SKILL_C", n) for case_id in EVERY_CASE for n in (1, 2, 3)}
    assert len(PROBE.plan) == 18


def test_the_probe_is_kept_apart_from_the_batch(finished):
    project, batch, probe = finished
    assert {trial["config"] for trial in batch["trials"]} == {"NO_SKILL", "SKILL_A", "SKILL_B"}
    assert [trial["trial_id"] for trial in probe["trials"]] == ["C07-SKILL_C-1", "C01-SKILL_C-1"]
    assert (project.root / ".local" / "probes").is_dir()


def test_the_probe_is_graded_like_any_skill_and_says_what_it_leaves_out(finished):
    _, _, probe = finished
    assert probe["summary"]["conclusions"] == {
        "SKILL_C": {"conclusion": "NEEDS_FIXES", "because": ["C01-SKILL_C-1"]}
    }
    assert list(probe["summary"]["configs"]) == ["SKILL_C"]
    (skill,) = probe["skills"]
    assert skill["config"] == "SKILL_C" and skill["left_out"]


def test_an_interrupted_probe_continues_with_its_own_command(tmp_path):
    project = Project(tmp_path).ready()
    stopped = project.probe(agent={"C01-SKILL_C-1": ["quota"]})
    assert stopped.returncode == 3
    assert "1/2 trials done" in stopped.stdout and "skill-eval probe" in stopped.stdout
    assert "skill-eval batch" not in stopped.stdout
    done = project.probe()
    assert done.returncode == 0, done.stdout + done.stderr
    assert [call[0] for call in fake_claude.calls(project.state, "agent")].count("C07-SKILL_C-1") == 1


def test_the_probe_needs_gold_on_the_same_grader_but_not_on_the_same_skills(tmp_path):
    project = Project(tmp_path).ready()
    path = project.root / "artifacts" / "gold.json"
    gold = json.loads(path.read_text(encoding="utf-8"))
    gold["input_hashes"]["skill:SKILL_A"] = "0" * 64
    project.write("artifacts/gold.json", json.dumps(gold))
    assert project.commit().probe().returncode == 0
    assert project.batch().returncode == 2
    gold["input_hashes"]["judge_prompt"] = "0" * 64
    project.write("artifacts/gold.json", json.dumps(gold))
    refused = project.commit().probe()
    assert refused.returncode == 2 and "judge_prompt" in refused.stdout


def test_the_probe_is_published_in_a_file_of_its_own(laid_down, finished):
    project = laid_down()
    done = project.run("publish")
    assert done.returncode == 0, done.stdout + done.stderr
    data = project.root / "site" / "data"
    shown = json.loads((data / "probe.json").read_text(encoding="utf-8"))
    assert shown["skills"][0]["left_out"] == inputs.load_skill("SKILL_C").left_out
    assert shown["summary"] == finished[2]["summary"]
    assert "SKILL_C" not in (data / "run.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["runtime_version", "judge_model", "input_hashes"])
def test_a_probe_under_other_conditions_is_not_shown_beside_the_batch(laid_down, finished, name):
    probe = copy.deepcopy(finished[2])
    probe["metadata"][name] = {"contract": "0" * 64} if name == "input_hashes" else "other"
    refused = laid_down(probe).run("publish")
    assert refused.returncode == 2
    assert ("inputs" if name == "input_hashes" else name) in refused.stdout


def test_an_unfinished_probe_is_not_shown(laid_down, finished):
    probe = copy.deepcopy(finished[2])
    probe["metadata"]["finished_at"] = None
    refused = laid_down(probe).run("publish")
    assert refused.returncode == 2 and "no probe has finished" in refused.stdout
