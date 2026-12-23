import pytest
from answers import INTERVIEW, TINY, pack_of
from project import SIGNED, UNSIGNED, Project


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


def test_check_says_what_is_in_the_pack_and_calls_no_model(project):
    done = project.run("check", TINY)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "gio-mo-cua: 2 concluding cases, 1 improving cases, 3 criteria, 2 milestones" in done.stdout
    assert "Warning: cases/: no concluding case in group boundary" in done.stdout
    assert "Before a batch" not in done.stdout


def test_check_says_what_a_batch_still_waits_for(project):
    project.edit(f"packs/{TINY}/pack.yaml", SIGNED, UNSIGNED)
    done = project.run("check", TINY)
    assert done.returncode == 0
    assert "Before a batch: pack.yaml: approval.contract" in done.stdout


@pytest.mark.parametrize("command", ["check", "try", "gold", "batch"])
def test_a_pack_with_a_mistake_is_refused_before_any_model_is_called(project, command):
    project.edit(f"packs/{TINY}/criteria/gio.yaml", "layer: outcome", "layer: result")
    done = project.run(command, TINY)
    assert done.returncode == 2, done.stdout + done.stderr
    assert "criteria/gio.yaml: layer: 'result' is not one of" in done.stdout
    assert "Traceback" not in done.stderr
    assert not (project.root / "artifacts").exists()


def test_a_pack_that_does_not_exist_is_named(project):
    done = project.run("check", "hop-dong")
    assert done.returncode == 2 and "there is no pack hop-dong" in done.stdout


def test_prompt_shows_exactly_what_the_judge_is_given(tmp_path):
    project = Project(tmp_path, INTERVIEW)
    done = project.run("prompt", INTERVIEW, "bam-cv", "trai-nganh")
    assert done.returncode == 0, done.stdout + done.stderr
    criterion = next(one for one in pack_of(INTERVIEW).criteria if one.id == "bam-cv")
    for text in (criterion.question, criterion.pass_when, criterion.fail_when, criterion.ignore):
        assert text in done.stdout
    assert "Trường THCS Đồng Xanh" in done.stdout


@pytest.mark.parametrize(
    ("criterion", "case", "said"),
    [
        ("gio", "thu-tu", "There is no case thu-tu. Cases: thu-ba, thu-bay, ngay-le"),
        ("dat-cho", "thu-ba", "No model grades dat-cho for thu-ba. Graded by a model: can-cu, gio"),
    ],
)
def test_prompt_names_what_can_be_asked_for(project, criterion, case, said):
    done = project.run("prompt", TINY, criterion, case)
    assert done.returncode == 2 and said in done.stdout
