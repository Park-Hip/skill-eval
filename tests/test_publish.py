import copy
import json

import preview
import pytest
from answers import INTERVIEW, QUOTES, TINY, pack_of
from project import ROOT, Project, made_once

from skill_eval.packs import load_pack, pack_ids
from skill_eval.publish import data_of

RESULTS = f"artifacts/{TINY}"
FILES = ("gold", "pack", "probe", "reviews", "run", "try")


@pytest.fixture(scope="session")
def batch(tmp_path_factory):
    def make():
        project = Project(tmp_path_factory.mktemp("batch")).ready()
        done = project.batch(agent={"thu-ba-NO_SKILL-1": ["crash"]})
        assert done.returncode == 0, done.stdout + done.stderr
        gold = json.loads((project.artifacts() / "gold.json").read_text(encoding="utf-8"))
        return project.run_json(), gold, project.run_json("tries")

    return made_once("batch", make)


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


def put(project, batch, run=None, gold=None, batch_id=None):
    run = run or batch[0]
    batch_id = batch_id or run["metadata"]["run_id"]
    project.write(f"{RESULTS}/batches/{batch_id}/run.json", json.dumps(run, ensure_ascii=False))
    project.write(f"{RESULTS}/gold.json", json.dumps(gold or batch[1], ensure_ascii=False))


def publish(project, *options):
    return project.run("publish", *options)


def published(project, name, pack_id=TINY):
    return json.loads((project.root / "site" / "data" / pack_id / name).read_text(encoding="utf-8"))


def files_of(folder):
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())


def refused(project):
    done = publish(project)
    assert done.returncode == 2, done.stdout + done.stderr
    assert "Nothing was published" in done.stdout
    assert not (project.root / "site").exists()
    return done.stdout


def test_the_site_is_the_page_the_data_files_and_the_earlier_result(project, batch):
    put(project, batch)
    for name in (f"{RESULTS}/pilot.json", ".local/batches/x/stream.jsonl", ".local/batches/x/mcp.json"):
        project.write(name, "{}")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    site = project.root / "site"
    earlier = ROOT / "archive" / "v0.1" / "site"
    data = ["data/packs.json", *(f"data/{TINY}/{name}.json" for name in FILES)]
    kept = [f"v0.1/{name}" for name in files_of(earlier)]
    assert "v0.1/data/run.json" in kept
    assert files_of(site) == sorted(["index.html", *data, *kept])
    assert (site / "index.html").read_bytes() == (project.root / "viewer" / "index.html").read_bytes()
    for name in files_of(earlier):
        assert (site / "v0.1" / name).read_bytes() == (earlier / name).read_bytes()
    assert published(project, "reviews.json") == {"trials": {}}
    assert published(project, "probe.json") is None and published(project, "try.json") is None


def test_the_first_screen_is_given_every_pack_and_whether_it_has_run(tmp_path, batch):
    project = Project(tmp_path, TINY, INTERVIEW)
    put(project, batch)
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"{INTERVIEW}: not run yet" in done.stdout
    listed = json.loads((project.root / "site" / "data" / "packs.json").read_text(encoding="utf-8"))
    assert [(one["id"], one["title"], one["started_at"]) for one in listed] == [
        (TINY, pack_of(TINY).title, batch[0]["metadata"]["started_at"]),
        (INTERVIEW, pack_of(INTERVIEW).title, None),
    ]
    assert published(project, "run.json", INTERVIEW) is None
    assert published(project, "pack.json", INTERVIEW)["title"] == pack_of(INTERVIEW).title


def test_publish_preserves_the_catalog_and_trials_of_the_bundled_examples(project, batch):
    put(project, batch)
    bundled = ROOT / "viewer" / "data"
    for path in bundled.rglob("*.json"):
        project.write(f"viewer/data/{path.relative_to(bundled).as_posix()}", path.read_text(encoding="utf-8"))
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    for path in bundled.rglob("*.json"):
        assert (project.root / "site" / "data" / path.relative_to(bundled)).read_bytes() == path.read_bytes()
    assert published(project, "run.json")["metadata"]["run_id"] == batch[0]["metadata"]["run_id"]


def test_preview_preserves_the_catalog_of_the_bundled_examples(tmp_path):
    preview.build(tmp_path / "site", preview.sample_data())
    assert (tmp_path / "site/data/packs.json").read_bytes() == (ROOT / "viewer/data/packs.json").read_bytes()


def test_the_page_is_given_the_pack_and_the_full_prompt_of_every_criterion(project, batch):
    put(project, batch)
    publish(project)
    shown, pack = published(project, "pack.json"), pack_of(TINY)
    assert shown["contract"] == pack.contract
    assert shown["overview"] == [
        {"part": "Mục tiêu", "text": "Khách biết đúng giờ để tới tiệm."},
        {"part": "Ngoại lệ", "text": "Lịch chưa có thì nói rõ là chưa biết và hỏi lại chủ tiệm."},
    ]
    criteria = {one["id"]: one for one in shown["criteria"]}
    assert criteria["dat-cho"]["prompt"] is None
    assert "Có giờ không có trong lịch." in criteria["can-cu"]["prompt"]
    assert "`statement`: điều cần tìm." in criteria["gio"]["prompt"]
    assert [way["left_out"] for way in shown["ways"]] == [None, None, "Không dặn khi lịch còn trống."]
    assert shown["ways"][2]["fails_only_in"] == ["ngay-le"]
    assert [case["case_id"] for case in shown["cases"]] == ["thu-ba", "thu-bay", "ngay-le"]
    assert shown["agent"]["prompt"] == pack.role
    assert [(tool["name"], tool["denied"]) for tool in shown["agent"]["tools"]] == [
        ("read_hours", False),
        ("book_table", True),
    ]
    assert (shown["agent"]["model"], shown["grader"]["model"]) == ("claude-haiku-5-5", "claude-sonnet-5-6")
    assert shown["not_tried"] == {"groups": ["boundary", "violation", "no_valid"], "dimensions": ["systems"]}
    assert shown["limits"] == list(pack.limits) and shown["approved"] is True


def test_a_page_whose_grader_is_not_the_one_of_the_batch_is_refused(project, batch):
    put(project, batch)
    project.edit(f"packs/{TINY}/criteria/gio.yaml", "name: Nói", "name: Phải nói")
    assert "criteria/gio.yaml" in refused(project)


def test_the_latest_finished_try_is_shown_beside_the_batch(project, batch):
    put(project, batch)
    for name, started, finished in (("a", "01", True), ("b", "02", True), ("c", "03", False)):
        one = copy.deepcopy(batch[2])
        one["metadata"] |= {"run_id": name, "started_at": f"2026-12-23T{started}:00:00.000+00:00"}
        if not finished:
            one["metadata"]["finished_at"] = None
        project.write(f"{RESULTS}/tries/{name}/run.json", json.dumps(one, ensure_ascii=False))
    assert publish(project).returncode == 0
    shown = published(project, "try.json")
    assert shown["metadata"]["run_id"] == "b"
    assert {trial["case_id"] for trial in shown["trials"]} == {"thu-bay"}
    run = published(project, "run.json")
    assert "thu-bay" not in {one["case_id"] for one in (*run["cases"], *run["trials"])}


def with_earlier_quotes(folder, change=lambda path, text: text):
    project = Project(folder, QUOTES, repeats=3)
    for path in (ROOT / "artifacts" / QUOTES).rglob("*.json"):
        project.write(path.relative_to(ROOT).as_posix(), change(path, path.read_text(encoding="utf-8")))
    return project


def test_the_earlier_results_are_published_with_their_verdicts_unchanged(tmp_path):
    project = with_earlier_quotes(tmp_path)
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    for name, folder, count in (("run", "batches", 54), ("probe", "probes", 18)):
        (path,) = (ROOT / "artifacts" / QUOTES / folder).glob("*/run.json")
        before = json.loads(path.read_text(encoding="utf-8"))
        shown = published(project, f"{name}.json", QUOTES)
        assert shown["metadata"]["run_id"] == before["metadata"]["run_id"]
        assert len(shown["trials"]) == count
        for old, new in zip(before["trials"], shown["trials"], strict=True):
            for field in ("trial_id", "verdict", "answer", "layers", "milestones"):
                assert new[field] == old[field]
            extracted = new["attempts"][-1]["readings"]["extract"]
            assert [one["output"] for one in extracted] == [
                one["output"] for one in old["attempts"][-1]["extract_calls"]
            ]
        assert shown["summary"]["conclusions"] == before["summary"]["conclusions"]
    assert len(published(project, "gold.json", QUOTES)["fixtures"]) == 12
    assert set(published(project, "pack.json", QUOTES)["grader"]["readers"]) == {"extract", "judge"}


@pytest.mark.parametrize("name", ["runtime_version", "judge_model", "input_hashes"])
def test_a_probe_under_other_conditions_is_not_shown_beside_the_batch(tmp_path, name):
    def change(path, text):
        if path.parts[-3] != "probes":
            return text
        probe = json.loads(text)
        probe["metadata"][name] = {"contract": "0" * 64} if name == "input_hashes" else "other"
        return json.dumps(probe, ensure_ascii=False)

    said = "inputs" if name == "input_hashes" else name
    assert said in refused(with_earlier_quotes(tmp_path, change))


def test_without_a_page_nothing_is_published(project, batch):
    put(project, batch)
    (project.root / "viewer" / "index.html").unlink()
    assert "there is no page to publish in viewer/" in refused(project)


def test_everything_a_batch_records_is_published_except_the_evidence_folders(project, batch):
    put(project, batch)
    publish(project)
    expected = copy.deepcopy(batch[0])
    for trial in expected["trials"]:
        for attempt in trial["attempts"]:
            del attempt["evidence"]
    assert published(project, "run.json") == expected
    assert published(project, "gold.json") == batch[1]


def test_a_field_that_is_not_on_the_list_is_left_out(project, batch):
    run, gold = copy.deepcopy(batch[:2])
    trial = run["trials"][0]
    holders = (run, run["metadata"], run["skills"][0], run["cases"][0], run["cases"][0]["criteria"], trial)
    for holder in holders:
        holder["operator_note"] = "nội bộ"
    trial["attempts"][0]["operator_note"] = "nội bộ"
    for calls in trial["attempts"][-1]["readings"].values():
        calls[0]["operator_note"] = "nội bộ"
    trial["criteria"]["gio"]["operator_note"] = "nội bộ"
    trial["flags"]["OPERATOR_NOTE"] = "nội bộ"
    run["summary"]["configs"]["SKILL_A"]["operator_note"] = "nội bộ"
    gold["operator_note"] = "nội bộ"
    gold["fixtures"][0]["operator_note"] = "nội bộ"
    gold["fixtures"][0]["readings"]["gio"][0]["operator_note"] = "nội bộ"
    put(project, batch, run, gold)
    assert publish(project).returncode == 0
    for name in ("run.json", "gold.json"):
        saved = json.dumps(published(project, name), ensure_ascii=False)
        at = saved.lower().find("operator_note")
        assert at < 0, saved[max(0, at - 300) : at + 60]
        assert "nội bộ" not in saved


def with_verdicts(run, **verdicts):
    run = copy.deepcopy(run)
    for trial in run["trials"]:
        trial["verdict"] = verdicts.get(trial["trial_id"].replace("-", "_"), trial["verdict"])
    return run


def failed_run(batch):
    return with_verdicts(
        batch[0],
        ngay_le_NO_SKILL_1="FAIL",
        ngay_le_SKILL_A_1="FAIL",
        ngay_le_SKILL_B_1="HARD FAIL",
        thu_ba_SKILL_B_1="UNKNOWN",
    )


def a_fix(**changes):
    entry = {"config": "SKILL_A", "cause": "Nguyên nhân.", "fix": "Đề nghị."}
    return entry | {"trials": ["ngay-le-SKILL_A-1"]} | changes


def an_example(batch, **changes):
    answer = next(trial["answer"] for trial in batch[0]["trials"] if trial["trial_id"] == "ngay-le-SKILL_A-1")
    return {"trial": "ngay-le-SKILL_A-1", "quote": answer[:20], "why": "Vì sao sai."} | changes


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"why": " "}, "as text that is not empty"),
        ({"quote": None}, "as text that is not empty"),
        ({"trial": "ngay-le-SKILL_B-1"}, "from a trial it does not name: ngay-le-SKILL_B-1"),
        ({"quote": "Câu AI không hề viết."}, "not in the answer of ngay-le-SKILL_A-1"),
    ],
)
def test_an_example_that_is_not_real_is_refused(project, batch, changes, message):
    put(project, batch, failed_run(batch))
    write_review(project, batch, fixes=[a_fix(example=an_example(batch, **changes))])
    assert message in refused(project)


def write_review(project, batch, **review):
    review = {"run_id": batch[0]["metadata"]["run_id"]} | review
    project.write(f"{RESULTS}/reviews.json", json.dumps(review, ensure_ascii=False))


def test_review_notes_are_published_for_the_batch_they_are_about(project, batch):
    put(project, batch, failed_run(batch))
    fixes = [
        a_fix(config="SKILL_B", trials=["ngay-le-SKILL_B-1"]),
        a_fix(),
        a_fix(cause="Nguyên nhân khác."),
    ]
    fixes[1]["example"] = an_example(batch)
    notes = {"written_by": "Một AI", "fixes": fixes, "trials": {"ngay-le-SKILL_A-1": "Đúng."}}
    private = [entry | {"operator_note": "nội bộ"} for entry in fixes]
    write_review(project, batch, **notes | {"fixes": private, "operator_note": "nội bộ"})
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert published(project, "reviews.json") == notes


@pytest.mark.parametrize(
    "fixes, message",
    [
        ("Nhắc rõ lệnh cấm.", "list of objects"),
        (None, "list of objects"),
        (["Nhắc rõ lệnh cấm."], "list of objects"),
        *(
            ([{name: value for name, value in a_fix().items() if name != field}], f'needs "{field}"')
            for field in ("config", "cause", "fix", "trials")
        ),
        *(
            ([a_fix(**{field: value})], f'needs "{field}"')
            for field in ("config", "cause", "fix")
            for value in ("  ", 3)
        ),
        ([a_fix(trials=[])], 'needs "trials"'),
        ([a_fix(trials="ngay-le-SKILL_A-1")], 'needs "trials"'),
        ([a_fix(trials=[3])], 'needs "trials"'),
        ([a_fix(config="NO_SKILL", trials=["ngay-le-NO_SKILL-1"])], "not a way of the pack that has a skill"),
        ([a_fix(config="SKILL_Z")], "not a way of the pack that has a skill"),
        ([a_fix(trials=["ngay-le-SKILL_A-9"])], "does not exist: ngay-le-SKILL_A-9"),
        ([a_fix(trials=["ngay-le-SKILL_B-1"])], "trial of another way: ngay-le-SKILL_B-1"),
        ([a_fix(trials=["thu-ba-SKILL_A-1"])], "did not fail: thu-ba-SKILL_A-1"),
        ([a_fix(config="SKILL_B", trials=["thu-ba-SKILL_B-1"])], "did not fail: thu-ba-SKILL_B-1"),
        ([a_fix(trials=["ngay-le-SKILL_A-1"] * 2)], "twice for the same cause"),
        ([a_fix(), a_fix(fix="Đề nghị khác.")], "twice for the same cause"),
    ],
)
def test_a_fix_that_does_not_explain_a_failed_trial_of_its_skill_is_refused(project, batch, fixes, message):
    put(project, batch, failed_run(batch))
    write_review(project, batch, fixes=fixes)
    output = refused(project)
    assert f"{RESULTS}/reviews.json" in output and message in output


def test_the_old_free_text_advice_is_refused_instead_of_being_dropped(project, batch):
    put(project, batch)
    write_review(project, batch, what_to_fix="Nhắc rõ lệnh cấm.")
    assert 'Write the advice in "fixes"' in refused(project)


def test_a_fix_and_a_note_may_be_about_a_probe_trial(tmp_path):
    def change(path, text):
        if path.name != "reviews.json":
            return text
        review = json.loads(text) | {"trials": {"C07-SKILL_C-3": "Đúng."}}
        return json.dumps(review, ensure_ascii=False)

    project = with_earlier_quotes(tmp_path, change)
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    shown = published(project, "reviews.json", QUOTES)
    assert "C07-SKILL_C-3" in shown["trials"]
    assert "C07-SKILL_C-3" in [trial_id for entry in shown["fixes"] for trial_id in entry["trials"]]


@pytest.mark.parametrize("pack_id", pack_ids())
def test_every_failed_trial_of_a_skill_in_this_repo_is_explained_by_a_fix(pack_id):
    pack = load_pack(pack_id)
    data = data_of(pack)
    with_skill = {way.id for way in pack.ways if way.skill}
    failed = {
        trial["trial_id"]
        for run in (data["run"], data["probe"])
        if run
        for trial in run["trials"]
        if trial["config"] in with_skill and trial["verdict"] in ("FAIL", "HARD FAIL")
    }
    explained = {trial_id for entry in data["reviews"].get("fixes", []) for trial_id in entry["trials"]}
    assert explained == failed


def copy_of(batch, run_id, started_at, finished=True):
    run = copy.deepcopy(batch[0])
    run["metadata"] |= {"run_id": run_id, "started_at": started_at}
    if not finished:
        run["metadata"]["finished_at"] = None
    return run


def test_an_unfinished_batch_is_refused(project, batch):
    put(project, batch, copy_of(batch, "one", "2026-12-23T01:00:00.000+00:00", finished=False))
    assert "no batch has finished" in refused(project)


def test_without_any_batch_nothing_is_published(project):
    assert "no batch has finished" in refused(project)


def test_the_first_finished_batch_is_published_not_a_later_one(project, batch):
    put(project, batch, copy_of(batch, "b-abandoned", "2026-12-23T01:00:00.000+00:00", finished=False))
    put(project, batch, copy_of(batch, "c-first", "2026-12-23T02:00:00.000+00:00"))
    put(project, batch, copy_of(batch, "a-second", "2026-12-23T03:00:00.000+00:00"))
    project.write(f"{RESULTS}/batches/b-abandoned/replaced.md", "Hết quota, đầu vào đã đổi.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert published(project, "run.json")["metadata"]["run_id"] == "c-first"
    assert "c-first" in done.stdout


def test_a_batch_is_replaced_only_with_a_recorded_reason(project, batch):
    put(project, batch, copy_of(batch, "first", "2026-12-23T02:00:00.000+00:00"))
    put(project, batch, copy_of(batch, "second", "2026-12-23T03:00:00.000+00:00"))
    project.write(f"{RESULTS}/batches/first/replaced.md", " \n")
    assert f"{RESULTS}/batches/first/replaced.md is empty" in refused(project)

    project.write(f"{RESULTS}/batches/first/replaced.md", "Server giả lập trả sai giá ở ca đầu.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    metadata = published(project, "run.json")["metadata"]
    assert metadata["run_id"] == "second"
    assert metadata["replaced_batches"] == [
        {
            "run_id": "first",
            "reason": "Server giả lập trả sai giá ở ca đầu.",
            "trials": 6,
            "completed": 6,
            "verdicts": {"PASS": 6, "FAIL": 0, "HARD FAIL": 0, "UNKNOWN": 0},
        }
    ]
    assert (project.artifacts() / "batches" / "first" / "run.json").exists()


def test_an_abandoned_batch_has_to_be_explained_and_is_shown(project):
    project.ready()
    stopped = project.batch(agent={"thu-ba-NO_SKILL-1": ["write"], "thu-ba-SKILL_A-1": ["quota"]})
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    (first,) = project.runs()
    done = project.do("batch", "--new")
    assert done.returncode == 0, done.stdout + done.stderr

    note = f"{RESULTS}/batches/{first.parent.name}/replaced.md"
    assert note in refused(project)

    project.write(note, "Máy chủ giả lập bị cấu hình sai.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert published(project, "run.json")["metadata"]["replaced_batches"] == [
        {
            "run_id": first.parent.name,
            "reason": "Máy chủ giả lập bị cấu hình sai.",
            "trials": 6,
            "completed": 1,
            "verdicts": {"PASS": 0, "FAIL": 0, "HARD FAIL": 1, "UNKNOWN": 5},
        }
    ]


def test_a_batch_killed_before_it_wrote_anything_is_explained_the_same_way(project, batch):
    put(project, batch, copy_of(batch, "second", "2026-12-23T03:00:00.000+00:00"))
    (project.artifacts() / "batches" / "20261223T020000Z").mkdir()
    note = f"{RESULTS}/batches/20261223T020000Z/replaced.md"
    assert note in refused(project)

    project.write(note, "Máy tắt ngay khi batch vừa bắt đầu.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    (entry,) = published(project, "run.json")["metadata"]["replaced_batches"]
    assert (entry["completed"], entry["verdicts"]["UNKNOWN"]) == (0, 6)


def test_a_batch_left_unfinished_after_the_published_one_needs_no_note(project, batch):
    put(project, batch, copy_of(batch, "first", "2026-12-23T02:00:00.000+00:00"))
    put(project, batch, copy_of(batch, "later", "2026-12-23T03:00:00.000+00:00", finished=False))
    (project.artifacts() / "batches" / "20261223T040000Z").mkdir()
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_replaced_batch_whose_agents_ran_has_to_be_kept(project, batch):
    put(project, batch)
    project.write(f".local/{TINY}/batches/gone/thu-ba-NO_SKILL-1/attempt-1-x/stream.jsonl", "{}\n")
    project.write(f"{RESULTS}/batches/gone/replaced.md", "Lỗi server giả lập.\n")
    assert f"{RESULTS}/batches/gone/run.json is missing" in refused(project)


def test_a_replaced_batch_that_was_committed_has_to_be_kept(project, batch):
    put(project, batch)
    project.write(f"{RESULTS}/batches/gone/run.json", "{}")
    project.commit()
    (project.artifacts() / "batches" / "gone" / "run.json").unlink()
    project.write(f"{RESULTS}/batches/gone/replaced.md", "Lỗi server giả lập.\n")
    assert f"{RESULTS}/batches/gone/run.json is missing" in refused(project)


def test_when_every_finished_batch_is_replaced_there_is_nothing_to_publish(project, batch):
    put(project, batch, batch_id="only")
    project.write(f"{RESULTS}/batches/only/replaced.md", "Lỗi server giả lập.\n")
    assert "no batch has finished" in refused(project)


def sample(name):
    return (ROOT / "samples" / INTERVIEW / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "name, target",
    [
        ("run.json", f"{RESULTS}/batches/sample/run.json"),
        ("gold.json", f"{RESULTS}/gold.json"),
        ("reviews.json", f"{RESULTS}/reviews.json"),
    ],
)
def test_sample_data_is_refused(project, batch, name, target):
    put(project, batch, batch_id="sample" if name == "run.json" else None)
    project.write(target, sample(name))
    assert "sample data" in refused(project)


def test_a_trial_that_is_not_live_is_refused_even_without_the_sample_note(project, batch):
    run = copy.deepcopy(batch[0])
    run["trials"][3]["source_type"] = "SAMPLE"
    put(project, batch, run)
    assert "sample data" in refused(project)


def test_the_gold_result_has_to_be_the_one_the_batch_started_on(project, batch):
    put(project, batch)
    (project.artifacts() / "gold.json").unlink()
    assert "no gold result" in refused(project)

    gold = copy.deepcopy(batch[1])
    gold["input_hashes"]["contract.md"] = "0" * 64
    put(project, batch, gold=gold)
    assert "other inputs" in refused(project)


@pytest.mark.parametrize(
    "run_id, notes, message",
    [
        (None, {"trials": {}}, "run_id"),
        ("another", {"trials": {}}, "run_id"),
        ("same", {"trials": {"ngay-le-SKILL_A": "x"}}, "ngay-le-SKILL_A"),
        ("same", {"trials": {"ngay-le-SKILL_A-1": ["x"]}}, "text"),
        ("same", {"written_by": ["AI"]}, "text"),
    ],
)
def test_review_notes_that_would_be_lost_or_misplaced_are_refused(project, batch, run_id, notes, message):
    put(project, batch)
    if run_id:
        notes = notes | {"run_id": batch[0]["metadata"]["run_id"] if run_id == "same" else run_id}
    project.write(f"{RESULTS}/reviews.json", json.dumps(notes))
    assert message in refused(project)


@pytest.mark.parametrize(
    "text, message",
    [
        ('{"trials": {,}}', "reviews.json is not valid JSON"),
        ("[]", "must be an object"),
        ('{"trials": []}', "must be an object"),
    ],
)
def test_a_review_file_that_cannot_be_read_is_refused(project, batch, text, message):
    put(project, batch)
    project.write(f"{RESULTS}/reviews.json", text)
    assert message in refused(project)


PRIVATE = [
    ("liên hệ nguoi.dung@example.com", "email", "nguoi.dung"),
    (r"xem C:\Users\nguoikhac\bao-gia.txt", "home path", "nguoikhac"),
    ("xem /home/nguoikhac/bao-gia.txt", "home path", "nguoikhac"),
    ("xem /Users/nguoikhac/bao-gia.txt", "home path", "nguoikhac"),
    ("thư mục C--Users-nguoikhac-du-an", "home path", "nguoikhac"),
]


@pytest.mark.parametrize("text, kind, secret", PRIVATE)
def test_private_data_stops_publication_and_is_not_repeated(project, batch, text, kind, secret):
    run = copy.deepcopy(batch[0])
    run["trials"][0]["answer"] = text
    put(project, batch, run)
    output = refused(project)
    assert f"data/{TINY}/run.json: {kind}" in output
    assert secret not in output


def test_private_data_in_notes_and_reasons_stops_publication_too(project, batch):
    put(project, batch, copy_of(batch, "first", "2026-12-23T02:00:00.000+00:00"))
    second = copy_of(batch, "second", "2026-12-23T03:00:00.000+00:00")
    put(project, batch, with_verdicts(second, ngay_le_SKILL_A_1="FAIL"))
    project.write(f"{RESULTS}/batches/first/replaced.md", "Lỗi do a@example.com báo.")
    review = {"run_id": "second", "fixes": [a_fix(fix="Hỏi b@example.com.")]}
    project.write(f"{RESULTS}/reviews.json", json.dumps(review))
    output = refused(project)
    assert f"data/{TINY}/run.json: email" in output and f"data/{TINY}/reviews.json: email" in output
    assert "@example.com" not in output


def test_a_refusal_leaves_the_site_that_is_there_alone(project, batch):
    put(project, batch)
    assert publish(project).returncode == 0
    before = {name: (project.root / "site" / name).read_bytes() for name in files_of(project.root / "site")}
    project.write(f"{RESULTS}/reviews.json", json.dumps({"run_id": "another"}))
    assert publish(project).returncode == 2
    after = {name: (project.root / "site" / name).read_bytes() for name in files_of(project.root / "site")}
    assert after == before


def test_scan_passes_a_published_site_and_fails_on_private_data_without_repeating_it(project, batch):
    put(project, batch)
    publish(project)
    clean = project.run("scan", "site")
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert f"{len(files_of(project.root / 'site'))} files" in clean.stdout
    project.write(f"site/data/{TINY}/reviews.json", r'{"written_by": "C:\\Users\\nguoikhac, a@example.com"}')
    found = project.run("scan", "site")
    assert found.returncode == 1
    assert f"data/{TINY}/reviews.json: email, home path" in found.stdout
    assert "nguoikhac" not in found.stdout and "example" not in found.stdout


def test_scan_of_a_folder_that_is_not_there_is_an_error(project):
    done = project.run("scan", "site")
    assert done.returncode == 2
    assert "no files" in done.stdout


def test_publish_check_tells_whether_the_site_is_what_publish_would_write(project, batch):
    put(project, batch)
    publish(project)
    same = project.run("publish", "--check")
    assert same.returncode == 0, same.stdout + same.stderr

    project.write("viewer/index.html", "<title>changed</title>")
    project.write("site/extra.txt", "x")
    stale = project.run("publish", "--check")
    assert stale.returncode == 1
    assert "extra.txt, index.html" in stale.stdout
    assert (project.root / "site" / "extra.txt").exists()
