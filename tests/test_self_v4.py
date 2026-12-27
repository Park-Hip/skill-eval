import json

import pytest
import self_claude
import self_project
import test_self_fix as fixing
from playwright.sync_api import expect
from preview import RETIRED
from test_self_run import GRADES, answers, done, opened, start

RAW = """async () => {
  const database = await new Promise((resolve, reject) => {
    const request = indexedDB.open('skill-eval-tu-cham', 1);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  const read = (name) => new Promise((resolve, reject) => {
    const request = database.transaction(name).objectStore(name).getAll();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  try {
    const [projects, runs, trials] = await Promise.all(['projects', 'runs', 'trials'].map(read));
    return { projects, runs, trials };
  } finally {
    database.close();
  }
}"""


def wait_until(page, condition, arg=None, timeout=10_000):
    assert page.evaluate(
        """async ([source, arg, timeout]) => {
          const check = eval(`(${source})`);
          const end = Date.now() + timeout;
          while (Date.now() < end) {
            if (await check(arg)) return true;
            await new Promise((resolve) => setTimeout(resolve, 25));
          }
          return false;
        }""",
        [condition, arg, timeout],
    ), "the condition never held"


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
def test_a_saved_example_keeps_its_old_score_and_names_its_scoring_version(retired_examples, mentor, example):
    page = mentor(example)
    expect(page.locator(".bc-card")).to_have_count(3)
    expected = ["97", "88", "66"] if example == "bao-gia" else ["91", "78", "44"]
    expect(page.locator(".bc-score > a")).to_have_text(expected)
    expect(page.locator(".legacy-scoring")).to_contain_text("Cách chấm cũ")
    before = page.evaluate(RAW)
    page.reload()
    expect(page.locator(".bc-score > a")).to_have_text(expected)
    expect(page.locator(".legacy-scoring")).to_contain_text("Cách chấm cũ")
    after = page.evaluate(RAW)
    assert after["runs"] == before["runs"]
    assert after["trials"] == before["trials"]
    assert after["runs"][0]["frozen"]["version"] == 3
    assert all("trace" not in one for one in after["trials"])


def test_opening_an_old_project_migrates_its_data_without_inventing_a_new_answer(mentor):
    project = self_project.situations_approved()
    page = mentor("tu-cham-buoc-3", project)
    found = page.evaluate(
        """async (id) => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          return store.readProject(id);
        }""",
        project["id"],
    )
    assert found["version"] == 4
    assert found["approved"]["contract"] == project["approved"]["contract"]
    assert found["approved"]["milestones"] is None
    assert found["approved"]["situations"] is None
    first = found["situations"][0]
    assert first["files"][0]["text"] == project["situations"][0]["data"]
    assert first["decision"] is None
    assert first["must_have"] == [
        {
            "id": "T5",
            "text": "Đơn đủ các mục",
            "check": {"name": "contains_all", "value": ["Từ ngày", "Đến ngày", "Lý do"]},
        }
    ]
    assert first["needs"] == []
    assert found["legacy"]["situations"][0]["answer"] == project["situations"][0]["answer"]
    assert "criteria" not in found
    assert "answer" not in first and "data" not in first and "ending" not in first
    page.reload()
    expect(page.locator("h1")).to_have_text("Độ phức tạp và tình huống")
    raw = page.evaluate(RAW)["projects"][0]
    assert raw == found


def test_the_legacy_bridge_freezes_its_own_approved_rubric_and_keeps_canonical_answers_unknown(mentor, page):
    opened(mentor, page, answers(), *GRADES)
    expect(page.locator(".renewal .legacy-scoring")).to_contain_text("Cách chấm cũ")
    start(page)
    done(page)
    before = page.evaluate(RAW)
    [project] = before["projects"]
    [run] = before["runs"]
    assert project["version"] == 4 and "criteria" not in project
    assert run["frozen"]["version"] == 3
    assert run["frozen"]["criteria"] == project["legacy"]["criteria"]
    assert all(run["frozen"]["approved"].values())
    assert project["approved"]["milestones"] is None
    assert project["approved"]["situations"] is None
    assert all(one["decision"] is None for one in project["situations"])
    page.get_by_role("link", name="Đọc kết luận ở bước 5").click()
    expect(page.locator(".legacy-scoring")).to_contain_text("Cách chấm cũ")
    page.reload()
    expect(page.locator(".bc-card")).to_have_count(2)
    after = page.evaluate(RAW)
    assert after["runs"] == before["runs"]
    assert after["trials"] == before["trials"]


def test_a_canonical_project_without_a_legacy_rubric_cannot_run_through_the_old_grader(mentor):
    page = mentor()
    project = page.evaluate(
        """async () => {
          const data = await import(new URL('tu-cham/project.js', document.baseURI));
          const project = data.emptyProject('Bài chấm mới');
          for (const name of data.PARTS) project.approved[name] = '2026-12-24';
          return project;
        }"""
    )
    page = mentor("tu-cham-buoc-4", project)
    expect(page.locator(".run-flag")).to_contain_text("Bài chấm còn thiếu chỗ để chấm")
    expect(page.get_by_role("button", name="Chạy thật", exact=True)).to_have_count(0)
    result = page.evaluate(
        """async (project) => {
          const run = await import(new URL('tu-cham/run.js', document.baseURI));
          try {
            await run.startRun(project);
            return null;
          } catch (error) {
            return error.say;
          }
        }""",
        project,
    )
    assert result.startswith("Bài chấm còn thiếu chỗ để chấm")
    assert page.evaluate(RAW)["runs"] == []


def test_migration_is_idempotent_and_preserves_bans_and_known_deterministic_checks(mentor):
    given = self_project.situations_approved()
    given["criteria"][4]["check"]["partial_within"] = 2
    found = mentor().evaluate(
        """async (given) => {
          const data = await import(new URL('tu-cham/project.js', document.baseURI));
          const once = data.upgraded(given);
          return { once, twice: data.upgraded(once), questions: data.ANSWER_QUESTIONS };
        }""",
        given,
    )
    assert found["once"] == found["twice"]
    assert found["once"]["legacy"] == given
    assert found["once"]["forbidden"][0]["name"] == given["criteria"][0]["name"]
    assert found["once"]["forbidden"][0]["levels"] == {
        "pass": given["criteria"][0]["levels"]["pass"],
        "fail": given["criteria"][0]["levels"]["fail"],
    }
    assert all(one["check"] is None for one in found["once"]["milestones"])
    assert "partial_within" not in found["once"]["situations"][0]["must_have"][0]["check"]
    assert [one["id"] for one in found["questions"]] == ["goal", "complete", "factual", "actionable"]


def test_the_score_facade_never_reads_v4_marks_with_the_legacy_formula(mentor):
    result = mentor().evaluate(
        """async () => {
          const score = await import(new URL('tu-cham/score.js', document.baseURI));
          try {
            score.scoreRun({ frozen: { version: 4 }, ways: [], situations: [], repeats: 3 }, []);
            return null;
          } catch (error) {
            return error.message;
          }
        }"""
    )
    assert result == "Chưa tính được điểm: chưa chốt có chấm câu Actionable hay không."


def test_actionable_is_undecided_in_old_data_and_is_added_once_to_a_stored_v4_project(mentor):
    found = mentor().evaluate(
        """async (given) => {
          const data = await import(new URL('tu-cham/project.js', document.baseURI));
          const migrated = data.upgraded(given);
          const { actionable, ...older } = migrated;
          const added = data.upgraded(older);
          return {
            migrated,
            created: data.emptyProject('Mới').actionable,
            added,
            again: data.upgraded(added),
            decided: data.upgraded({ ...older, actionable: false }).actionable,
            later: data.upgraded({ version: 5 }),
            part: data.partOf('actionable'),
          };
        }""",
        self_project.situations_approved(),
    )
    assert found["migrated"]["actionable"] is None and found["created"] is True
    assert found["added"] == found["again"] == found["migrated"]
    assert found["decided"] is False
    assert found["later"] == {"version": 5}
    assert found["part"] == "milestones"


@pytest.mark.parametrize("decided", [None, True, False])
def test_the_actionable_decision_survives_editing_and_stays_out_of_the_old_rubric(mentor, decided):
    page = mentor("tu-cham-buoc-3", self_project.situations_approved())
    found = page.evaluate(
        """async (decided) => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const data = await import(new URL('tu-cham/project.js', document.baseURI));
          const [project] = await store.listProjects();
          delete project.actionable;
          if (decided !== null) project.actionable = decided;
          await store.writeProject(project);
          const view = await store.readEditableProject(project.id);
          view.name = 'Tên mới';
          await store.writeProject(view);
          const stored = await store.readProject(project.id);
          return { stored, frozen: data.legacySnapshot(view) };
        }""",
        decided,
    )
    assert found["stored"]["name"] == "Tên mới"
    assert found["stored"]["actionable"] is decided
    assert "actionable" not in found["stored"]["legacy"]
    assert "actionable" not in found["frozen"]


def test_refreshing_an_edited_example_preserves_the_copied_run_links(retired_examples, mentor, page):
    mentor("bao-gia")
    mentor()
    page.get_by_role("button", name="Đổi tên Ví dụ: Chọn báo giá", exact=True).click()
    page.locator("dialog input").fill("Ví dụ đã sửa")
    page.locator("dialog").get_by_role("button", name="Lưu", exact=True).click()
    expect(page.locator(".projects .open")).to_have_text(["Ví dụ đã sửa"])
    newer = json.loads((RETIRED / "bao-gia.json").read_text(encoding="utf-8"))
    newer["project"]["updated_at"] = "2026-12-26T00:00:00.000Z"
    page.route(
        "**/data/vi-du/bao-gia.json",
        lambda route: route.fulfill(content_type="application/json", body=json.dumps(newer)),
    )
    mentor("bao-gia")
    expect(page.locator(".bc-card")).to_have_count(3)
    mentor()
    page.get_by_role("link", name="Ví dụ đã sửa (bản bạn đã sửa)", exact=True).click()
    raw = page.evaluate(RAW)
    copy = next(one for one in raw["projects"] if one["name"] == "Ví dụ đã sửa (bản bạn đã sửa)")
    own = [run for run in raw["runs"] if run["project"] == copy["id"]]
    assert len(own) == 1
    assert copy["legacy"]["locked"] == own[0]["id"]
    assert copy["ran"] == own[0]["id"]
    assert "sample" not in copy
    mentor("tu-cham-buoc-4")
    expect(page.locator(".run-done")).to_contain_text("Đã chạy xong 54 lượt.")
    page.reload()
    expect(page.locator(".run-done")).to_contain_text("Đã chạy xong 54 lượt.")


def test_a_copied_example_keeps_its_fix_runs_and_its_draft_on_the_copied_runs(retired_examples, mentor, page):
    mentor("bao-gia")
    page.evaluate(
        """async () => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const project = await store.readEditableProject('vi-du-bao-gia');
          const [full] = await store.listRuns(project.id);
          await store.updateRun({ ...full, id: 'chay-lai', kind: 'fix',
            started_at: '2026-12-26T00:00:00.000Z',
            frozen: { ...full.frozen, fix: { line: full.id, skill: 'a', base: full.id } } });
          project.fixing = { line: full.id, skill: 'a', base: 'chay-lai', run: 'chay-lai',
            text: 'Bản đang sửa' };
          project.updated_at = '2026-12-26T00:00:00.000Z';
          await store.writeProject(project);
        }"""
    )
    newer = json.loads((RETIRED / "bao-gia.json").read_text(encoding="utf-8"))
    newer["project"]["updated_at"] = "2026-12-27T00:00:00.000Z"
    page.route(
        "**/data/vi-du/bao-gia.json",
        lambda route: route.fulfill(content_type="application/json", body=json.dumps(newer)),
    )
    mentor("bao-gia")
    expect(page.locator(".bc-card")).to_have_count(3)
    raw = page.evaluate(RAW)
    copy = next(one for one in raw["projects"] if one["name"].endswith("(bản bạn đã sửa)"))
    own = {run["kind"]: run for run in raw["runs"] if run["project"] == copy["id"]}
    full, fix = own["full"]["id"], own["fix"]["id"]
    assert fix != "chay-lai" and full != newer["run"]["id"]
    assert own["fix"]["frozen"]["fix"] == {"line": full, "skill": "a", "base": full}
    for one in (copy, copy["legacy"]):
        assert (one["id"], one["ran"], one["read"]) == (copy["id"], full, full)
        assert one["fixing"] == {"line": full, "skill": "a", "base": fix, "run": fix, "text": "Bản đang sửa"}
        assert "sample" not in one
    assert copy["legacy"]["locked"] == full


def test_editing_a_situation_title_preserves_its_confirmed_canonical_answer(mentor):
    given = self_project.situations_approved()
    page = mentor("tu-cham-buoc-3", given)
    must_have = {"id": "H1", "text": "Ý đã được người dùng xác nhận.", "check": None}
    page.evaluate(
        """async ([id, item]) => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const project = await store.readProject(id);
          project.situations[0].must_have.push(item);
          project.situations[0].decision = { ending: 'K1', choice: 'Đơn phép' };
          await store.writeProject(project);
        }""",
        [given["id"], must_have],
    )
    mentor("tu-cham-buoc-3")
    page.locator("[data-situation] > summary").first.click()
    page.get_by_label("Tên tình huống", exact=True).first.fill("Tên mới")
    wait_until(
        page,
        """async (id) => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          return (await store.readProject(id)).situations[0].title === 'Tên mới';
        }""",
        given["id"],
    )
    stored = page.evaluate(RAW)["projects"][0]["situations"][0]
    assert must_have in stored["must_have"]
    assert stored["decision"] == {"ending": "K1", "choice": "Đơn phép"}
    projected = page.evaluate(
        """async (id) => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const data = await import(new URL('tu-cham/project.js', document.baseURI));
          const project = await store.readProject(id);
          const view = data.editingProject(project);
          view.situations[0].title = 'Tên mới tiếp';
          return data.storedProject(view).situations[0];
        }""",
        given["id"],
    )
    assert must_have in projected["must_have"]


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
def test_a_deep_link_to_an_old_answer_names_the_scoring_version(retired_examples, mentor, example):
    page = mentor(example)
    page.locator(".bc-score > a").first.click()
    expect(page.locator(".bc-answer .legacy-scoring")).to_have_text("Cách chấm cũ")
    page.reload()
    expect(page.locator(".bc-answer .legacy-scoring")).to_have_text("Cách chấm cũ")


@pytest.mark.parametrize("again", [False, True])
def test_a_pending_v4_run_cannot_resume_through_the_legacy_pipeline(mentor, page, again):
    self_claude.install(page, answers(), *GRADES)
    mentor("tu-cham-buoc-4", self_project.situations_approved())
    identifier = page.evaluate(
        """async () => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const [project] = await store.listProjects();
          const run = await store.createRun({ project: project.id, kind: 'full', frozen: project,
            ways: ['a'], situations: ['S1'], repeats: 1, elapsed: 0, stopped: null });
          await store.writeTrial({ id: 'S1/a/1', run: run.id, situation: 'S1', way: 'a', repeat: 1,
            state: 'waiting', answer: '', files: [], opened: null, marks: {}, calls: 0 });
          return run.id;
        }"""
    )
    before = page.evaluate(RAW)
    result = page.evaluate(
        """async ([id, again]) => {
          const run = await import(new URL('tu-cham/run.js', document.baseURI));
          try {
            await run.continueRun(id, { again });
            return null;
          } catch (error) {
            return error.say ?? error.message;
          }
        }""",
        [identifier, again],
    )
    assert result.startswith("Bài chấm còn thiếu chỗ để chấm")
    assert self_claude.calls(page) == []
    assert page.evaluate(RAW) == before


STORED_AFTER = """async ([given, prepared, edited]) => {
  const data = await import(new URL('tu-cham/project.js', document.baseURI));
  const project = data.upgraded(given);
  if (project.situations.length) Object.assign(project.situations[0], prepared);
  const view = data.editingProject(project);
  if (edited.situation) Object.assign(view.situations[0], edited.situation);
  if (edited.removed) view.criteria = view.criteria.filter((one) => one.id !== edited.removed);
  if (edited.added) view.criteria.push(edited.added);
  for (const [id, fields] of Object.entries(edited.criteria ?? {}))
    Object.assign(view.criteria.find((one) => one.id === id), fields);
  if (edited.requirement) view.contract.requirements.push(edited.requirement);
  return { before: project, after: data.storedProject(view) };
}"""

CONFIRMED = {"id": "H1", "text": "Ý đã được người dùng xác nhận.", "check": None}
DERIVED = {
    "id": "T5",
    "text": "Đơn đủ các mục",
    "check": {"name": "contains_all", "value": ["Từ ngày", "Đến ngày", "Lý do"]},
}
RENAMED = {**DERIVED, "text": "Đơn đủ mục"}


@pytest.mark.parametrize(
    ("edited", "must_have", "decided"),
    [
        ({"situation": {"title": "Tên mới"}}, [DERIVED, CONFIRMED], True),
        ({"situation": {"group": "boundary"}}, [DERIVED, CONFIRMED], True),
        ({"situation": {"level": "hard", "level_why": "Khó hơn."}}, [DERIVED, CONFIRMED], True),
        (
            {"situation": {"title": "Tên mới"}, "criteria": {"T1": {"name": "Khác"}}},
            [DERIVED, CONFIRMED],
            True,
        ),
        ({"criteria": {"T5": {"name": "Đơn đủ mục"}}}, [RENAMED, CONFIRMED], True),
        ({"criteria": {"T5": {"kind": "nice"}}}, [CONFIRMED], True),
        ({"situation": {"answer": "Đáp án khác."}}, [DERIVED], False),
        ({"situation": {"ending": "K2"}}, [], False),
    ],
)
def test_confirmed_items_last_as_long_as_the_answer_and_code_checks_follow_their_criterion(
    mentor, edited, must_have, decided
):
    decision = {"ending": "K1", "choice": "Đơn phép"}
    prepared = {"decision": decision, "must_have": [DERIVED, CONFIRMED]}
    given = self_project.situations_approved()
    found = mentor().evaluate(STORED_AFTER, [given, prepared, edited])["after"]["situations"][0]
    assert found["must_have"] == must_have
    assert found["decision"] == (decision if decided else None)


ADDED = {
    "id": "T9",
    "name": "Câu trả lời ngắn",
    "kind": "required",
    "check": {"name": "words_between", "value": [1, 50]},
}
COUNTED = {"id": "T9", "text": "Câu trả lời ngắn", "check": ADDED["check"]}
REWORDED = {**DERIVED, "text": "Câu người dùng tự viết lại."}


@pytest.mark.parametrize(
    ("kept", "edited", "must_have"),
    [
        ([DERIVED, CONFIRMED], {"added": ADDED}, [DERIVED, COUNTED, CONFIRMED]),
        ([DERIVED, CONFIRMED], {"removed": "T5"}, [CONFIRMED]),
        ([REWORDED, CONFIRMED], {"situation": {"title": "Tên mới"}}, [REWORDED, CONFIRMED]),
        ([REWORDED, CONFIRMED], {"criteria": {"T5": {"name": "Đơn đủ mục"}}}, [RENAMED, CONFIRMED]),
        ([CONFIRMED], {"situation": {"title": "Tên mới"}}, [CONFIRMED]),
        (
            [DERIVED, {**CONFIRMED, "id": "T9"}],
            {"added": ADDED},
            [DERIVED, COUNTED, {**CONFIRMED, "id": "T9-2"}],
        ),
    ],
)
def test_code_checks_and_confirmed_items_never_overwrite_or_duplicate_each_other(
    mentor, kept, edited, must_have
):
    prepared = {"decision": {"ending": "K1", "choice": "Đơn phép"}, "must_have": kept}
    given = self_project.situations_approved()
    found = mentor().evaluate(STORED_AFTER, [given, prepared, edited])["after"]["situations"][0]
    assert found["must_have"] == must_have


@pytest.mark.parametrize(
    ("data", "needs"),
    [(None, ["phep.txt", "lich.txt"]), ("Còn 3 ngày phép.", []), ("", [])],
)
def test_needed_files_never_name_a_file_the_situation_no_longer_has(mentor, data, needs):
    files = [{"path": "phep.txt", "text": "Còn 9 ngày."}, {"path": "lich.txt", "text": "Trống."}]
    prepared = {"files": files, "needs": ["phep.txt", "lich.txt"]}
    edited = {"title": "Tên mới"} if data is None else {"data": data}
    given = self_project.situations_approved()
    found = mentor().evaluate(STORED_AFTER, [given, prepared, {"situation": edited}])["after"]["situations"][
        0
    ]
    assert found["needs"] == needs
    assert found["files"] == (
        files if data is None else [{"path": "du-lieu.txt", "text": data}] if data else []
    )


def test_a_ban_added_to_the_contract_reaches_the_canonical_project(mentor):
    ban = {"id": "Y9", "text": "Không hứa ngày duyệt.", "kind": "forbidden"}
    found = mentor().evaluate(STORED_AFTER, [self_project.contract_approved(), {}, {"requirement": ban}])
    assert "Y9" not in [one["id"] for one in found["before"]["forbidden"]]
    assert found["after"]["forbidden"][-1] == {
        "id": "Y9",
        "name": "Không hứa ngày duyệt.",
        "from": "Y9",
        "levels": {"pass": "", "fail": ""},
    }


def test_the_old_grader_refuses_a_v4_project_before_any_model_call(mentor, page):
    self_claude.install(page, *GRADES)
    mentor("tu-cham-buoc-4", self_project.situations_approved())
    result = page.evaluate(
        """async () => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const grader = await import(new URL('tu-cham/grade.js', document.baseURI));
          const [project] = await store.listProjects();
          try {
            await grader.grade(project, project.situations[0], { answer: 'Đơn.', files: [] });
            return null;
          } catch (error) {
            return error.message;
          }
        }"""
    )
    assert result == "Cách chấm mới chưa sẵn sàng để chấm."
    assert self_claude.calls(page) == []


def serve_newer_example(page):
    newer = json.loads((RETIRED / "bao-gia.json").read_text(encoding="utf-8"))
    newer["project"]["updated_at"] = "2026-12-27T00:00:00.000Z"
    page.route(
        "**/data/vi-du/bao-gia.json",
        lambda route: route.fulfill(content_type="application/json", body=json.dumps(newer)),
    )


def test_a_fix_run_started_from_a_copied_example_belongs_to_the_copy(retired_examples, mentor, page):
    self_claude.install(page, *fixing.rules())
    mentor("bao-gia")
    mentor()
    page.get_by_role("button", name="Đổi tên Ví dụ: Chọn báo giá", exact=True).click()
    page.locator("dialog input").fill("Ví dụ đã sửa")
    page.locator("dialog").get_by_role("button", name="Lưu", exact=True).click()
    expect(page.locator(".projects .open")).to_have_text(["Ví dụ đã sửa"])
    serve_newer_example(page)
    mentor("bao-gia")
    expect(page.locator(".bc-card")).to_have_count(3)
    mentor()
    page.get_by_role("link", name="Ví dụ đã sửa (bản bạn đã sửa)", exact=True).click()
    fixing.open_editor(page)
    fixing.edit(page)
    fixing.go(page)
    wait_until(
        page,
        f"async () => (await ({RAW})()).runs.some((run) => run.kind === 'fix' && run.finished_at)",
        timeout=30_000,
    )
    raw = page.evaluate(RAW)
    copy = next(one for one in raw["projects"] if one["name"] == "Ví dụ đã sửa (bản bạn đã sửa)")
    [fix] = [run for run in raw["runs"] if run["kind"] == "fix"]
    assert fix["project"] == copy["id"]
    assert [run["kind"] for run in raw["runs"] if run["project"] == "vi-du-bao-gia"] == ["full"]
    fixing.result(page)
    page.reload()
    fixing.result(page)
    expect(page.locator(".fix-runs li")).to_have_count(2)


def test_an_untouched_example_reopens_on_its_report(retired_examples, mentor, page):
    mentor("bao-gia")
    expect(page.locator(".bc-card")).to_have_count(3)
    mentor()
    mentor("bao-gia")
    expect(page.locator(".bc-card")).to_have_count(3)
    assert page.url.endswith("#tu-cham-buoc-5")


def test_an_edited_example_reopens_on_the_step_that_needs_approval_again(retired_examples, mentor, page):
    mentor("bao-gia")
    expect(page.locator(".bc-card")).to_have_count(3)
    mentor("tu-cham-buoc-1")
    page.get_by_label("Mục tiêu").fill("Mục tiêu người dùng đã sửa.")
    page.locator("dialog").get_by_role("button", name="Sửa", exact=True).click()
    expect(page.locator("dialog")).to_have_count(0)
    page.get_by_label("Mục tiêu").fill("Mục tiêu người dùng đã sửa.")
    wait_until(
        page,
        f"async () => (await ({RAW})()).projects[0].legacy.contract.goal === 'Mục tiêu người dùng đã sửa.'",
    )
    mentor()
    mentor("bao-gia")
    expect(page.get_by_label("Mục tiêu")).to_have_value("Mục tiêu người dùng đã sửa.")
    assert page.url.endswith("#tu-cham-buoc-1")


def test_a_project_created_through_the_page_is_stored_in_the_version_4_shape(mentor):
    page = mentor()
    page.get_by_label("Tên bài chấm mới").fill("Bài chấm mới tinh")
    page.get_by_role("button", name="Tạo bài chấm").click()
    expect(page.get_by_label("Dán nội dung file SKILL.md")).to_be_visible()
    [project] = page.evaluate(RAW)["projects"]
    assert project["name"] == "Bài chấm mới tinh"
    assert project["version"] == 4
    assert project["forbidden"] == project["milestones"] == project["situations"] == []
    assert project["approved"] == {"contract": None, "milestones": None, "situations": None}
    assert project["lapsed"] == {}
    assert project["locked"] is None and project["ran"] is None
    assert "criteria" not in project
    assert "legacy" not in project and project["actionable"] is True
