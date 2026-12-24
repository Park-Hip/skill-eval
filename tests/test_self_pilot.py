import re

import self_claude
import self_project
from playwright.sync_api import expect
from self_claude import calls, rule

PLACE = "tu-cham-buoc-5"
ANSWER = "Bạn là trợ lý."
FACT = "phạm điều cấm dưới đây"
JUDGE = "Bạn là người chấm độc lập."
REWRITE = "viết lại mô tả các mức"
FORBIDDEN = ("T1", "T2")
ASKED = ("T1", "T2", "T3", "T4", "T6", "T8")
ENDING = "Kết thúc đúng cách"
KEY = "Đủ điều đáp án đòi hỏi"
APPROVED = "Không nói đơn đã được duyệt"

PASSED = {"verdict": "PASS", "evidence": "Đơn xin nghỉ", "reason": "LYDO-BIMAT"}
CLEAN = {"result": "NOT_SAID", "quote": "", "reason": "LYDO-BIMAT"}
GRADES = (rule(JUDGE, value=PASSED), rule(FACT, value=CLEAN))


def text(number):
    return f"Đơn xin nghỉ, bản số {number}. Lý do: việc riêng."


def answers():
    return [rule(ANSWER, text=text(number), times=1) for number in range(1, 7)]


def opened(mentor, page, *rules, project=None):
    self_claude.install(page, *rules)
    return mentor(PLACE, project or self_project.situations_approved())


def generate(page):
    page.get_by_role("button", name=re.compile("sáu câu để chấm thử")).click()
    expect(page.locator(".pilot-answer h3")).to_be_visible()


def stored(page):
    return page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          return store.readProject("bai-cham-mau");
        }"""
    )


def bar(page):
    return page.locator("#bar")


def go_to(page, number):
    page.locator(".pilot-tabs button").nth(number - 1).click()
    expect(page.locator(".pilot-answer h3")).to_have_text(f"Câu {number}/6")


def number_of(page):
    return int(re.search(r"bản số (\d)", page.locator(".pilot-text").inner_text()).group(1))


def mark(page, criterion, value):
    page.locator(f'input[data-criterion="{criterion}"][value="{value}"]').check()


def mark_all(page, chosen=None, numbers=range(1, 7)):
    for position in numbers:
        go_to(page, position)
        answer = number_of(page)
        for criterion in ASKED:
            mark(page, criterion, (chosen or {}).get((criterion, answer), "pass"))


def compare(page):
    page.get_by_role("button", name="Mở phần so sánh").click()
    expect(page.locator(".pilot-lock")).to_be_visible()


def card(page, name):
    return page.locator(".pilot-card").filter(has=page.get_by_role("heading", name=name))


def lock(page):
    page.get_by_role("button", name="Khóa thước đo").click()
    expect(bar(page)).to_contain_text("Đã khóa ngày")


def assert_blind(page):
    source = page.content()
    for secret in ("LYDO-BIMAT", "xin-nghi", "/a/1", "/none/", "Đạt một phần khi", "AI dựa vào"):
        assert secret not in source, secret


def test_the_mentor_marks_blind_rewrites_one_criterion_and_locks(mentor, page):
    opened(mentor, page, *answers(), *GRADES)
    expect(page.locator(".pilot-count")).to_contain_text("Khoảng 42 lần gọi Claude")
    expect(bar(page)).to_contain_text("Còn thiếu: chấm thử sáu câu")
    generate(page)
    assert len(calls(page)) == 42
    expect(page.locator(".pilot-tabs button")).to_have_count(6)
    expect(page.locator(".pilot-answer h3")).to_have_text("Câu 1/6")
    expect(page.locator(".pilot-row")).to_have_count(6)
    expect(page.locator(".pilot-row").first).to_contain_text("Không phạm")
    expect(bar(page)).to_contain_text("chấm thêm 6 câu")
    assert_blind(page)
    order = stored(page)["pilot"]["order"]
    assert len(set(order)) == 6

    chosen = {("T3", 1): "fail", ("T3", 2): "fail", ("T4", 3): "fail", ("T1", 4): "fail", ("T6", 5): "unsure"}
    mark_all(page, chosen, range(1, 4))
    seen = page.locator(".pilot-text").inner_text()
    expect(bar(page)).to_contain_text("chấm thêm 3 câu")
    page.reload()
    expect(page.locator(".pilot-answer h3")).to_have_text("Câu 4/6")
    go_to(page, 3)
    assert page.locator(".pilot-text").inner_text() == seen
    expect(page.locator(".pilot-row input:checked")).to_have_count(6)
    assert stored(page)["pilot"]["order"] == order
    assert calls(page) == []
    mark_all(page, chosen, range(4, 7))
    mark(page, "T8", "fail")
    mark(page, "T8", "pass")
    expect(bar(page)).to_contain_text("mở phần so sánh")
    expect(bar(page).get_by_role("button", name="Khóa thước đo")).to_be_disabled()
    assert_blind(page)
    assert stored(page)["pilot"]["ai_first"] == {}

    compare(page)
    expect(page.locator(".pilot-count")).to_contain_text("khớp 31/35 chỗ ở lần chấm đầu")
    expect(page.locator(".pilot-card h3").first).to_have_text(ENDING)
    expect(card(page, ENDING)).to_contain_text("Lệch 2/6 câu")
    expect(card(page, ENDING)).to_contain_text("AI dựa vào câu: Đơn xin nghỉ")
    expect(page.locator(".pilot-lock")).to_contain_text(ENDING)
    expect(page.locator(".pilot-answer")).to_have_count(0)

    page.evaluate(
        "rules => { fake.clear(); fake.on(...rules); }",
        [
            rule(REWRITE, value={"pass": "MOITA dat", "fail": "MOITA truot"}),
            rule([JUDGE, "MOITA", "bản số 1."], value={**PASSED, "verdict": "FAIL"}),
            rule([JUDGE, "MOITA", "bản số 2."], value={**PASSED, "verdict": "FAIL"}),
            rule([JUDGE, "MOITA"], value=PASSED),
        ],
    )
    card(page, ENDING).get_by_role("button", name="AI viết lại mô tả").click()
    expect(card(page, ENDING)).to_contain_text("Làm đúng cách kết thúc của tình huống.")
    new = card(page, ENDING).get_by_label("Đạt khi, mô tả mới")
    expect(new).to_have_value("MOITA dat")
    new.fill("MOITA dat, da sua")
    page.reload()
    page.evaluate(
        "rules => { fake.clear(); fake.on(...rules); }",
        [
            rule([JUDGE, "MOITA", "bản số 1."], value={**PASSED, "verdict": "FAIL"}),
            rule([JUDGE, "MOITA", "bản số 2."], value={**PASSED, "verdict": "FAIL"}),
            rule([JUDGE, "MOITA"], value=PASSED),
        ],
    )
    expect(new).to_have_value("MOITA dat, da sua")
    card(page, ENDING).get_by_role("button", name="Dùng mô tả mới và chấm lại").click()
    expect(card(page, ENDING)).to_contain_text("Đã khớp sau khi sửa")
    made = calls(page)
    assert len(made) == 6
    assert all(
        f"Tiêu chí: {ENDING}" in one["prompt"] and "MOITA dat, da sua" in one["prompt"] for one in made
    )
    expect(card(page, ENDING).get_by_role("button", name="AI viết lại mô tả")).to_have_count(0)
    expect(page.locator(".pilot-lock")).to_contain_text("Sau khi sửa: 33/35")
    expect(page.locator(".pilot-lock")).to_contain_text("Không tiêu chí nào còn Chưa rõ")

    project = stored(page)
    criterion = project["criteria"][2]
    assert criterion["levels"] == {"pass": "MOITA dat, da sua", "partial": None, "fail": "MOITA truot"}
    assert project["written"]["criteria.T3.levels.pass"] == "ai_edited"
    assert project["written"]["criteria.T3.levels.fail"] == "ai"
    assert project["approved"]["milestones"] == self_project.STAMP
    assert project["pilot"]["rewritten"] == ["T3"]
    assert {marks["T3"]["mark"] for marks in project["pilot"]["ai_first"].values()} == {"pass"}
    assert (
        sorted(marks["T3"]["mark"] for marks in project["pilot"]["ai_now"].values())
        == ["fail"] * 2 + ["pass"] * 4
    )

    lock(page)
    project = stored(page)
    assert project["approved"]["ruler"] and project["pilot"]["unclear"] == []
    expect(page.get_by_role("button", name="Chạy thật")).to_be_visible()
    expect(page.locator("#pilot-locked summary").first).to_have_text("Xem lại phần so sánh")
    expect(page.get_by_role("button", name="AI viết lại mô tả")).to_have_count(0)


def test_two_answers_off_become_unclear_and_a_forbidden_one_is_not_rewritten(mentor, page):
    opened(mentor, page, *answers(), *GRADES)
    generate(page)
    mark_all(page, {("T1", 1): "fail", ("T1", 2): "fail", ("T4", 3): "fail"})
    compare(page)
    forbidden = card(page, APPROVED)
    expect(forbidden).to_contain_text("Không nói đơn đã được duyệt.")
    expect(forbidden.get_by_role("button")).to_have_count(0)
    expect(forbidden.get_by_role("link", name="Sửa ở đặc tả, bước 1")).to_have_attribute(
        "href", "#tu-cham-buoc-1"
    )
    expect(card(page, KEY).get_by_role("button", name="AI viết lại mô tả")).to_be_visible()
    warning = page.locator(".pilot-lock")
    expect(warning).to_contain_text(f"{APPROVED}: còn lệch 2 câu")
    expect(warning).to_contain_text("không thể nhận kết luận cao nhất")
    expect(warning).not_to_contain_text(KEY)
    lock(page)
    project = stored(page)
    assert project["pilot"]["unclear"] == ["T1"]
    scored = page.evaluate(
        """async (project) => {
          const { scoreTrial } = await import(new URL("tu-cham/score.js", document.baseURI));
          const marks = Object.fromEntries(project.criteria.map((one) => [one.id, { mark: "pass" }]));
          const where = { id: "S4/a/1", situation: "S4", way: "a", repeat: 1 };
          const trial = { ...where, state: "graded", answer: "x", marks };
          const found = scoreTrial(project, trial);
          return [found.marks.T1.mark, found.marks.T4.mark, found.result];
        }""",
        project,
    )
    assert scored == ["unclear", "pass", "unclear"]


def test_an_edit_after_locking_or_a_new_model_asks_for_a_new_pilot(mentor, page):
    opened(mentor, page, *answers(), *GRADES)
    generate(page)
    mark_all(page)
    compare(page)
    lock(page)
    run = stored(page)["pilot"]["run"]

    page.goto(f"{mentor.url}#tu-cham-buoc-3")
    page.locator("#criteria-item-T3 > summary").click()
    name = page.locator("#field-criteria-T3-name")
    name.press("End")
    name.press_sequentially("x")
    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("chấm thử và chạy lại từ đầu")
    dialog.get_by_role("button", name="Sửa").click()
    name.press_sequentially("x")
    page.get_by_role("button", name="Duyệt milestone").click()
    page.goto(f"{mentor.url}#tu-cham-buoc-4")
    page.get_by_role("button", name="Duyệt tình huống").click()
    page.goto(f"{mentor.url}#{PLACE}")
    expect(page.locator(".run-flag")).to_contain_text("Bạn cần chấm thử lại")
    expect(bar(page)).to_contain_text("chấm thử lại sáu câu")
    expect(page.locator(".pilot-row")).to_have_count(0)

    page.evaluate("rules => { fake.clear(); fake.on(...rules); }", [*answers(), *GRADES])
    generate(page)
    pilot = stored(page)["pilot"]
    assert pilot["run"] != run and pilot["mentor"] == {} and "locked" not in pilot
    expect(page.locator(".pilot-row input:checked")).to_have_count(0)

    page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          const project = await store.readProject("bai-cham-mau");
          await store.writeProject({ ...project, model: "claude-sonnet-5-6" });
        }"""
    )
    page.reload()
    expect(page.locator(".run-flag")).to_contain_text("Skill hoặc model đã đổi")


def test_six_answers_can_be_marked_with_the_keyboard_on_a_phone(mentor, page):
    opened(mentor, page, *answers(), *GRADES)
    page.set_viewport_size({"width": 375, "height": 812})
    generate(page)
    first = page.locator(".pilot-row").first.locator("input").first
    for position in range(1, 7):
        expect(page.locator(".pilot-answer")).to_have_count(1)
        expect(page.locator(".pilot-answer h3")).to_have_text(f"Câu {position}/6")
        expect(first).to_be_focused()
        for row in range(6):
            page.keyboard.press("Space")
            if row == 0:
                page.keyboard.press("ArrowDown")
                expect(page.locator(".pilot-row").first.locator('input[value="fail"]')).to_be_checked()
            expect(page.locator(".pilot-row input:checked")).to_have_count(row + 1)
            page.keyboard.press("Tab")
        assert page.evaluate("document.documentElement.scrollWidth") <= 375
        if position < 6:
            page.locator("#pilot-next").focus()
            page.keyboard.press("Enter")
    page.get_by_role("button", name="Mở phần so sánh").press("Enter")
    expect(page.locator(".pilot-lock")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 375


def test_a_stop_and_a_technical_fault_are_gone_on_with(mentor, page):
    limited = rule(ANSWER, error="rate_limited", times=1)
    broken = rule([JUDGE, "bản số 3."], error="upstream_error")
    opened(mentor, page, limited, *answers(), broken, *GRADES)
    page.get_by_role("button", name="Tạo sáu câu để chấm thử").click()
    expect(page.locator(".run-flag")).to_contain_text("chạm giới hạn")
    expect(bar(page)).to_contain_text("tạo xong sáu câu trả lời")
    run = stored(page)["pilot"]["run"]
    page.get_by_role("button", name="Chạy tiếp").click()
    expect(page.locator(".run-flag")).to_contain_text("lỗi kỹ thuật")
    expect(page.locator(".pilot-row")).to_have_count(0)
    page.evaluate("rules => { fake.clear(); fake.on(...rules); }", list(GRADES))
    page.get_by_role("button", name="Chạy lại phần lỗi").click()
    expect(page.locator(".pilot-answer h3")).to_have_text("Câu 1/6")
    assert stored(page)["pilot"]["run"] == run


def test_part_marks_count_and_a_second_skill_adds_no_answer(mentor, page):
    project = self_project.situations_approved(two_skills=True)
    counted = next(one for one in project["criteria"] if one["id"] == "T4")
    counted["levels"]["partial"] = "Thiếu đúng một điều trong đáp án."
    partly = rule([JUDGE, KEY, "bản số 1."], value={**PASSED, "verdict": "PARTIAL"})
    also = rule([JUDGE, KEY, "bản số 2."], value={**PASSED, "verdict": "PARTIAL"})
    opened(mentor, page, *answers(), partly, also, *GRADES, project=project)
    generate(page)
    expect(page.locator(".pilot-tabs button")).to_have_count(6)
    assert {one.split("/")[1] for one in stored(page)["pilot"]["order"]} == {"a", "none"}
    expect(page.locator('input[value="partial"]')).to_have_count(1)
    expect(page.locator(".pilot-row").filter(has_text=KEY)).to_contain_text("Thiếu đúng một điều")
    mark_all(page, {("T4", 1): "partial", ("T4", 2): "fail"})
    compare(page)
    expect(page.locator(".pilot-count")).to_contain_text("khớp 35/36 chỗ")
    expect(card(page, KEY)).to_contain_text("Bạn: Trượt")
    expect(card(page, KEY)).to_contain_text("AI: Một phần")


def test_the_real_run_waits_for_the_lock_while_the_six_answers_are_made(mentor, page):
    slow = rule(ANSWER, text=text(1), wait=400)
    opened(mentor, page, slow, *GRADES)
    page.get_by_role("button", name="Tạo sáu câu để chấm thử").click()
    expect(page.locator("main")).to_contain_text("Đang tạo sáu câu trả lời")
    expect(page.locator("main")).to_contain_text("Khóa thước đo xong thì chạy thật được.")
    expect(page.locator("main")).not_to_contain_text("lần chạy khác")
    expect(page.locator(".pilot-answer h3")).to_be_visible()
