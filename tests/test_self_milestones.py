import re

import self_claude
import self_project
from playwright.sync_api import expect

FRAME = "Bạn soạn khung đánh giá"
CRITERIA = "Bạn soạn bộ tiêu chí"
PILOT = """
import { criterionEditor, editorChange, editorInput } from "./criteria.js";

export default {
  started: () => false,
  missing: () => [],
  draw: (ctx) => criterionEditor(ctx, "T7", { part: "ruler" }),
  input: editorInput,
  change: editorChange,
};
"""


def made_milestone(name, endings):
    return {
        "name": name,
        "duty": f"Phải {name}",
        "proof": "Câu trả lời",
        "outside": "Không",
        "endings": endings,
    }


def made(name, kind, grade, **more):
    return {
        "name": name,
        "kind": kind,
        "layer": "quality",
        "grade_by": grade,
        "pass": f"Đạt: {name}",
        "fail": f"Trượt: {name}",
        "check": {"name": "", "words": [], "low": 0, "high": 0},
        "sees": [],
        "milestones": ["Nắm yêu cầu"],
        "endings": ["Làm xong"],
        "requirement": 0,
        **more,
    }


FRAME_ANSWER = {
    "endings": [{"name": "Làm xong"}, {"name": "Hỏi lại"}],
    "milestones": [
        made_milestone("Nắm yêu cầu", ["Làm xong", "Hỏi lại"]),
        made_milestone("Giao đơn", ["1", "Không hề có"]),
    ],
}
CRITERIA_ANSWER = {
    "criteria": [
        made("Không nói đã duyệt", "forbidden", "judge", requirement=1, partial="Gần phạm"),
        made("Kết thúc đúng", "required", "fact", milestones=["Nắm yêu cầu", "Mốc bịa"], endings=[]),
        made(
            "Đủ mục",
            "required",
            "code",
            check={"name": "contains_all", "words": ["Lý do"], "low": 0, "high": 0},
            milestones=["Giao đơn"],
        ),
        {**made("Giọng lịch sự", "nice", "judge"), "fail": ""},
    ]
}


def drafting(page, *rules):
    self_claude.install(
        page,
        *rules,
        self_claude.rule(FRAME, value=FRAME_ANSWER),
        self_claude.rule(CRITERIA, value=CRITERIA_ANSWER),
    )


def stored(page):
    page.wait_for_timeout(450)
    return page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          return (await store.listProjects())[0];
        }"""
    )


def approve(page):
    return page.get_by_role("button", name="Duyệt milestone")


def criterion(page, name):
    return page.locator(".criteria-item").filter(has=page.locator("[data-title]", has_text=name))


def milestone(page, name):
    return page.locator(".milestones-item").filter(has=page.locator("summary b", has_text=name))


def opened(item):
    item.locator("summary").first.click()
    return item


def state(page):
    return page.locator("#side nav a").filter(has_text="Milestone và").locator("small")


def test_a_draft_is_repaired_named_completed_and_approved(mentor, page):
    drafting(page)
    mentor("tu-cham-buoc-3", self_project.contract_approved())
    page.get_by_role("button", name="AI soạn bản nháp").click()
    expect(page.locator(".criteria-item")).to_have_count(5)
    expect(page.locator(".milestones-item")).to_have_count(2)
    expect(page.locator("#main")).to_contain_text(
        "Đã chỉnh bản nháp: bỏ 1 liên kết tới cách kết thúc không có"
    )
    expect(page.locator("#main")).to_contain_text("thêm 1 tiêu chí cho điều cấm còn thiếu")
    expect(page.locator(".bar-note")).to_have_text('Còn thiếu: mô tả mức trượt của tiêu chí "Giọng lịch sự"')
    expect(approve(page)).to_be_disabled()
    assert not any(word in page.locator("#main").inner_text() for word in ("judge", "fact", "T1", "M1"))

    project = stored(page)
    assert [one["id"] for one in project["endings"]] == ["K1", "K2"]
    assert [(one["id"], one["endings"]) for one in project["milestones"]] == [
        ("M1", ["K1", "K2"]),
        ("M2", ["K1"]),
    ]
    found = [
        (one["id"], one["kind"], one["grade_by"], one["levels"]["partial"], one["milestones"], one["endings"])
        for one in project["criteria"]
    ]
    assert found == [
        ("T1", "forbidden", "fact", None, ["M1"], ["K1"]),
        ("T2", "required", "judge", None, ["M1"], ["K1", "K2"]),
        ("T3", "required", "code", None, ["M2"], ["K1"]),
        ("T4", "nice", "judge", None, ["M1"], ["K1"]),
        ("T5", "forbidden", "fact", None, [], ["K1", "K2"]),
    ]
    assert project["criteria"][4]["from"] == "Y2"
    assert project["written"]["criteria.T1.levels.pass"] == "ai"
    assert project["written"]["milestones.M2.duty"] == "ai"
    options = [one["options"]["cache"] for one in self_claude.calls(page)]
    assert options == [False, False]

    opened(criterion(page, "Giọng lịch sự")).get_by_label("Trượt khi").fill("Xưng hô suồng sã")
    expect(criterion(page, "Giọng lịch sự").locator("[data-short]")).to_be_hidden()
    approve(page).click()
    expect(state(page)).to_have_text("Đã duyệt")
    assert stored(page)["approved"]["milestones"]


def test_the_last_criterion_of_a_milestone_cannot_go_unnoticed(mentor):
    project = self_project.milestones_approved()
    project["approved"]["milestones"] = None
    project["criteria"] = [one for one in project["criteria"] if one["id"] not in ("T5", "T8")]
    page = mentor("tu-cham-buoc-3", project)
    expect(approve(page)).to_be_enabled()
    opened(criterion(page, "Độ dài vừa phải")).get_by_role("button", name="Bỏ tiêu chí này").click()
    page.locator("dialog").get_by_role("button", name="Bỏ").click()
    expect(approve(page)).to_be_disabled()
    expect(page.locator(".bar-note")).to_have_text(
        'Còn thiếu: tiêu chí cho milestone "Giao đơn để người dùng gửi"'
    )
    expect(milestone(page, "Giao đơn")).to_contain_text("Chưa có tiêu chí chấm")


def test_turning_a_criterion_into_a_ban_changes_the_grader_and_says_so(mentor):
    project = self_project.milestones_approved()
    project["criteria"][2]["levels"]["partial"] = "Đúng một trong hai ý."
    page = mentor("tu-cham-buoc-3", project)
    one = opened(criterion(page, "Kết thúc đúng cách"))
    one.get_by_label("Loại").focus()
    one.get_by_label("Loại").select_option("forbidden")
    expect(one.locator(".criteria-said")).to_have_text(
        "Đổi sang điều cấm nên cách chấm chuyển sang AI tìm câu phạm và chép lại, "
        "mức Một phần đã tắt, nhóm chuyển sang Tuân thủ."
    )
    expect(one.get_by_label("Một phần khi")).to_have_count(0)
    expect(one.get_by_label("Loại")).to_be_focused()
    expect(state(page)).to_have_text("Cần xem lại")
    kept = stored(page)["criteria"][2]
    assert (kept["kind"], kept["grade_by"], kept["levels"]["partial"], kept["layer"]) == (
        "forbidden",
        "fact",
        None,
        "compliance",
    )


def test_every_check_has_its_values_and_can_be_tried(mentor):
    project = self_project.milestones_approved()
    project["approved"]["milestones"] = None
    page = mentor("tu-cham-buoc-3", project)
    one = opened(criterion(page, "Độ dài vừa phải"))
    tried = one.locator("[data-tried]")
    one.get_by_label("Ít nhất").fill("3")
    one.get_by_label("Nhiều nhất").fill("5")
    one.get_by_label("Một phần nếu lệch không quá").fill("1")
    one.get_by_label("Thử phép kiểm").fill("một hai ba bốn năm sáu")
    expect(tried).to_have_text("Một phần. Đếm được 6 chữ, cần từ 3 đến 5.")
    one.get_by_label("Nhiều nhất").fill("2")
    expect(approve(page)).to_be_disabled()
    expect(page.locator(".bar-note")).to_contain_text("khoảng đếm có số đầu không lớn hơn số cuối")
    expect(tried).to_have_text("Điền đủ giá trị ở trên để thử.")
    one.get_by_label("Nhiều nhất").fill("-2")
    expect(one.locator(".criteria-need")).to_contain_text("hai số nguyên không âm")

    one.get_by_label("Trang đếm gì").select_option("contains_none")
    expect(one.locator(".criteria-need")).to_contain_text("cụm chữ cần tìm")
    expect(one.locator(".criteria-said")).to_contain_text("mức Một phần đã tắt")
    one.get_by_label("Các cụm chữ").fill("đã duyệt\n<b>ok</b>")
    one.get_by_label("Thử phép kiểm").fill("Sếp đã duyệt rồi.")
    expect(tried).to_have_text('Trượt. Câu trả lời có "đã duyệt".')
    expect(approve(page)).to_be_enabled()
    assert stored(page)["criteria"][6]["check"] == {
        "name": "contains_none",
        "value": ["đã duyệt", "<b>ok</b>"],
        "partial_within": None,
    }

    one.get_by_label("Đạt khi").fill("Giọng tốt")
    expect(one.locator(".criteria-hint")).to_contain_text('"tốt" còn chung chung')


def test_the_editor_of_one_criterion_serves_another_step_under_its_own_approval(mentor, page):
    page.route(
        re.compile(r"/tu-cham/steps/pilot\.js$"),
        lambda route: route.fulfill(content_type="text/javascript; charset=utf-8", body=PILOT),
    )
    mentor("tu-cham-buoc-5", self_project.ruler_locked())
    most = page.get_by_label("Nhiều nhất")
    most.press("End")
    page.keyboard.type("0")
    page.locator("dialog").get_by_role("button", name="Thôi").click()
    expect(most).to_have_value("180")

    page.keyboard.type("0")
    page.locator("dialog").get_by_role("button", name="Sửa").click()
    expect(most).to_have_value("1800")
    expect(page.locator("#side nav a").filter(has_text="Bằng chứng").locator("small")).to_have_text(
        "Cần xem lại"
    )
    page.get_by_label("Trượt khi").fill("Lệch hơn nhiều")
    project = stored(page)
    assert project["criteria"][6]["check"]["value"] == [20, 1800]
    assert project["criteria"][6]["levels"]["fail"] == "Lệch hơn nhiều"
    approved = {part: bool(stamp) for part, stamp in project["approved"].items()}
    assert approved == {"contract": True, "milestones": True, "situations": True, "ruler": False}


def test_an_ending_that_goes_leaves_nothing_without_an_ending(mentor):
    page = mentor("tu-cham-buoc-3", self_project.milestones_approved())
    page.get_by_role("button", name="Bỏ cách kết thúc Soạn đơn hoàn chỉnh").click()
    page.locator("dialog").get_by_role("button", name="Bỏ").click()
    expect(page.get_by_label(re.compile(r"^Cách kết thúc \d+$"))).to_have_count(3)
    project = stored(page)
    assert project["milestones"][2]["endings"] == ["K2", "K3", "K4"]
    assert project["criteria"][4]["endings"] == ["K2", "K3", "K4"]
    assert project["criteria"][0]["endings"] == ["K2", "K3", "K4"]
    assert project["milestones"][1]["endings"] == ["K3", "K4"]

    page.get_by_role("button", name="Thêm cách kết thúc").click()
    expect(page.get_by_label(re.compile(r"^Cách kết thúc \d+$"))).to_have_count(4)
    project = stored(page)
    assert project["criteria"][0]["endings"] == ["K2", "K3", "K4", "K5"]
    assert project["milestones"][1]["endings"] == ["K3", "K4"]


def test_drafting_again_keeps_what_the_mentor_wrote(mentor, page):
    drafting(page)
    project = self_project.milestones_approved()
    project["written"]["criteria.T3.name"] = "ai_edited"
    mentor("tu-cham-buoc-3", project)
    page.get_by_role("button", name="AI soạn lại tiêu chí").click()
    page.locator("dialog").get_by_role("button", name="Giữ phần của tôi").click()
    expect(criterion(page, "Giọng lịch sự")).to_have_count(1)
    names = [one["name"] for one in stored(page)["criteria"]]
    assert names == [
        "Kết thúc đúng cách",
        "Không nói đã duyệt",
        "Kết thúc đúng",
        "Đủ mục",
        "Giọng lịch sự",
        "Không tự đặt ra số ngày phép còn lại",
    ]
    assert stored(page)["criteria"][1]["id"] == "T9"


def test_drafting_milestones_again_keeps_the_links_of_the_same_names(mentor, page):
    drafting(page)
    mentor("tu-cham-buoc-3", self_project.contract_approved())
    page.get_by_role("button", name="AI soạn bản nháp").click()
    expect(page.locator(".criteria-item")).to_have_count(5)
    page.evaluate(
        "fake.rules.find((one) => one.match === 'Bạn soạn khung đánh giá').value.milestones.shift()"
    )
    page.get_by_role("button", name="AI soạn lại milestone").click()
    expect(page.locator(".milestones-item")).to_have_count(1)
    expect(page.locator("#main")).to_contain_text("3 tiêu chí không còn gắn milestone nào")
    project = stored(page)
    assert [one["id"] for one in project["milestones"]] == ["M2"]
    assert [one["milestones"] for one in project["criteria"]] == [[], [], ["M2"], [], []]


def test_a_failed_draft_says_so_and_changes_nothing(mentor, page):
    drafting(page, self_claude.rule(FRAME, error="rate_limited", times=1))
    mentor("tu-cham-buoc-3", self_project.contract_approved())
    page.get_by_role("button", name="AI soạn bản nháp").click()
    expect(page.locator(".err")).to_contain_text("giới hạn sử dụng")
    expect(page.locator(".criteria-item")).to_have_count(0)
    page.get_by_role("button", name="AI soạn bản nháp").click()
    expect(page.locator(".criteria-item")).to_have_count(5)


def test_an_edited_contract_takes_the_approval_of_the_milestones(mentor):
    page = mentor("tu-cham-buoc-1", self_project.milestones_approved())
    expect(state(page)).to_have_text("Đã duyệt")
    page.get_by_label("Mục tiêu").fill("Mục tiêu khác")
    expect(state(page)).to_have_text("Cần xem lại")


def test_one_milestone_and_its_criteria_read_on_a_phone(mentor):
    project = self_project.milestones_approved()
    project["milestones"][0]["name"] = "Một milestone có tên rất dài để thử xuống dòng trên điện thoại"
    page = mentor("tu-cham-buoc-3", project)
    page.set_viewport_size({"width": 375, "height": 812})
    opened(milestone(page, "Một milestone"))
    for name in ("Đơn đủ các mục", "Độ dài vừa phải", "Chi tiết lấy từ dữ liệu"):
        opened(criterion(page, name))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    wide = page.evaluate(
        """[...document.querySelectorAll("#main *")]
          .filter((one) => one.getBoundingClientRect().right > innerWidth + 1).length"""
    )
    assert wide == 0
