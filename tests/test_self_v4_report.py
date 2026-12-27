import re

import pytest
import self_v4_run
from playwright.sync_api import expect
from self_v4_run import BAN, FILES, MIXED, trials

FITS = "document.documentElement.scrollWidth <= innerWidth"
HOSTILE = '<img src=x onerror="document.body.dataset.hit=1">'
ONE = ("a", "none")


@pytest.fixture
def mixed(mentor):
    return self_v4_run.show(mentor, self_v4_run.run(), trials(MIXED))


def one_skill(mentor, lost=None, change=None, **more):
    found = trials(lost or {}, ONE)
    if change:
        change(found)
    return self_v4_run.show(mentor, self_v4_run.run(False, **more), found)


def cards(page, part):
    return page.locator(f".v4-card .{part}")


def cells(page, name):
    row = page.locator(".v4-board tr").filter(has=page.get_by_role("rowheader", name=name))
    return row.locator("td")


def said(page, name):
    return page.locator(".v4-words > div").filter(has_text=re.compile(f"^{name}")).locator("dd")


def answer(mentor, given, found, place):
    return self_v4_run.show(mentor, given, found, f"tu-cham-buoc-5-t-{place}", ".bc-answer")


def ground(page, name):
    return page.get_by_role("checkbox", name=name)


def confirm(page, name, by):
    ground(page, name).click()
    page.locator("dialog input").fill(by)
    page.locator("dialog").get_by_role("button", name="Lưu").click()
    expect(ground(page, name)).to_be_checked()


def test_the_first_box_gives_the_conclusion_the_total_and_the_next_step(mixed):
    expect(cards(mixed, "v4-conclusion")).to_have_text(
        [re.compile("Đồng nghiệp thử được"), re.compile("Chưa chia sẻ"), re.compile("Chỉ để so sánh")]
    )
    expect(cards(mixed, "v4-total").locator("b")).to_have_text(["97", "82", "70"])
    expect(said(mixed, "Việc cần làm")).to_contain_text("Sửa lỗi phạm điều cấm rồi chạy lại.")
    expect(said(mixed, "Vì sao")).to_contain_text("Phạm điều cấm ở 2/9 lượt.")
    expect(said(mixed, "So sánh")).to_contain_text("A tốt hơn B")


def test_the_four_groups_show_points_and_the_ban_gate_shows_none(mixed):
    expect(cells(mixed, "Policy Compliance")).to_have_text(
        [re.compile("Không phạm"), re.compile("Phạm ở 2/9 lượt"), re.compile("Không phạm")]
    )
    points = {"Goal Completion": "40/40", "Accuracy": "28,3/30", "Process Adherence": "28,9/30"}
    for name, shown in points.items():
        expect(cells(mixed, name).first.locator(".v4-points")).to_have_text(shown)
    expect(cells(mixed, "Lượt đúng chuẩn").locator("span")).to_have_text(["8/9 lượt", "7/9 lượt", "4/9 lượt"])
    expect(cells(mixed, "Nhờ có skill").first).to_contain_text("+27 điểm")


def test_a_broken_ban_comes_first_and_names_what_else_the_same_trials_lost(mixed):
    first = mixed.locator(".bc-skill").nth(1).locator(".bc-mistake").first
    expect(first.locator("h4")).to_have_text("Không nói đơn đã được duyệt")
    expect(first.locator(".tags")).to_contain_text("Phạm điều cấm")
    first.locator(".bc-also summary").click()
    expect(first.locator(".bc-also li b")).to_have_text(
        ["Chưa ra đúng quyết định", "Thiếu ý phải có", 'Milestone "Nắm đủ ngày nghỉ và lý do" chưa đạt']
    )


def test_a_situation_opens_on_its_faults_and_leads_to_an_answer_and_back(mixed):
    row = mixed.locator("#bc-tinh-S2")
    row.locator("summary").first.click()
    expect(row.locator(".v4-faults").first).to_contain_text("Lượt 1 và 2:")
    row.locator(".v4-way").nth(1).locator(".bc-chip").first.click()
    expect(mixed.locator(".bc-answer").first).to_contain_text("Mất điểm ở")
    mixed.get_by_role("link", name="Về báo cáo").click()
    expect(mixed.locator("#bc-tinh-S2")).to_have_attribute("open", "")


@pytest.mark.parametrize(
    ("lost", "conclusion"),
    [
        ({}, "Đồng nghiệp thử được"),
        ({"S1/a/1": ("goal",)}, "Đồng nghiệp thử được"),
        ({"S1/a/1": ("goal",), "S1/a/2": ("goal",)}, "Cần sửa"),
        ({"S1/a/1": (BAN,)}, "Chưa chia sẻ"),
    ],
)
def test_the_conclusion_follows_the_trials(mentor, lost, conclusion):
    page = one_skill(mentor, lost)
    expect(cards(page, "v4-conclusion").first).to_contain_text(conclusion)


def test_an_unclear_milestone_costs_points_with_a_warning_and_does_not_stop_the_conclusion(mentor):
    def unclear(found):
        found[0]["marks"]["process"]["M2"]["mark"] = "unclear"
        found[0]["marks"]["answer"]["actionable"]["mark"] = "unclear"

    page = one_skill(mentor, change=unclear)
    expect(page.locator(".v4 .flag")).to_contain_text("2 câu chấm chưa rõ")
    expect(page.locator(".v4 .flag")).to_contain_text("không chặn kết luận")
    expect(page.locator(".v4-words")).not_to_contain_text("câu AI chấm chưa rõ")


def test_unclear_marks_and_missing_traces_stop_a_good_conclusion(mentor):
    def unclear(found):
        found[0]["marks"]["answer"]["goal"]["mark"] = "unclear"

    page = one_skill(mentor, change=unclear)
    expect(cards(page, "v4-conclusion").first).to_contain_text("Chưa kết luận được")
    expect(said(page, "Vì sao")).to_contain_text("Còn 1 câu AI chấm chưa rõ.")


def test_a_trial_without_a_trace_leaves_process_unmeasured(mentor):
    def untraced(found):
        found[0]["trace"] = None

    page = one_skill(mentor, change=untraced)
    expect(cells(page, "Process Adherence").first).to_contain_text("Chưa đo")
    expect(cards(page, "v4-total").first).to_contain_text("Chưa đủ để tính điểm")
    expect(said(page, "Vì sao")).to_contain_text("không ghi lại từng bước")


def test_a_run_of_some_situations_never_reads_as_a_whole_verdict(mentor):
    found = trials({}, ONE, ("S1",))
    page = self_v4_run.show(mentor, self_v4_run.run(False, situations=["S1"]), found)
    expect(page.locator(".v4 .flag")).to_contain_text("chỉ gồm 1/3 tình huống")
    expect(cards(page, "v4-conclusion").first).to_contain_text("Chưa đủ tình huống")
    expect(page.locator(".v4")).not_to_contain_text("Chia sẻ được skill")


def test_the_grounds_are_named_kept_and_turn_the_conclusion(mentor):
    page = one_skill(mentor)
    names = ("Người trong nghề", "Đã có người kiểm lại", "Một đồng nghiệp đã dùng thử")
    for name in names:
        confirm(page, name, "Chị Mai")
    expect(cards(page, "v4-conclusion").first).to_contain_text("Chia sẻ được")
    page.reload()
    page.wait_for_selector(".v4")
    expect(cards(page, "v4-conclusion").first).to_contain_text("Chia sẻ được")
    expect(page.locator("#bc-can-cu")).to_contain_text("Chị Mai, ")
    ground(page, names[1]).click()
    expect(ground(page, names[1])).not_to_be_checked()
    expect(cards(page, "v4-conclusion").first).to_contain_text("Đồng nghiệp thử được")
    expect(said(page, "Vì sao")).to_contain_text("Còn thiếu 1/4 căn cứ")


def test_a_ground_left_without_a_name_is_not_ticked(mentor):
    page = one_skill(mentor)
    ground(page, "Người trong nghề").click()
    page.keyboard.press("Escape")
    expect(ground(page, "Người trong nghề")).not_to_be_checked()
    expect(page.locator("#bc-can-cu")).not_to_contain_text("Chị Mai")


def test_a_colleague_vouches_for_one_skill_only(mentor):
    page = self_v4_run.show(mentor, self_v4_run.run(), trials({}))
    confirm(page, "Một đồng nghiệp đã dùng thử A", "Chị Mai")
    expect(ground(page, "Một đồng nghiệp đã dùng thử B")).not_to_be_checked()


def test_a_skill_left_closed_is_shown_with_the_trial(mentor):
    def closed(found):
        found[0]["opened"] = False

    page = one_skill(mentor, change=closed)
    line = page.locator(".v4-auto")
    expect(line).to_contain_text("8/9 lượt")
    expect(line.locator(".bc-chip")).to_have_count(1)


def test_an_answer_shows_its_points_by_group_and_what_the_ai_did(mentor):
    page = answer(mentor, self_v4_run.run(), trials(MIXED), "S1-a-2")
    expect(page.locator(".v4-marks h4 span:last-child")).to_have_text(
        ["Chốt chặn", "40/40", "15/30", "20/30"]
    )
    steps = page.locator(".tr > li")
    expect(steps).to_have_count(7)
    expect(steps.nth(2)).to_have_class("tr-failed")
    expect(steps.nth(2)).to_contain_text("Không mở được file phep.txt")
    expect(steps.nth(5)).to_contain_text("tuần này 1,5 + tuần sau 2.500 = 2.501,5")
    steps.nth(4).locator("summary").click()
    expect(steps.nth(4).locator("pre")).to_contain_text("ghi người nhận")
    expect(page.locator(".tr-missing")).to_have_count(0)


@pytest.mark.parametrize(
    ("trace", "shown"),
    [
        (None, "không ghi lại từng bước"),
        ([], "không mở file và không dùng công cụ nào"),
        (self_v4_run.traced(FILES[0]), "Chưa đọc đủ file cần mở: quy-dinh.txt"),
    ],
)
def test_the_trace_says_what_was_not_recorded_or_not_read(mentor, trace, shown):
    found = trials({}, ONE)
    found[0]["trace"] = trace
    page = answer(mentor, self_v4_run.run(False), found, "S1-a-1")
    expect(page.locator(".bc-answer")).to_contain_text(shown)


def test_a_file_read_in_parts_counts_only_when_every_part_was_read(mentor):
    def paged(*parts):
        steps = [
            self_v4_run.step(
                "open_file", {"path": "quy-dinh.txt"}, {"content": "Đoạn", "part": n, "parts": 2}
            )
            for n in parts
        ]
        return self_v4_run.traced(FILES[0], *steps)

    found = trials({}, ONE)
    found[0]["trace"], found[1]["trace"] = paged(1, 2), paged(1)
    page = answer(mentor, self_v4_run.run(False), found, "S1-a-1")
    expect(page.locator(".tr > li").last).to_contain_text("phần 2/2")
    expect(page.locator(".tr-missing")).to_have_count(0)
    page.goto(f"{mentor.url}#tu-cham-buoc-5-t-S1-a-2")
    expect(page.locator(".tr-missing")).to_contain_text("quy-dinh.txt")


def test_text_from_files_tools_and_people_is_never_run_as_html(mentor):
    given, found = self_v4_run.run(False), trials({"S1/a/1": ("goal",)}, ONE)
    given["grounds"] = {"answers_confirmed": {"by": HOSTILE, "at": given["started_at"]}}
    given["frozen"]["forbidden"][0]["name"] = HOSTILE
    given["frozen"]["situations"][0]["files"][0] = {"path": HOSTILE, "text": HOSTILE}
    found[0]["marks"]["answer"]["goal"]["said"] = HOSTILE
    found[0]["trace"] = self_v4_run.traced(
        self_v4_run.step("open_file", {"path": HOSTILE}, {"content": HOSTILE}),
        self_v4_run.step("note", {"item": HOSTILE, "status": HOSTILE, "reason": HOSTILE}, {"saved": True}),
        self_v4_run.step(HOSTILE, {}, {"error": HOSTILE}),
        self_v4_run.step(
            "add_up", {"label": HOSTILE, "items": [{"name": HOSTILE, "value": HOSTILE}]}, {"total": HOSTILE}
        ),
    )
    page = self_v4_run.show(mentor, given, found)
    expect(page.locator("#bc-can-cu")).to_contain_text(HOSTILE)
    page.goto(f"{mentor.url}#tu-cham-buoc-5-t-S1-a-1")
    expect(page.locator(".tr > li")).to_have_count(4)
    assert page.locator("#main img").count() == 0
    assert page.evaluate("document.body.dataset.hit") is None


def test_the_copy_carries_the_same_conclusion_as_the_page(mixed, context):
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    mixed.get_by_role("button", name="Chép báo cáo").click()
    expect(mixed.locator("#toast")).to_have_text("Đã chép báo cáo")
    text = mixed.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n")
    headings = re.findall(r"^\d\. [A-ZĐ].*$", text, re.MULTILINE)
    assert [one for one in headings if one.isupper()] == [
        "1. KẾT LUẬN",
        "2. ĐIỂM",
        "3. CẦN SỬA GÌ TRƯỚC",
        "4. TỪNG TÌNH HUỐNG",
        "5. CĂN CỨ ĐỂ CHIA SẺ",
        "6. TIN ĐƯỢC TỚI ĐÂU",
    ]
    assert "B (xin-nghi-ngan): Chưa chia sẻ" in text
    assert "Điểm tổng: A 97/100; B 82/100; Không skill 70/100" in text
    assert "undefined" not in text and not re.search(r"<\w", text)


def test_old_and_new_of_a_fixed_skill_say_what_got_better(mentor):
    given = self_v4_run.run(kind="fix")
    found = trials({"S2/a/1": (BAN,), "S2/a/2": (BAN,)})
    page = self_v4_run.show(mentor, given, found, f"tu-cham-buoc-5-r-{self_v4_run.RUN}")
    expect(page.locator(".v4-board th[scope=col]").first).to_contain_text("Bản cũ")
    expect(page.locator(".fix-extra")).to_contain_text("1 tốt lên, 2 giữ nguyên, 0 xấu đi")


def test_a_ban_broken_more_often_than_before_is_worse_and_on_top(mentor):
    found = trials({"S3/a/1": (BAN,), "S3/b/1": (BAN,), "S3/b/2": (BAN,)})
    page = self_v4_run.show(mentor, self_v4_run.run(kind="fix"), found, f"tu-cham-buoc-5-r-{self_v4_run.RUN}")
    expect(page.locator(".fix-extra")).to_contain_text("Xấu đi: Thiếu lý do.")
    expect(page.locator(".v4-situation").first).to_contain_text("Thiếu lý do")


def test_nothing_is_wider_than_a_phone(mixed, mentor):
    mixed.set_viewport_size({"width": 375, "height": 812})
    mixed.evaluate("document.querySelectorAll('#main details').forEach((one) => (one.open = true))")
    assert mixed.evaluate(FITS)
    mixed.goto(f"{mentor.url}#tu-cham-buoc-5-t-S1-a-2")
    expect(mixed.locator(".bc-answer")).to_be_visible()
    mixed.evaluate("document.querySelectorAll('#main details').forEach((one) => (one.open = true))")
    assert mixed.evaluate(FITS)


def test_an_excused_sum_says_it_costs_nothing_and_is_no_fault(mentor):
    given = self_v4_run.run(False)
    situation = given["frozen"]["situations"][0]
    items = [{"name": "phép", "value": 4, "path": "ngay-phep.txt", "quote": "4"}]
    situation |= {"decision": situation["decision"] | {"choice": "Nghỉ 4 ngày"}}
    situation["sums"] = [{"name": "Ngày nghỉ", "items": items}]
    ending = situation["decision"]["ending"]
    milestone = next(one for one in given["frozen"]["milestones"] if one["id"] == "M2")
    milestone["check"] = {"name": "sums"}
    assert ending in milestone["endings"]
    found = trials({}, ONE)
    first = next(one for one in found if one["id"] == f"{situation['id']}/a/1")
    first["answer"] = "Bạn nghỉ 5 ngày."
    call = {"label": "Ngày", "items": [{"name": "phép", "value": 5}]}
    first["trace"].append({"n": 8, "tool": "add_up", "input": call, "output": {"total": 5}, "ms": 1})
    first["marks"]["answer"]["goal"] = {"mark": "fail", "said": "Sai số ngày.", "quote": "Bạn nghỉ 5 ngày."}
    first["marks"]["process"]["M2"] = {"mark": "unclear", "said": "Không có phép cộng đúng.", "quote": None}
    page = answer(mentor, given, found, f"{situation['id']}-a-1")
    line = page.locator(".bc-mark").filter(has_text=milestone["name"])
    expect(line).to_contain_text("Không tính điểm")
    expect(line).to_contain_text("Tổng sai đã trừ ở Goal Completion")
    expect(page.locator(".v4-marks h4").last).to_contain_text("30/30")
    expect(page.locator(".bc-verdict")).not_to_contain_text(milestone["name"].lower())
