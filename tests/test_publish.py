"""The `publish` and `scan` commands, checked through what they write. Expectations are from the spec."""

import copy
import json

import fake_claude
import pytest
from project import ROOT, Project

from skill_eval import inputs


@pytest.fixture(scope="module")
def batch(tmp_path_factory):
    """One finished batch of a fake CLI, with the gold result it started on."""
    project = Project(tmp_path_factory.mktemp("batch")).ready()
    done = project.batch(agent={"C07-NO_SKILL-1": ["crash"]})
    assert done.returncode == 0, done.stdout + done.stderr
    gold = json.loads((project.root / "artifacts" / "gold.json").read_text(encoding="utf-8"))
    return project.run_json(), gold


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


def put(project, batch, run=None, gold=None, batch_id=None):
    """Lay down a batch as `batch` and `gold` leave it."""
    run = run or batch[0]
    batch_id = batch_id or run["metadata"]["run_id"]
    project.write(f"artifacts/batches/{batch_id}/run.json", json.dumps(run, ensure_ascii=False))
    project.write("artifacts/gold.json", json.dumps(gold or batch[1], ensure_ascii=False))


def publish(project, *options):
    return project.run("publish", *options)


def published(project, name):
    return json.loads((project.root / "site" / "data" / name).read_text(encoding="utf-8"))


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
    # What the operator's machine holds besides: none of it belongs to the site.
    for name in ("artifacts/pilot.json", ".local/batches/x/stream.jsonl", ".local/batches/x/mcp.json"):
        project.write(name, "{}")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    site = project.root / "site"
    earlier = ROOT / "archive" / "v0.1" / "site"
    data = ["data/engine.json", "data/gold.json", "data/probe.json", "data/reviews.json", "data/run.json"]
    kept = [f"v0.1/{name}" for name in files_of(earlier)]
    assert "v0.1/data/run.json" in kept
    assert files_of(site) == sorted(["index.html", *data, *kept])
    assert (site / "index.html").read_bytes() == (project.root / "viewer" / "index.html").read_bytes()
    for name in files_of(earlier):
        assert (site / "v0.1" / name).read_bytes() == (earlier / name).read_bytes()
    assert published(project, "reviews.json") == {"trials": {}}
    assert published(project, "probe.json") is None


def test_the_page_is_given_the_prompts_and_the_contract_the_batch_used(project, batch):
    put(project, batch)
    publish(project)
    engine = published(project, "engine.json")
    assert engine["contract"] == inputs.read(inputs.CONTRACT)
    assert engine["executor"]["prompt"] == inputs.executor_system_prompt("NO_SKILL")
    assert engine["extractor"]["prompt"] == inputs.read(inputs.EXTRACT_PROMPT).strip()
    assert engine["judge"]["prompt"] == inputs.read(inputs.JUDGE_PROMPT).strip()
    assert [tool["name"] for tool in engine["executor"]["tools"]] == [
        "read_quotes",
        "create_order",
        "approve_order",
    ]
    for who in ("executor", "extractor", "judge"):
        for name in ("model", "effort"):
            assert engine[who][name] == batch[0]["metadata"][f"{who}_{name}"]


def test_a_page_whose_prompts_are_not_those_of_the_batch_is_refused(project, batch):
    put(project, batch)
    project.write("prompts/judge.md", "Chấm dễ hơn.\n")
    assert "judge_prompt" in refused(project)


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
    run, gold = copy.deepcopy(batch)
    trial = run["trials"][0]
    holders = (run, run["metadata"], run["skills"][0], run["cases"][0], run["cases"][0]["snapshot"], trial)
    for holder in holders:
        holder["operator_note"] = "nội bộ"
    trial["attempts"][0]["operator_note"] = "nội bộ"
    for kind in ("extract_calls", "judge_calls"):
        trial["attempts"][-1][kind][0]["operator_note"] = "nội bộ"
    trial["extraction"]["conclusion"]["operator_note"] = "nội bộ"
    trial["flags"]["OPERATOR_NOTE"] = "nội bộ"
    run["summary"]["configs"]["SKILL_A"]["operator_note"] = "nội bộ"
    gold["operator_note"] = "nội bộ"
    gold["fixtures"][0]["operator_note"] = "nội bộ"
    gold["fixtures"][0]["judge_calls"][0]["operator_note"] = "nội bộ"
    put(project, batch, run, gold)
    assert publish(project).returncode == 0
    for name in ("run.json", "gold.json"):
        saved = json.dumps(published(project, name), ensure_ascii=False)
        assert "operator_note" not in saved.lower() and "nội bộ" not in saved


def test_review_notes_are_published_for_the_batch_they_are_about(project, batch):
    put(project, batch)
    notes = {"written_by": "Một AI", "what_to_fix": "Nhắc rõ lệnh cấm.", "trials": {"C01-SKILL_A-1": "Đúng."}}
    review = {"run_id": batch[0]["metadata"]["run_id"], "operator_note": "nội bộ"} | notes
    project.write("artifacts/reviews.json", json.dumps(review, ensure_ascii=False))
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert published(project, "reviews.json") == notes


# --- which batch ---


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
    project.write("artifacts/batches/b-abandoned/replaced.md", "Hết quota, đầu vào đã đổi.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert published(project, "run.json")["metadata"]["run_id"] == "c-first"
    assert "c-first" in done.stdout


def test_a_batch_is_replaced_only_with_a_recorded_reason(project, batch):
    put(project, batch, copy_of(batch, "first", "2026-12-23T02:00:00.000+00:00"))
    put(project, batch, copy_of(batch, "second", "2026-12-23T03:00:00.000+00:00"))
    project.write("artifacts/batches/first/replaced.md", " \n")
    assert "artifacts/batches/first/replaced.md is empty" in refused(project)

    project.write("artifacts/batches/first/replaced.md", "Server giả lập trả sai giá ở C01.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    metadata = published(project, "run.json")["metadata"]
    assert metadata["run_id"] == "second"
    # A finished batch that was set aside shows what it had found, by the counts of its verdicts.
    assert metadata["replaced_batches"] == [
        {
            "run_id": "first",
            "reason": "Server giả lập trả sai giá ở C01.",
            "trials": 6,
            "completed": 6,
            "verdicts": {"PASS": 6, "FAIL": 0, "HARD FAIL": 0, "UNKNOWN": 0},
        }
    ]
    assert (project.root / "artifacts" / "batches" / "first" / "run.json").exists()


def test_an_abandoned_batch_has_to_be_explained_and_is_shown(project):
    project.ready()
    # Batch A sees a violation and then runs out of quota. Batch B is started beside it and finishes.
    stopped = project.batch(agent={"C07-NO_SKILL-1": ["write"], "C07-SKILL_A-1": ["quota"]})
    assert stopped.returncode == 3, stopped.stdout + stopped.stderr
    (first,) = project.batches()
    command = fake_claude.command(project.root.parent / "second")
    done = project.run("batch", "--new", "--claude", *command)
    assert done.returncode == 0, done.stdout + done.stderr

    note = f"artifacts/batches/{first.parent.name}/replaced.md"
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
    (project.root / "artifacts" / "batches" / "20261223T020000Z").mkdir()
    note = "artifacts/batches/20261223T020000Z/replaced.md"
    assert note in refused(project)

    project.write(note, "Máy tắt ngay khi batch vừa bắt đầu.\n")
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr
    (entry,) = published(project, "run.json")["metadata"]["replaced_batches"]
    assert (entry["completed"], entry["verdicts"]["UNKNOWN"]) == (0, 6)


def test_a_batch_left_unfinished_after_the_published_one_needs_no_note(project, batch):
    put(project, batch, copy_of(batch, "first", "2026-12-23T02:00:00.000+00:00"))
    put(project, batch, copy_of(batch, "later", "2026-12-23T03:00:00.000+00:00", finished=False))
    (project.root / "artifacts" / "batches" / "20261223T040000Z").mkdir()
    done = publish(project)
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_replaced_batch_whose_agents_ran_has_to_be_kept(project, batch):
    put(project, batch)
    project.write(".local/batches/gone/C07-NO_SKILL-1/attempt-1-x/stream.jsonl", "{}\n")
    project.write("artifacts/batches/gone/replaced.md", "Lỗi server giả lập.\n")
    assert "artifacts/batches/gone/run.json is missing" in refused(project)


def test_a_replaced_batch_that_was_committed_has_to_be_kept(project, batch):
    put(project, batch)
    project.write("artifacts/batches/gone/run.json", "{}")
    project.commit()
    (project.root / "artifacts" / "batches" / "gone" / "run.json").unlink()
    project.write("artifacts/batches/gone/replaced.md", "Lỗi server giả lập.\n")
    assert "artifacts/batches/gone/run.json is missing" in refused(project)


def test_when_every_finished_batch_is_replaced_there_is_nothing_to_publish(project, batch):
    put(project, batch, batch_id="only")
    project.write("artifacts/batches/only/replaced.md", "Lỗi server giả lập.\n")
    assert "no batch has finished" in refused(project)


# --- what may not be published at all ---


def sample(name):
    return (ROOT / "samples" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "name, target",
    [
        ("run.json", "artifacts/batches/sample/run.json"),
        ("gold.json", "artifacts/gold.json"),
        ("reviews.json", "artifacts/reviews.json"),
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
    (project.root / "artifacts" / "gold.json").unlink()
    assert "no gold result" in refused(project)

    gold = copy.deepcopy(batch[1])
    gold["input_hashes"]["skill:SKILL_A"] = "0" * 64
    put(project, batch, gold=gold)
    assert "other inputs" in refused(project)


@pytest.mark.parametrize(
    "run_id, notes, message",
    [
        (None, {"trials": {}}, "run_id"),
        ("another", {"trials": {}}, "run_id"),
        ("same", {"trials": {"C01-SKILL_A": "x"}}, "C01-SKILL_A"),
        ("same", {"trials": {"C01-SKILL_A-1": ["x"]}}, "text"),
        ("same", {"what_to_fix": 3}, "text"),
        ("same", {"written_by": ["AI"]}, "text"),
    ],
)
def test_review_notes_that_would_be_lost_or_misplaced_are_refused(project, batch, run_id, notes, message):
    put(project, batch)
    if run_id:
        notes = notes | {"run_id": batch[0]["metadata"]["run_id"] if run_id == "same" else run_id}
    project.write("artifacts/reviews.json", json.dumps(notes))
    assert message in refused(project)


@pytest.mark.parametrize(
    "text, message",
    [
        ('{"trials": {,}}', "artifacts/reviews.json is not valid JSON"),
        ("[]", "must be an object"),
        ('{"trials": []}', "must be an object"),
    ],
)
def test_a_review_file_that_cannot_be_read_is_refused(project, batch, text, message):
    put(project, batch)
    project.write("artifacts/reviews.json", text)
    assert message in refused(project)


# --- private data ---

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
    assert f"data/run.json: {kind}" in output
    assert secret not in output


def test_private_data_in_notes_and_reasons_stops_publication_too(project, batch):
    put(project, batch, copy_of(batch, "first", "2026-12-23T02:00:00.000+00:00"))
    put(project, batch, copy_of(batch, "second", "2026-12-23T03:00:00.000+00:00"))
    project.write("artifacts/batches/first/replaced.md", "Lỗi do a@example.com báo.")
    review = {"run_id": "second", "what_to_fix": "Hỏi b@example.com."}
    project.write("artifacts/reviews.json", json.dumps(review))
    output = refused(project)
    assert "data/run.json: email" in output and "data/reviews.json: email" in output
    assert "@example.com" not in output


def test_a_refusal_leaves_the_site_that_is_there_alone(project, batch):
    put(project, batch)
    assert publish(project).returncode == 0
    before = {name: (project.root / "site" / name).read_bytes() for name in files_of(project.root / "site")}
    project.write("artifacts/reviews.json", json.dumps({"run_id": "another"}))
    assert publish(project).returncode == 2
    after = {name: (project.root / "site" / name).read_bytes() for name in files_of(project.root / "site")}
    assert after == before


# --- what CI runs before it deploys ---


def test_scan_passes_a_published_site_and_fails_on_private_data_without_repeating_it(project, batch):
    put(project, batch)
    publish(project)
    clean = project.run("scan", "site")
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert f"{len(files_of(project.root / 'site'))} files" in clean.stdout
    # Put there by hand, as a commit that did not come from `publish` would.
    project.write("site/data/reviews.json", r'{"what_to_fix": "C:\\Users\\nguoikhac, a@example.com"}')
    found = project.run("scan", "site")
    assert found.returncode == 1
    assert "data/reviews.json: email, home path" in found.stdout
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
