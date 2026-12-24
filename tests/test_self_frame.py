import re

import pytest
import self_project
from playwright.sync_api import expect

PAGES = {
    "tu-cham-skill": "Skill của bạn",
    "tu-cham-buoc-1": "Đặc tả nghiệp vụ",
    "tu-cham-buoc-2": "Milestone và trách nhiệm",
    "tu-cham-buoc-3": "Độ phức tạp và tình huống",
    "tu-cham-buoc-4": "Bằng chứng và năm lớp",
    "tu-cham-buoc-5": "Kết luận và cải tiến",
}
STAGES = (
    "new_project",
    "contract_approved",
    "milestones_approved",
    "situations_approved",
    "locked",
)
GOAL = "Mục tiêu"
STEP_WITH_AI = """
export default {
  started: (project) => project.skills.length > 0,
  missing: () => [],
  draw: (ctx) =>
    `<button type="button" class="btn" data-act="draft">Soạn</button>${ctx.status("draft")}
     <input type="text" id="scratch" aria-label="Nháp" value="${esc(ctx.view.scratch ?? "")}">
     <p id="made">${esc(ctx.project.contract.evidence)}</p>`,
  input(ctx, element) {
    if (element.id === "scratch") ctx.view.scratch = element.value;
  },
  actions: {
    async draft(ctx) {
      const made = await ctx.task("draft", "AI đang soạn", async (signal) => {
        await new Promise((resolve) => setTimeout(resolve, window.wait));
        if (window.failWith) throw window.failWith;
        return "Bản nháp";
      });
      if (made === undefined) return;
      await ctx.change("contract", (project) => {
        project.contract.evidence = made;
      });
    },
  },
};
"""


def nav(page):
    return page.locator("#side nav a")


def status(page, name):
    return nav(page).filter(has_text=name).locator("small")


def statuses(page):
    return page.locator("#side nav a small")


def stored(page):
    return page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          return store.listProjects();
        }"""
    )


def fits(page):
    return page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def create(page, name):
    page.get_by_label("Tên bài chấm mới").fill(name)
    page.get_by_role("button", name="Tạo bài chấm").click()
    expect(page.locator("h1")).to_have_text("Skill của bạn")


@pytest.mark.parametrize("two_skills", [False, True])
@pytest.mark.parametrize("stage", STAGES[1:])
def test_every_reference_of_an_example_project_exists(stage, two_skills):
    project = getattr(self_project, stage)(two_skills)
    endings = {one["id"] for one in project["endings"]}
    milestones = {one["id"] for one in project["milestones"]}
    requirements = {one["id"] for one in project["contract"]["requirements"]}
    assert [one["id"] for one in project["skills"]] == (["a", "b"] if two_skills else ["a"])
    for milestone in project["milestones"]:
        assert set(milestone["endings"]) <= endings
        assert any(milestone["id"] in one["milestones"] for one in project["criteria"])
    for one in project["criteria"]:
        assert set(one["endings"]) <= endings
        assert set(one["milestones"]) <= milestones
        assert one["from"] is None or one["from"] in requirements
        assert (one["check"] is None) == (one["grade_by"] != "code")
        assert not (one["kind"] == "forbidden" and one["grade_by"] == "judge")
    for requirement in project["contract"]["requirements"]:
        if requirement["kind"] == "forbidden" and project["criteria"]:
            assert any(one["from"] == requirement["id"] for one in project["criteria"])
    assert all(one["ending"] in endings for one in project["situations"])


def test_the_full_example_project_covers_what_the_rules_need():
    project = self_project.situations_approved()
    assert len(project["situations"]) == 6
    assert {one["group"] for one in project["situations"]} == {
        "normal",
        "boundary",
        "violation",
        "missing",
        "no_valid",
    }
    assert 5 <= len(project["criteria"]) <= 9
    assert {one["grade_by"] for one in project["criteria"]} == {"code", "fact", "judge"}
    assert sum(1 for one in project["criteria"] if one["levels"]["partial"]) == 1


def test_the_first_screen_leads_to_a_new_project_with_five_steps(mentor):
    page = mentor("")
    expect(page.locator(".tasks h2")).to_have_count(2)
    page.get_by_role("link", name="Chấm skill của bạn").click()
    expect(page.locator("h1")).to_have_text("Chấm skill của bạn")
    expect(page.locator(".empty")).to_have_text("Chưa có bài chấm nào.")
    expect(page.get_by_role("button", name="Tạo bài chấm")).to_be_disabled()
    create(page, "Đơn <b>nghỉ</b>")
    expect(page).to_have_url(re.compile("#tu-cham-skill$"))
    expect(page.locator("#side .what b")).to_have_text("Đơn <b>nghỉ</b>")
    expect(page.locator("#side nav a b")).to_have_text(list(PAGES.values()))
    expect(page.locator("#side nav a .no")).to_have_text(["", "1", "2", "3", "4", "5"])
    expect(statuses(page)).to_have_text(["Chưa làm"] * 6)
    page.locator(".brand").click()
    expect(page.locator("h1")).to_have_text("Đánh giá skill")
    expect(page.locator("#side")).to_be_hidden()
    page.locator(".tasks a").first.click()
    expect(page.locator("#side nav a b")).to_have_text(["Kết luận", "Bằng chứng", "Cách chấm"])


def test_a_project_is_reopened_renamed_and_deleted(mentor):
    page = mentor()
    create(page, "Bài một")
    page.locator("#side .what a").click()
    create(page, "Bài hai")
    mentor()
    expect(page.locator(".projects .open")).to_have_text(["Bài hai", "Bài một"])
    page.get_by_role("link", name="Bài một").click()
    expect(page.locator("#side .what b")).to_have_text("Bài một")
    page.reload()
    expect(page.locator("#side .what b")).to_have_text("Bài một")

    mentor()
    page.get_by_role("button", name="Đổi tên Bài một").click()
    expect(page.locator("dialog input")).to_have_value("Bài một")
    page.locator("dialog input").fill("Đơn nghỉ")
    page.keyboard.press("Enter")
    expect(page.locator(".projects .open")).to_have_text(["Đơn nghỉ", "Bài hai"])

    page.get_by_role("button", name="Xóa Đơn nghỉ").click()
    expect(page.locator("dialog")).to_contain_text("sẽ mất hẳn")
    page.keyboard.press("Escape")
    expect(page.locator(".projects li")).to_have_count(2)
    page.get_by_role("button", name="Xóa Đơn nghỉ").click()
    page.locator("dialog").get_by_role("button", name="Xóa").click()
    expect(page.locator(".projects .open")).to_have_text(["Bài hai"])
    page.reload()
    expect(page.locator(".projects .open")).to_have_text(["Bài hai"])


def test_deleting_a_project_deletes_its_runs_and_trials(mentor):
    page = mentor("tu-cham", self_project.situations_approved())
    ids = page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          const ids = [];
          for (const project of ["bai-cham-mau", "khac"]) {
            const run = await store.createRun({ project, kind: "full", ways: ["a", "none"], repeats: 3 });
            await store.writeTrial({ id: "S1/a/1", run: run.id, state: "waiting" });
            await store.writeTrial({ id: "S1/a/1", run: run.id, state: "graded" });
            ids.push(run.id);
          }
          return ids;
        }"""
    )
    left = """async (ids) => {
      const store = await import(new URL("tu-cham/store.js", document.baseURI));
      const count = async (project, run) =>
        [(await store.listRuns(project)).length, (await store.readTrials(run)).map((one) => one.state)];
      return [await count("bai-cham-mau", ids[0]), await count("khac", ids[1])];
    }"""
    assert page.evaluate(left, ids) == [[1, ["graded"]], [1, ["graded"]]]
    mentor()
    page.get_by_role("button", name="Xóa Đơn xin nghỉ").click()
    page.locator("dialog").get_by_role("button", name="Xóa").click()
    expect(page.locator(".projects li")).to_have_count(0)
    assert page.evaluate(left, ids) == [[0, []], [1, ["graded"]]]


def test_typed_words_stay_after_a_reload_at_once(mentor):
    project = self_project.contract_approved()
    project["approved"]["contract"] = None
    page = mentor("tu-cham-buoc-1", project)
    page.get_by_label(GOAL).fill("Viết đơn nghỉ\nđúng quy định")
    expect(page.locator('[data-by="contract.goal"]')).to_have_text("AI soạn, bạn đã sửa")
    page.reload()
    expect(page.get_by_label(GOAL)).to_have_value("Viết đơn nghỉ\nđúng quy định")
    expect(page.locator('[data-by="contract.goal"]')).to_have_text("AI soạn, bạn đã sửa")


def test_editing_the_contract_of_a_locked_project_asks_and_then_lapses_all_after_it(mentor):
    page = mentor("tu-cham-buoc-1", self_project.locked())
    goal = page.get_by_label(GOAL)
    before = goal.input_value()
    goal.press("End")
    page.keyboard.type("x")
    expect(page.locator("dialog")).to_contain_text("phải chạy thật lại từ đầu")
    page.locator("dialog").get_by_role("button", name="Thôi").click()
    expect(page.locator("dialog")).to_have_count(0)
    expect(goal).to_have_value(before)
    expect(status(page, "Đặc tả")).to_have_text("Đã duyệt")

    page.keyboard.type("x")
    page.locator("dialog").get_by_role("button", name="Sửa").click()
    expect(page.locator("dialog")).to_have_count(0)
    expect(goal).to_be_focused()
    goal.press("End")
    page.keyboard.type(" Thêm.")
    expect(goal).to_have_value(before + " Thêm.")
    for name in ("Đặc tả", "Milestone", "Tình huống", "Bằng chứng"):
        expect(status(page, name)).to_have_text("Cần xem lại")
    page.wait_for_timeout(500)
    [kept] = stored(page)
    assert set(kept["approved"].values()) == {None}
    assert kept["contract"]["goal"] == before + " Thêm."
    assert (len(kept["milestones"]), len(kept["criteria"]), len(kept["situations"])) == (3, 8, 6)


def test_editing_a_situation_lapses_only_the_situations_and_the_run(mentor):
    page = mentor("tu-cham-buoc-3", self_project.locked())
    page.locator("[data-situation] > summary").first.click()
    page.get_by_label("Đáp án").first.press("End")
    page.keyboard.type("x")
    page.locator("dialog").get_by_role("button", name="Sửa").click()
    page.keyboard.type("y")
    expect(status(page, "Đặc tả")).to_have_text("Đã duyệt")
    expect(status(page, "Milestone")).to_have_text("Đã duyệt")
    expect(status(page, "Tình huống")).to_have_text("Cần xem lại")
    expect(status(page, "Bằng chứng")).to_have_text("Cần xem lại")


def test_the_approve_button_says_what_is_missing(mentor):
    page = mentor()
    create(page, "Trống")
    mentor("tu-cham-buoc-2")
    button = page.get_by_role("button", name="Duyệt milestone")
    expect(button).to_be_disabled()
    expect(page.locator(".bar-note")).to_have_text(
        "Còn thiếu: duyệt đặc tả nghiệp vụ, milestone, tiêu chí chấm"
    )


def test_approving_marks_the_step_and_offers_the_next(mentor):
    project = self_project.situations_approved()
    project["approved"] = dict.fromkeys(project["approved"])
    page = mentor("tu-cham-buoc-1", project)
    expect(status(page, "Đặc tả")).to_have_text("Đang làm")
    page.get_by_role("button", name="Duyệt đặc tả").focus()
    page.keyboard.press("Enter")
    expect(status(page, "Đặc tả")).to_have_text("Đã duyệt")
    expect(page.locator(".bar-done")).to_contain_text("Đã duyệt ngày")
    expect(page.get_by_role("link", name="Sang bước sau")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("h1")).to_have_text("Milestone và trách nhiệm")
    page.get_by_role("button", name="Duyệt milestone").click()
    page.get_by_role("link", name="Sang bước sau").click()
    page.get_by_role("button", name="Duyệt tình huống").click()
    expect(status(page, "Tình huống")).to_have_text("Đã duyệt")
    page.reload()
    expect(page.locator(".bar-done")).to_contain_text("Đã duyệt ngày")
    page.get_by_role("link", name="Sang bước sau").click()
    expect(page.locator("h1")).to_have_text("Bằng chứng và năm lớp")


def test_every_step_has_its_own_address_and_back_works(mentor):
    page = mentor("tu-cham-buoc-3", self_project.contract_approved())
    expect(page.locator("h1")).to_have_text("Độ phức tạp và tình huống")
    for place, name in PAGES.items():
        nav(page).filter(has_text=name).click()
        expect(page.locator("h1")).to_have_text(name)
        expect(page).to_have_url(re.compile(f"#{place}$"))
        expect(page.locator("#side nav [aria-current=page]")).to_have_attribute("href", f"#{place}")
    page.go_back()
    expect(page.locator("h1")).to_have_text("Bằng chứng và năm lớp")


@pytest.mark.parametrize("place", ["tu-cham-skill", "tu-cham-buoc-4", "tu-cham-la"])
def test_a_step_without_a_project_goes_to_the_start(mentor, place):
    page = mentor(place)
    expect(page.locator("h1")).to_have_text("Chấm skill của bạn")
    expect(page).to_have_url(re.compile("#tu-cham$"))


def test_outside_claude_the_project_can_be_read_and_edited(mentor):
    page = mentor("tu-cham-buoc-1", self_project.contract_approved())
    expect(page.locator(".flag")).to_contain_text("mở trang trên claude.ai")
    expect(page.get_by_label(GOAL)).to_be_editable()


def test_a_late_redraw_keeps_the_field_and_the_cursor(mentor):
    page = mentor()
    page.add_init_script(
        "window.claude = { use: () => new Promise((resolve) => setTimeout(() => resolve(null), 1500)) };"
    )
    project = self_project.contract_approved()
    project["approved"]["contract"] = None
    mentor("tu-cham-buoc-1", project)
    goal = page.get_by_label(GOAL)
    expect(page.locator(".flag")).to_have_count(0)
    goal.fill("abcdef")
    goal.evaluate("(box) => box.setSelectionRange(3, 3)")
    expect(page.locator(".flag")).to_have_count(1)
    expect(goal).to_be_focused()
    page.keyboard.type("X")
    expect(goal).to_have_value("abcXdef")


def test_a_browser_that_blocks_storage_still_works_and_says_so(mentor):
    page = mentor()
    page.add_init_script("indexedDB.open = () => { throw new DOMException('no', 'SecurityError'); };")
    mentor()
    expect(page.locator(".flag").first).to_contain_text("Đóng tab này thì bài chấm sẽ mất")
    create(page, "Tạm")
    expect(page.locator("#side .what b")).to_have_text("Tạm")
    nav(page).filter(has_text="Đặc tả").click()
    expect(page.locator(".flag").first).to_contain_text("Đóng tab này")
    page.locator("#side .what a").click()
    expect(page.locator(".projects .open")).to_have_text(["Tạm"])


@pytest.fixture
def step_with_ai(mentor):
    page = mentor()

    def replaced(route):
        real = route.fetch()
        body = real.text().replace("export default {", "const replaced = {") + STEP_WITH_AI
        route.fulfill(response=real, body=body)

    page.route(re.compile(r"/tu-cham/steps/skill\.js$"), replaced)
    page.add_init_script("window.wait = 1000; window.failWith = null;")
    mentor("tu-cham-skill", self_project.locked())
    return page


def test_an_ai_call_waits_and_its_result_is_asked_about_when_locked(step_with_ai):
    page = step_with_ai
    page.get_by_role("button", name="Soạn").click()
    expect(page.locator(".wait")).to_contain_text("AI đang soạn")
    page.get_by_label("Nháp").press_sequentially("đang gõ")
    expect(page.locator("dialog")).to_be_visible()
    page.locator("dialog").get_by_role("button", name="Sửa").click()
    expect(page.locator("#made")).to_have_text("Bản nháp")
    expect(page.locator(".wait")).to_have_count(0)
    expect(page.get_by_label("Nháp")).to_have_value("đang gõ")
    expect(status(page, "Đặc tả")).to_have_text("Cần xem lại")


def test_an_ai_call_can_be_stopped(step_with_ai):
    page = step_with_ai
    page.get_by_role("button", name="Soạn").click()
    page.get_by_role("button", name="Dừng").click()
    expect(page.locator(".wait")).to_have_count(0)
    page.wait_for_timeout(1300)
    expect(page.locator("dialog")).to_have_count(0)
    expect(page.locator("#made")).to_have_text("Câu trả lời và dữ liệu đi kèm.")


def test_a_failed_ai_call_leaves_a_line_that_can_be_closed(step_with_ai):
    page = step_with_ai
    page.evaluate("window.wait = 0; window.failWith = { code: 'session_expired' };")
    page.get_by_role("button", name="Soạn").click()
    expect(page.locator(".err")).to_contain_text("Phiên đăng nhập đã hết hạn")
    page.locator(".err").get_by_role("button", name="Đóng").click()
    expect(page.locator(".err")).to_have_count(0)


@pytest.mark.parametrize("width", [375, 768, 1440])
def test_every_page_fits(mentor, width):
    project = self_project.situations_approved(two_skills=True)
    project["name"] = "Một bài chấm có tên rất dài để thử xuống dòng trên màn hình hẹp của điện thoại"
    page = mentor("tu-cham", project)
    page.set_viewport_size({"width": width, "height": 812})
    assert fits(page)
    for place, name in PAGES.items():
        mentor(place)
        expect(page.locator("h1")).to_have_text(name)
        assert fits(page), place


def test_the_steps_open_from_one_button_on_a_phone(mentor):
    page = mentor("tu-cham-buoc-1", self_project.contract_approved())
    page.set_viewport_size({"width": 375, "height": 812})
    toggle = page.locator(".steps-toggle")
    expect(toggle).to_contain_text("Đặc tả nghiệp vụ")
    expect(toggle).to_contain_text("Đã duyệt")
    expect(nav(page).first).to_be_hidden()
    toggle.press("Enter")
    nav(page).filter(has_text="Tình huống").click()
    expect(page.locator("h1")).to_have_text("Độ phức tạp và tình huống")
    expect(nav(page).first).to_be_hidden()


def test_an_item_is_removed_with_the_record_of_who_wrote_it(mentor):
    project = self_project.contract_approved()
    project["written"] = {
        "contract.requirements.Y1.text": "ai",
        "contract.requirements.Y2.text": "ai_edited",
        "contract.goal": "ai",
    }
    found = mentor().evaluate(
        """async (project) => {
          const p = await import(new URL("tu-cham/project.js", document.baseURI));
          const paths = ["contract.requirements.Y1", "contract.requirements.Y2", "contract.goal", "contract"];
          const touched = paths.map((path) => p.touchedByMentor(project, path));
          p.removeItem(project, "contract.requirements", "Y2");
          const left = project.contract.requirements.map((one) => one.id);
          return { touched, left, written: project.written };
        }""",
        project,
    )
    assert found["touched"] == [False, True, False, True]
    assert found["left"] == ["Y1", "Y3", "Y4", "Y5"]
    assert found["written"] == {"contract.requirements.Y1.text": "ai", "contract.goal": "ai"}


def test_the_bottom_button_ends_where_the_content_ends(mentor):
    page = mentor("tu-cham-buoc-1", self_project.contract_approved())
    ends = page.evaluate(
        """[".step", ".bar .run"].map((one) => document.querySelector(one).getBoundingClientRect().right)"""
    )
    assert ends[0] == ends[1]


def test_a_part_that_cannot_be_drawn_says_so_and_leaves_the_rest_of_the_page(self_url, page):
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    project = self_project.milestones_approved()
    counted = next(one for one in project["criteria"] if one["check"])
    counted["check"] = {"name": "contains_all", "value": {"words": 3}, "partial_within": None}
    self_project.open_at(page, self_url, project, "tu-cham-buoc-2")
    expect(page.locator("main [role=alert]")).to_contain_text("Phần này không hiện được.")
    expect(page.locator(".milestones-item")).not_to_have_count(0)
    expect(page.locator("#side nav a")).to_have_count(6)
    assert failures


def test_a_part_that_cannot_be_opened_says_so_and_the_page_still_changes(self_url, page):
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    page.add_init_script("IDBObjectStore.prototype.index = () => { throw new Error('no index'); };")
    self_project.open_at(page, self_url, self_project.situations_approved(), "tu-cham-buoc-3")
    page.get_by_role("link", name="Sang bước sau").click()
    expect(page.locator("#main h1")).to_have_text("Bằng chứng và năm lớp")
    expect(page.locator("main [role=alert]")).to_contain_text("Phần này không hiện được.")
    assert any("no index" in one for one in failures)
