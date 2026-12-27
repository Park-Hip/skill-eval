import copy
import re

import pytest
import self_claude
import self_project
import self_v4_project
from playwright.sync_api import expect
from self_claude import calls
from self_v4_project import runnable
from self_whole import BOUNDARY, FRAME_V4, HOSTILE, REAL, SITUATIONS_V4, rules

STORED = """async () => {
  const store = await import(new URL("tu-cham/store.js", document.baseURI));
  const [project] = await store.listEditableProjects();
  return project;
}"""
READY = """async () => {
  const load = (name) => import(new URL(`tu-cham/${name}.js`, document.baseURI));
  const [store, project] = await Promise.all([load("store"), load("project")]);
  const [one] = await store.listEditableProjects();
  return project.runnableV4(one);
}"""


def stored(page):
    page.wait_for_timeout(50)
    return page.evaluate(STORED)


def written(situations=2):
    project = runnable(situations)
    for one in project["milestones"]:
        one.update(duty="Đọc số liệu trước khi trả lời.", outside="Không")
    project["contract"] = copy.deepcopy(self_project.CONTRACT)
    for ban, requirement in zip(project["forbidden"], ("Y1", "Y2"), strict=True):
        ban["from"] = requirement
    return project


def unapproved(*parts, **more):
    project = written() | more
    project["approved"] |= dict.fromkeys(parts)
    return project


def before_situations():
    project = unapproved("situations", situations=[], endings=copy.deepcopy(self_project.ENDINGS))
    project["milestones"] = [
        one | {"endings": ["K1"] if one["check"]["name"] == "sums" else self_project.ALL_ENDINGS}
        for one in project["milestones"]
    ]
    return project


def opened(page, number=1):
    page.locator(f"#situations-S{number}-head").click()
    return page.locator(f"#situations-S{number}")


def test_a_new_project_uses_the_new_scoring_from_the_start(mentor, page):
    mentor("tu-cham")
    page.get_by_label("Tên bài chấm mới").fill("Bài mới")
    page.get_by_role("button", name="Tạo bài chấm").click()
    expect(page.locator("#skill-text")).to_be_visible()
    project = stored(page)
    assert project["version"] == 4
    assert "legacy" not in project and "criteria" not in project
    assert project["forbidden"] == [] and project["actionable"] is True


def test_the_ai_drafts_milestones_and_bans_and_not_criteria(mentor, page):
    self_claude.install(page, *rules())
    project = unapproved("milestones", "situations", milestones=[], forbidden=[], endings=[], situations=[])
    mentor("tu-cham-buoc-2", project)
    page.get_by_role("button", name="AI soạn bản nháp").click()
    expect(page.locator(".milestones-item")).to_have_count(3)
    assert [FRAME_V4 in one["prompt"] for one in calls(page)] == [True]
    found = stored(page)
    assert [one["check"]["name"] for one in found["milestones"]] == ["opened_all", "judge", "sums"]
    assert [one["from"] for one in found["forbidden"]] == ["Y1", "Y2"]
    assert found["actionable"] is True
    expect(page.locator("#main")).not_to_contain_text("Tiêu chí chấm")
    page.get_by_role("button", name="Duyệt milestone").click()
    expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")


def test_a_ban_in_the_contract_must_be_taken_over_before_approving(mentor, page):
    project = unapproved("milestones")
    project["forbidden"].pop()
    mentor("tu-cham-buoc-2", project)
    approve = page.get_by_role("button", name="Duyệt milestone")
    expect(approve).to_be_disabled()
    expect(page.locator("#bar-note")).to_contain_text("Không tự đặt ra số ngày phép còn lại")
    page.get_by_role("button", name="Thêm điều cấm này").click()
    expect(page.locator("[id^=bans-item-]")).to_have_count(2)
    expect(approve).to_be_enabled()
    assert stored(page)["forbidden"][1]["from"] == "Y2"


def test_the_next_action_question_is_on_and_can_be_turned_off(mentor, page):
    mentor("tu-cham-buoc-2", unapproved("milestones"))
    expect(page.locator("#bans-actionable")).to_be_checked()
    expect(page.get_by_role("button", name="Duyệt milestone")).to_be_enabled()
    page.locator("#bans-actionable").uncheck()
    page.reload()
    expect(page.locator("#bans-actionable")).not_to_be_checked()
    assert stored(page)["actionable"] is False


def test_a_milestone_can_leave_the_part_of_people_empty(mentor, page):
    project = unapproved("milestones")
    project["milestones"][0]["outside"] = ""
    mentor("tu-cham-buoc-2", project)
    expect(page.get_by_role("button", name="Duyệt milestone")).to_be_enabled()


@pytest.mark.parametrize("sample", ["bao-gia", "phong-van"])
def test_a_built_in_example_moves_to_the_new_scoring_and_only_needs_approving(
    retired_examples, mentor, page, sample
):
    self_claude.install(page, *rules())
    mentor("tu-cham")
    page.goto(f"{mentor.url}#{sample}")
    expect(page).to_have_url(re.compile("#tu-cham-buoc-5$"))
    page.evaluate("location.hash = 'tu-cham-buoc-2'")
    page.get_by_role("button", name="Chuyển sang cách chấm mới").click()
    page.locator("dialog").get_by_role("button", name="Chuyển").click()
    expect(page.locator(".renewal")).to_have_count(0)
    for part in ("Duyệt milestone", "Duyệt tình huống"):
        page.get_by_role("button", name=part).click()
        page.get_by_role("link", name="Sang bước sau").click()
    expect(page.get_by_role("button", name="Chạy thật")).to_be_enabled()


def test_bans_can_be_added_named_and_dropped(mentor, page):
    mentor("tu-cham-buoc-2", unapproved("milestones"))
    page.get_by_role("button", name="Thêm điều cấm").click()
    box = page.locator("#bans-item-C3")
    expect(box).to_have_attribute("open", "")
    expect(page.locator("#bar-note")).to_contain_text("tên của một điều cấm")
    box.get_by_label("Điều cấm", exact=True).fill("Không chê đồng nghiệp")
    expect(box.locator("summary")).to_contain_text("Không chê đồng nghiệp")
    box.get_by_label(re.compile("^Phạm khi")).fill("Có lời chê.")
    page.wait_for_timeout(600)
    found = stored(page)["forbidden"][2]
    assert (found["name"], found["levels"]["fail"], found["from"]) == (
        "Không chê đồng nghiệp",
        "Có lời chê.",
        None,
    )
    box.get_by_role("button", name="Bỏ điều cấm này").click()
    page.locator("dialog").get_by_role("button", name="Bỏ", exact=True).click()
    expect(page.locator("[id^=bans-item-]")).to_have_count(2)


def test_changing_how_a_milestone_is_checked_says_what_step_three_needs(mentor, page):
    mentor("tu-cham-buoc-2", unapproved("milestones", "situations"))
    page.locator("#milestones-item-M3 > summary").click()
    page.locator("#milestones-M3-check").select_option("opened_all")
    expect(page.locator("#milestones-item-M3 .milestones-how")).to_contain_text("ở bước 3")
    assert stored(page)["milestones"][2]["check"] == {"name": "opened_all"}


def test_every_file_must_be_opened_until_the_mentor_says_otherwise(mentor, page):
    project = unapproved("milestones", "situations")
    project["milestones"][0]["check"] = {"name": "judge"}
    for one in project["situations"]:
        one["needs"] = []
    mentor("tu-cham-buoc-2", project)
    page.locator("#milestones-item-M1 > summary").click()
    page.locator("#milestones-M1-check").select_option("opened_all")
    expect(page.locator("#milestones-item-M1 .milestones-how")).to_contain_text("mọi file")
    assert [one["needs"] for one in stored(page)["situations"]] == [["phep.txt", "don.txt"]] * 2


def test_the_ai_drafts_situations_with_files_and_keeps_the_data_of_the_mentor(mentor, page):
    self_claude.install(page, *rules())
    mentor("tu-cham-buoc-3", before_situations())
    for number, one in enumerate(REAL):
        page.locator(f"#situations-request-{number}-prompt").fill(one[4])
        page.locator(f"#situations-request-{number}-data").fill(one[5])
    page.get_by_role("button", name="Soạn sáu tình huống").click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    assert [SITUATIONS_V4 in one["prompt"] for one in calls(page)] == [True]
    found = stored(page)["situations"]
    assert [one["files"][0]["text"] for one in found[:2]] == [one[5] for one in REAL]
    assert found[1]["prompt"] == BOUNDARY
    assert found[0]["needs"] == ["du-lieu.txt"] and found[0]["sums"][0]["items"][0]["value"] == 9
    assert found[1]["sums"] is None
    assert not any("answer" in one or "data" in one for one in found)
    expect(page.locator(".situations-broken")).to_have_count(0)


def test_renaming_a_file_follows_it_everywhere(mentor, page):
    mentor("tu-cham-buoc-3", unapproved("situations"))
    box = opened(page)
    name = box.get_by_label("Tên file 1")
    name.fill("so-ngay.txt")
    name.press("Tab")
    expect(box.locator("[data-needs]")).to_contain_text("so-ngay.txt")
    expect(box.locator("[data-needs] input").first).to_be_checked()
    found = stored(page)["situations"][0]
    assert found["files"][0]["path"] == "so-ngay.txt" and found["needs"] == ["so-ngay.txt"]
    assert [one["path"] for one in found["sums"][0]["items"]] == ["so-ngay.txt", "don.txt"]
    expect(box.locator("[data-lacking]")).to_be_empty()


def test_two_files_with_one_name_block_the_approval(mentor, page):
    mentor("tu-cham-buoc-3", unapproved("situations"))
    box = opened(page)
    name = box.get_by_label("Tên file 2")
    name.fill("phep.txt")
    name.press("Tab")
    expect(box.locator("[data-lacking]")).to_contain_text("tên file không trùng nhau")
    expect(page.get_by_role("button", name="Duyệt tình huống")).to_be_disabled()


def test_files_can_be_added_and_dropped(mentor, page):
    mentor("tu-cham-buoc-3", unapproved("situations"))
    box = opened(page)
    box.get_by_role("button", name="Thêm file").click()
    expect(box.get_by_label("Tên file 3")).to_be_focused()
    expect(box.locator("[data-lacking]")).to_contain_text("nội dung file")
    box.get_by_label("Nội dung file 3").fill("Lịch nhóm trống.")
    expect(box.locator("[data-lacking]")).to_be_empty()
    box.get_by_role("button", name="Bỏ file 1").click()
    page.locator("dialog").get_by_role("button", name="Bỏ", exact=True).click()
    expect(box.locator(".part-file")).to_have_count(2)
    found = stored(page)
    first = found["situations"][0]
    assert [one["path"] for one in first["files"]] == ["don.txt", "file-1.txt"]
    assert first["needs"] == ["don.txt", "file-1.txt"]
    assert found["written"]["situations.S1.files.1.text"] == "mentor"
    expect(box.locator("[data-lacking]")).to_contain_text("các số của phép cộng")


def test_must_have_ideas_can_be_added_and_dropped(mentor, page):
    mentor("tu-cham-buoc-3", unapproved("situations"))
    box = opened(page)
    box.get_by_role("button", name="Thêm ý").click()
    idea = box.get_by_label("Ý phải có 3", exact=True)
    expect(idea).to_be_focused()
    expect(box.locator("[data-lacking]")).to_contain_text("ý phải có")
    idea.fill("Ghi tên chị Mai.")
    expect(box.locator("[data-lacking]")).to_be_empty()
    box.get_by_role("button", name="Bỏ ý phải có 1").click()
    expect(box.locator(".part-top textarea")).to_have_count(2)
    page.wait_for_timeout(600)
    assert [one["text"] for one in stored(page)["situations"][0]["must_have"]] == [
        "Có chữ Lý do",
        "Ghi tên chị Mai.",
    ]


@pytest.mark.parametrize(
    ("typed", "value"),
    [("9.500", 9500), ("1,5", 1.5), ("1.234,5", 1234.5), ("12 000", 12000), ("-3", -3), ("0.5", 0.5)],
)
def test_a_number_can_be_typed_the_vietnamese_way(mentor, page, typed, value):
    project = unapproved("situations")
    project["situations"][0]["files"][0]["text"] = f"Còn {typed} ngày."
    project["situations"][0]["sums"][0]["items"][0]["quote"] = f"Còn {typed} ngày."
    mentor("tu-cham-buoc-3", project)
    box = opened(page)
    box.get_by_label("Giá trị").first.fill(typed)
    expect(box.locator("[data-lack]").first).to_be_empty()
    page.wait_for_timeout(600)
    assert stored(page)["situations"][0]["sums"][0]["items"][0]["value"] == value


def test_a_figure_that_is_not_in_its_file_is_pointed_at_where_it_is_typed(mentor, page):
    mentor("tu-cham-buoc-3", unapproved("situations"))
    box = opened(page)
    note = box.locator("[data-lack]").first
    expect(note).to_be_empty()
    box.get_by_label("Đoạn có số này").first.fill("Còn 10 ngày phép.")
    expect(note).to_contain_text("Không thấy đoạn này trong file")
    expect(page.get_by_role("button", name="Duyệt tình huống")).to_be_disabled()
    box.get_by_label("Giá trị").first.fill("chín")
    expect(note).to_contain_text("Ghi một con số")
    box.get_by_label("Giá trị").first.fill("9")
    box.get_by_label("Đoạn có số này").first.fill("Còn 9 ngày")
    expect(note).to_be_empty()
    expect(box.locator("[data-total]")).to_have_text("Tổng: 13")


def test_sums_and_figures_can_be_added_and_dropped(mentor, page):
    mentor("tu-cham-buoc-3", unapproved("situations"))
    box = opened(page)
    box.get_by_role("button", name="Thêm phép cộng").click()
    expect(box.get_by_label("Tên phép cộng 2")).to_be_focused()
    expect(box.locator("[data-lacking]")).to_contain_text("các số của phép cộng")
    box.get_by_role("button", name="Thêm số").first.click()
    expect(box.locator(".part-sum").first.locator(".figure")).to_have_count(3)
    expect(box.locator(".part-sum").first.get_by_label("Số này là gì").nth(2)).to_be_focused()
    box.get_by_role("button", name="Bỏ số 3").click()
    box.get_by_role("button", name="Bỏ phép cộng 2").click()
    expect(box.locator("[data-lacking]")).to_be_empty()
    assert stored(page)["situations"][0]["sums"] == self_v4_project.situation(1)["sums"]


def test_a_finished_project_can_be_approved_and_run(mentor, page):
    self_claude.install(page, *rules())
    mentor("tu-cham-buoc-3", unapproved("situations", situations=written(6)["situations"]))
    for number in range(1, 7):
        opened(page, number)
        expect(page.locator(f"#situations-S{number} .situations-state")).to_have_text("Đã mở")
    page.get_by_role("button", name="Duyệt tình huống").click()
    expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")
    assert page.evaluate(READY) is True
    page.get_by_role("link", name="Sang bước sau").click()
    expect(page.get_by_role("button", name="Chạy thật")).to_be_enabled()


def test_an_old_project_moves_to_the_new_scoring_and_keeps_its_content(mentor, page):
    old = self_project.situations_approved()
    old["written"]["situations.S1.data"] = "mentor"
    old["written"]["situations.S1.answer"] = "ai_edited"
    mentor("tu-cham-buoc-4", old)
    page.get_by_role("button", name="Chuyển sang cách chấm mới").click()
    page.locator("dialog").get_by_role("button", name="Thôi").click()
    expect(page.locator(".renewal")).to_be_visible()
    assert "legacy" in page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          return Object.keys((await store.listProjects())[0]);
        }"""
    )
    page.get_by_role("button", name="Chuyển sang cách chấm mới").click()
    page.locator("dialog").get_by_role("button", name="Chuyển").click()
    expect(page).to_have_url(re.compile("#tu-cham-buoc-2$"))
    expect(page.locator(".renewal")).to_have_count(0)
    expect(page.locator("[id^=bans-item-]")).to_have_count(2)
    project = stored(page)
    assert "legacy" not in project and "criteria" not in project
    assert project["approved"]["contract"] and not project["approved"]["milestones"]
    assert not project["approved"]["situations"] and project["locked"] is None
    first = project["situations"][0]
    assert first["files"][0]["text"] == old["situations"][0]["data"]
    assert first["must_have"][0]["text"] == old["situations"][0]["answer"]
    assert first["decision"] == {"ending": "K1", "choice": ""}
    assert project["written"]["situations.S1.files.0.text"] == "mentor"
    assert project["written"][f"situations.S1.must_have.{first['must_have'][0]['id']}.text"] == "ai_edited"
    page.reload()
    expect(page.locator(".milestones-item")).to_have_count(3)
    expect(page.locator(".renewal")).to_have_count(0)


def test_pasted_text_shows_only_as_text_on_the_new_forms(mentor, page):
    project = unapproved("milestones", "situations")
    project["forbidden"][0]["name"] = HOSTILE
    project["milestones"][0]["name"] = HOSTILE
    project["endings"][0]["name"] = HOSTILE
    first = project["situations"][0]
    first["title"] = HOSTILE
    first["files"][0] = {"path": HOSTILE, "text": HOSTILE}
    first["needs"] = [HOSTILE]
    first["must_have"][0]["text"] = HOSTILE
    first["sums"][0]["name"] = HOSTILE
    first["sums"][0]["items"][0] = {"name": HOSTILE, "value": HOSTILE, "path": HOSTILE, "quote": HOSTILE}
    mentor("tu-cham-buoc-2", project)
    for step in ("tu-cham-buoc-2", "tu-cham-buoc-3"):
        page.evaluate("(route) => (location.hash = route)", step)
        expect(
            page.locator(f"[data-part={'milestones' if step[-1] == '2' else 'situations'}]").first
        ).to_be_attached()
        page.evaluate("document.querySelectorAll('#app details').forEach((one) => (one.open = true))")
        assert page.evaluate("window.pwned ?? null") is None
        assert page.locator("#main img, #main script").count() == 0
        for width in (375, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            wider = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert wider <= 0, (step, width, wider)
    expect(page.get_by_label("Tên file 1").first).to_have_value(HOSTILE)


def test_drafting_one_situation_again_keeps_the_question_and_the_data_of_the_mentor(mentor, page):
    self_claude.install(page, *rules())
    mentor("tu-cham-buoc-3", before_situations())
    for number, one in enumerate(REAL):
        page.locator(f"#situations-request-{number}-prompt").fill(one[4])
        page.locator(f"#situations-request-{number}-data").fill(one[5])
    page.get_by_role("button", name="Soạn sáu tình huống").click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    before = stored(page)["situations"]
    opened(page).get_by_role("button", name="Soạn lại tình huống này").click()
    expect(page.locator("#toast")).to_contain_text("Đã soạn lại")
    prompt = calls(page)[-1]["prompt"]
    assert SITUATIONS_V4 in prompt and REAL[0][4] in prompt
    found = stored(page)["situations"]
    assert found[0]["prompt"] == REAL[0][4] and found[0]["files"] == before[0]["files"]
    assert found[1:] == before[1:]


def test_changing_a_figure_after_the_real_run_asks_first(mentor, page):
    project = written() | {"locked": self_project.RUN, "ran": self_project.RUN}
    mentor("tu-cham-buoc-3", project)
    box = opened(page)
    box.get_by_label("Giá trị").first.fill("8")
    page.locator("dialog").get_by_role("button", name="Thôi").click()
    expect(page.locator("dialog")).to_have_count(0)
    expect(page.locator("#situations-S1").get_by_label("Giá trị").first).to_have_value("9")
    assert stored(page)["locked"] == self_project.RUN
    page.locator("#situations-S1").get_by_label("Giá trị").first.fill("8")
    page.locator("dialog button[value=yes]").click()
    expect(page.locator("dialog")).to_have_count(0)
    after = stored(page)
    assert after["situations"][0]["sums"][0]["items"][0]["value"] == 8
    assert after["locked"] is None and after["approved"]["situations"] is None
