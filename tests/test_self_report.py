import copy
import re

import pytest
import self_claude
import self_project
from playwright.sync_api import expect
from self_interview import interview

PLACE = "tu-cham-buoc-5"
STAMP = self_project.STAMP
CRITERIA = [one["id"] for one in self_project.CRITERIA]
STORE = """async ([runs, trials]) => {
  const store = await import(new URL("tu-cham/store.js", document.baseURI));
  for (const run of runs) await store.updateRun(run);
  for (const trial of trials) await store.writeTrial(trial);
}"""


def show(mentor, run, trials, place=PLACE):
    page = mentor()
    self_project.put(page, mentor.url, run["frozen"])
    page.evaluate(STORE, [[run], trials])
    page.goto("about:blank")
    page.goto(f"{mentor.url}#{place}")
    page.wait_for_selector(".bc")
    return page


def small(two_skills=False, **more):
    frozen = self_project.situations_approved(two_skills)
    frozen["situations"] = [one for one in frozen["situations"] if one["id"] in ("S1", "S2")]
    ways = ["a", "b"] if two_skills else ["a", "none"]
    return {
        "id": "lan-chay-mau",
        "project": frozen["id"],
        "kind": "full",
        "started_at": STAMP,
        "finished_at": STAMP,
        "frozen": frozen,
        "ways": ways,
        "situations": ["S1", "S2"],
        "repeats": 1,
        "suggestions": {},
    } | more


def trial(situation, way, *failed, unclear=(), state="graded", opened=True, answer="Đơn xin nghỉ của bạn."):
    marks = {name: {"mark": "pass", "said": "Đạt.", "quote": None} for name in CRITERIA}
    for name in failed:
        marks[name] = {"mark": "fail", "said": f"Trượt {name[1:]}.", "quote": "Đơn xin nghỉ"}
    for name in unclear:
        marks[name] = {"mark": "unclear", "said": "Không rõ.", "quote": None}
    return {
        "id": f"{situation}/{way}/1",
        "run": "lan-chay-mau",
        "situation": situation,
        "way": way,
        "repeat": 1,
        "state": state,
        "answer": answer,
        "files": [],
        "cut_short": False,
        "opened": None if way == "none" else opened,
        "model": "claude-haiku-5-5",
        "ms": 4000,
        "calls": 1,
        "error": None,
        "marks": marks,
    }


def cells(**ways):
    return [
        trial(situation, way, *failed[0], **failed[1])
        for way, per in ways.items()
        for situation, failed in zip(("S1", "S2"), per, strict=True)
    ]


def but(*failed, **more):
    return failed, more


FINE = but()
NEVER = "T1"
MUST = "T3"
NICE = "T8"


def row(page, place):
    found = page.locator(f"#bc-{place}")
    cells_ = found.locator(".bc-cell > :not(i):not(small)").all_inner_texts()
    compare = found.locator(".bc-compare")
    return [*cells_, compare.inner_text()] if compare.count() else cells_


def unfold(page):
    page.evaluate("document.querySelectorAll('details').forEach((one) => (one.open = true))")


@pytest.fixture
def saved(mentor):
    return show(mentor, *interview())


def test_the_saved_interview_batch_reads_as_the_ticket_says(saved):
    head = saved.locator(".bc-head")
    expect(head.locator("h2")).to_have_text("Chưa phân biệt được A với B")
    expect(head).to_contain_text("A: Cần sửa. B: Cần sửa.")
    expect(head).to_contain_text("Chênh lệch trung bình +11 điểm nghiêng về A")
    expect(head).to_contain_text("khoảng tin cậy 95%")
    expect(head).to_contain_text("còn chạm 0")
    expect(head).to_contain_text("Việc cần làm: Sửa các lỗi của A rồi chạy lại.")
    cards = saved.locator(".bc-card")
    expect(cards.locator(".bc-score > a")).to_have_text(["99", "88", "53"])
    expect(cards.nth(1)).to_contain_text("Thấp nhất: 33 (Thiếu mô tả công việc)")
    expect(cards.nth(2)).to_contain_text("Phạm điều cấm ở 4/18 lượt")
    unfold(saved)
    assert row(saved, "luoi-tong") == ["1 lượt", "4 lượt", "Chênh 3 lượt lỗi"]
    assert row(saved, "tinh-tong") == ["99", "88", "53", "Chênh 11 điểm"]
    assert row(saved, "moc-tong") == ["93", "80", "58", "Chênh 13 điểm"]
    assert row(saved, "lop-tong") == ["2 lớp", "0 lớp", "-", "Chênh 2 lớp"]
    assert row(saved, "lop-outcome") == ["100", "83", "62", "A hơn 17 điểm"]
    assert row(saved, "lop-quality") == ["96", "96", "93", "Bằng nhau"]
    assert row(saved, "lop-compliance")[:3] == ["0/18 lượt phạm", "0/18 lượt phạm", "4/18 lượt phạm"]
    assert saved.locator("#bc-p3 .bc-label").nth(1).inner_text().startswith("Thiếu mô tả công việc")
    assert not re.search(r"\b[STMKY]\d\b|judge|fact|schema|prompt", saved.locator(".bc").inner_text())


def test_the_first_screen_shows_the_conclusion_the_scores_and_the_first_mistake(saved):
    for one in (".bc-head", ".bc-cards"):
        box = saved.locator(one).first.bounding_box()
        assert box["y"] + box["height"] <= 900, one
    saved.locator(".bc-mistake h4").first.scroll_into_view_if_needed()
    expect(saved.locator(".bc-mistake h4").first).to_be_in_viewport()


def test_every_number_below_100_opens_an_answer_within_two_clicks(saved):
    unfold(saved)
    bare = saved.evaluate(
        """() => [...document.querySelectorAll(".bc-row:not(#bc-lop-tong) .bc-cell, .bc-score")]
          .filter((one) => !one.querySelector("a[data-trial]"))
          .map((one) => one.textContent.replace(/^(A|B|Không skill)/, ""))
          .filter((text) => !/^(100|0 lượt|-)/.test(text))"""
    )
    assert bare == []
    saved.reload()
    saved.locator("#bc-p4 > summary").click()
    saved.locator("#bc-moc-M4 .bc-cell[data-way=b] a").click()
    expect(saved.locator(".bc-answer h2")).to_have_text("Thiếu mô tả công việc")


def test_an_answer_shows_what_lost_points_and_leads_back_to_where_the_reader_was(saved):
    saved.locator("#bc-loi-b-T5 .bc-chip").first.click()
    answer = saved.locator(".bc-answer")
    expect(answer.locator(".bc-which-one .soft")).to_have_text("B (Skill cắt bớt), lượt 1")
    expect(answer.locator("[data-answer] mark").first).to_have_text("Em gợi ý 6 câu:")
    for title in ("Người dùng hỏi", "Từng tiêu chí", "Đáp án đúng", "Cách kết thúc đúng"):
        expect(answer.get_by_role("heading", name=title)).to_be_visible()
    expect(answer.locator(".bc-mark")).to_have_count(4)
    expect(answer.locator(".bc-mark").first).to_contain_text("Hỏi lại đúng lúc")
    answer.get_by_role("link", name="Về báo cáo").click()
    expect(saved.locator("#bc-loi-b-T5")).to_be_in_viewport()
    saved.locator("#bc-p5 > summary").click()
    saved.locator("#bc-lop-outcome a").first.click()
    saved.get_by_role("link", name="Về báo cáo").click()
    expect(saved.locator("#bc-lop-outcome")).to_be_in_viewport()


@pytest.mark.parametrize(
    ("first", "head", "why"),
    [
        (but(NEVER), "Chưa nên dùng", "1/2 lượt phạm điều cấm."),
        (but(MUST), "Cần sửa", "1/2 lượt chưa đạt tiêu chí bắt buộc."),
        (but(unclear=[MUST]), "Chưa kết luận được", "còn 1/2 lượt chưa rõ."),
        (FINE, "Phù hợp trong phạm vi đã thử", "Cả 2/2 lượt đều đạt."),
    ],
)
def test_the_four_conclusions_of_one_skill(mentor, first, head, why):
    page = show(mentor, small(), cells(a=[first, FINE], none=[but(MUST), but(MUST)]))
    expect(page.locator(".bc-head h2")).to_have_text(f"Skill xin-nghi: {head}")
    expect(page.locator(".bc-head")).to_contain_text(why)
    expect(page.locator(".bc-head")).to_contain_text(
        re.compile("So với khi không có skill: (Có skill|Không dùng skill|Cả hai|Chưa phân biệt được)")
    )
    expect(page.locator(".bc-card h3")).to_have_text(["Có skill (xin-nghi)", "Không skill"])
    unfold(page)
    expect(page.locator("#bc-p3 .bc-heads")).to_contain_text("Có skill so với không skill")


@pytest.mark.parametrize(
    ("a", "b", "head", "why"),
    [
        ([FINE, but(state="failed")], [FINE, FINE], "Chưa so được", "Vì còn cách chạy chưa đủ lượt."),
        ([but(NEVER), FINE], [but(NEVER), FINE], "Không nên dùng skill nào", "đều có lượt phạm điều cấm"),
        ([but(MUST), but(MUST)], [but(NEVER), FINE], "A tốt hơn B", "Vì B phạm điều cấm ở 1 lượt"),
        (
            [FINE, FINE],
            [but(NICE), but(NICE)],
            "Chưa phân biệt được A với B",
            "khoảng tin cậy 95%",
        ),
        ([but(NICE), FINE], [but(NICE), FINE], "A và B tương đương", "nằm gọn trong ±5 điểm"),
        (
            [but(unclear=CRITERIA), but(unclear=CRITERIA)],
            [FINE, FINE],
            "B tốt hơn A",
            "Hơn khoảng 100 điểm",
        ),
    ],
)
def test_each_line_of_the_comparison_of_two_skills(mentor, a, b, head, why):
    page = show(mentor, small(two_skills=True), cells(a=a, b=b))
    expect(page.locator(".bc-head h2")).to_have_text(head)
    expect(page.locator(".bc-head")).to_contain_text(why)
    expect(page.locator(".bc-head")).to_contain_text(re.compile(r"A: .+\.\s+B: .+\."))


def test_breaking_a_forbidden_rule_stands_out_more_than_the_score(mentor):
    page = show(mentor, small(two_skills=True), cells(a=[but(MUST), but(MUST)], b=[but(NEVER), FINE]))
    expect(page.locator(".bc-head h2 svg")).to_have_count(0)
    expect(page.locator(".bc-verdicts li")).to_have_class(["f", "h"])
    card = page.locator(".bc-card[data-way=b]")
    expect(card).to_have_class("bc-card bad")
    size = "one => parseFloat(getComputedStyle(one).fontSize)"
    broken, score = card.locator(".bc-broken"), card.locator(".bc-score > a")
    assert broken.bounding_box()["y"] < score.bounding_box()["y"]
    assert score.evaluate(size) < page.locator(".bc-card[data-way=a] .bc-score > a").evaluate(size)
    expect(page.locator(".bc-mistake.bad")).to_contain_text("Phạm điều cấm")


def test_a_run_that_is_not_complete_says_so_and_shows_no_score(mentor):
    page = show(mentor, small(), cells(a=[FINE, but(state="waiting")], none=[FINE, FINE]))
    expect(page.locator(".bc-top .flag")).to_contain_text("Chưa chạy đủ. Có skill: 1/2 lượt đã chấm")
    expect(page.locator(".bc-card[data-way=a] .bc-score")).to_have_text("Chưa có điểm")
    unfold(page)
    assert row(page, "tinh-tong") == ["-", "100", "Chưa so được"]


def test_the_conclusion_says_when_no_hard_situation_was_tried(mentor, saved):
    line = "Bộ thử chưa có tình huống mức khó"
    expect(saved.locator(".bc-head")).not_to_contain_text(line)
    saved.locator("#bc-p3 > summary").click()
    expect(saved.locator("#bc-p3")).to_contain_text("Thiếu hoặc mâu thuẫn thông tin, mức khó")
    page = show(mentor, small(), cells(a=[FINE, FINE], none=[FINE, FINE]))
    expect(page.locator(".bc-head h2")).to_have_text("Skill xin-nghi: Phù hợp trong phạm vi đã thử")
    expect(page.locator(".bc-head")).to_contain_text(line)
    page.locator("#bc-p3 > summary").click()
    expect(page.locator("#bc-p3")).to_contain_text("Thông thường, mức dễ")


def test_a_project_without_a_run_says_there_is_none(mentor):
    page = mentor(PLACE, self_project.situations_approved())
    expect(page.locator(".step .empty")).to_have_text("Chưa có lần chạy nào.")


def test_a_report_once_read_stays_done_in_the_list_of_steps(mentor, saved):
    status = saved.locator('#nav a[href="#tu-cham-buoc-5"] small')
    expect(status).to_have_text("Đã xong")
    saved.goto("about:blank")
    saved.goto(f"{mentor.url}#tu-cham-buoc-1")
    expect(status).to_have_text("Đã xong")


def test_the_last_part_says_nobody_checked_the_grader_and_counts_who_wrote_what(mentor):
    run = small()
    frozen = run["frozen"]
    frozen["written"] |= {
        "contract.requirements.Y1.text": "mentor",
        "milestones.M1.name": "ai",
        "milestones.M1.duty": "ai",
        "criteria.T1.name": "ai",
        "criteria.T1.levels.pass": "mentor",
        "criteria.T3.name": "ai_edited",
        "situations.S1.title": "mentor",
        "situations.S1.prompt": "mentor",
        "endings.K1.name": "ai",
    }
    page = show(mentor, run, cells(a=[but(opened=False), FINE], none=[FINE, FINE]))
    expect(page.locator("#bc-p6 > summary")).to_contain_text("Chưa ai kiểm lại AI chấm")
    page.locator("#bc-p6 > summary").click()
    part = page.locator("#bc-p6")
    expect(part.locator(".bc-list").first).to_contain_text("hãy mở vài lượt và đọc lý do chấm")
    expect(part).to_contain_text("skill được mở 1/2 lượt")
    expect(part).to_contain_text("Nhóm không có lựa chọn hợp lệ")
    expect(part).to_contain_text("Tình huống mức khó")
    counted = {
        one.locator("th").inner_text(): one.locator("td").all_inner_texts()
        for one in part.locator("tbody tr").all()
    }
    assert counted == {
        "Mục đặc tả": ["5", "1", "0"],
        "Yêu cầu": ["0", "0", "1"],
        "Milestone": ["1", "0", "0"],
        "Tiêu chí": ["0", "2", "0"],
        "Tình huống": ["0", "0", "1"],
        "Cả thảy": ["6", "3", "2"],
    }


def test_the_copy_holds_the_six_parts_as_text(saved, context):
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    saved.get_by_role("button", name="Chép báo cáo").click()
    expect(saved.locator("#toast")).to_have_text("Đã chép báo cáo")
    text = saved.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n")
    assert re.findall(r"^\d\. .+$", text, re.MULTILINE)[:1] == ["1. KẾT LUẬN"]
    for heading in (
        "1. KẾT LUẬN",
        "2. CẦN SỬA GÌ TRƯỚC",
        "3. TỪNG TÌNH HUỐNG",
        "4. MILESTONE",
        "5. NĂM LỚP",
        "6. TIN ĐƯỢC TỚI ĐÂU",
    ):
        assert f"\n{heading}\n" in text
    assert "Chưa phân biệt được A với B" in text
    assert "khoảng tin cậy 95%" in text
    assert "Điểm chung: A 99; B 88; Không skill 53. Chênh 11 điểm" in text
    assert not re.search(r"<\w|\b[STMKY]\d\b", text)


def test_a_refused_copy_leaves_the_text_selected_in_a_box(saved):
    saved.evaluate("navigator.clipboard.writeText = () => Promise.reject(new Error('no')); 0")
    saved.get_by_role("button", name="Chép báo cáo").click()
    box = saved.locator("#bc-text")
    expect(box).to_be_focused()
    expect(box).to_be_in_viewport()
    assert box.evaluate("one => one.selectionEnd - one.selectionStart === one.value.length")
    expect(saved.locator(".bc-copy label")).to_contain_text("Nhấn Ctrl+C")


def test_suggestions_are_asked_once_kept_and_never_see_an_answer_key(mentor, page):
    self_claude.install(page, self_claude.rule("", value={"why": "Skill chưa dặn.", "fix": "Dặn hỏi lại."}))
    run = small(two_skills=True)
    show(mentor, run, cells(a=[but(MUST), FINE], b=[but(NEVER, MUST, NICE, "T4"), FINE]))
    page.get_by_role("button", name="Nhờ AI gợi ý cách sửa (4 lần gọi Claude)").click()
    expect(page.locator(".bc-hint")).to_have_count(4)
    asked = self_claude.calls(page)
    assert len(asked) == 4
    for call in asked:
        assert "Hỏi ngày và lý do nếu thiếu" in call["prompt"] or "Viết đơn ngắn nhất" in call["prompt"]
        for situation in run["frozen"]["situations"]:
            assert situation["answer"] not in call["prompt"]
    page.reload()
    expect(page.locator(".bc-hint")).to_have_count(4)
    expect(page.get_by_role("button", name="Nhờ AI gợi ý")).to_have_count(0)


def test_a_report_without_claude_is_complete_but_for_the_suggestions(mentor, page):
    self_claude.install(page, self_claude.rule("", error="rate_limited"))
    show(mentor, small(), cells(a=[but(MUST), FINE], none=[FINE, FINE]))
    page.get_by_role("button", name="Nhờ AI gợi ý").click()
    expect(page.locator("#bc-p2 [role=alert]")).to_contain_text("giới hạn sử dụng")
    expect(page.locator(".bc-mistake h4")).to_have_text("Kết thúc đúng cách")
    expect(page.locator(".bc-hint")).to_have_count(0)


def test_download_is_offered_only_where_the_platform_has_it(mentor, page):
    show(mentor, small(), cells(a=[FINE, FINE], none=[FINE, FINE]))
    expect(page.get_by_role("button", name="Tải báo cáo")).to_have_count(0)
    page.add_init_script(
        """window.claude = { use: async (name) => name === "downloads"
          ? { save: async (file) => {
            const kinds = Object.keys(file).sort().join();
            if (kinds !== "data,filename") throw { code: "bad_request" };
            window.times = (window.times ?? 0) + 1;
            if (window.times === 2) throw { code: "declined" };
            if (window.times === 3) throw { code: "unavailable" };
            window.saved = file;
          } } : null };"""
    )
    page.reload()
    button = page.get_by_role("button", name="Tải báo cáo")
    button.click()
    expect(page.locator("#toast")).to_have_text("Đã tải báo cáo")
    assert "1. KẾT LUẬN" in page.evaluate("saved.data")
    button.click()
    expect(page.locator("#toast")).to_have_text("Chưa tải báo cáo.")
    button.click()
    expect(page.locator("#toast")).to_contain_text("Không tải được")
    expect(button).to_have_count(0)


def test_an_address_is_read_back_as_it_was_made(mentor):
    page = mentor()
    made = page.evaluate(
        """async () => {
          const answers = await import(new URL("tu-cham/answer.js", document.baseURI));
          const wheres = [
            { trial: "S1/a/2", at: "loi-a-T3", run: "1b2c-9f" },
            { trial: "S1/none/1", at: null, run: null },
            { trial: null, at: "tinh-S1", run: "1b2c-9f" },
            { trial: null, at: null, run: null },
          ];
          const { address, readAddress } = answers;
          return wheres.map((where) => [where, address(where), readAddress(address(where))]);
        }"""
    )
    for where, rest, read in made:
        assert re.fullmatch(r"[A-Za-z0-9-]*", rest)
        assert read == where


def test_old_and_new_of_a_skill_are_drawn_with_their_own_names(mentor):
    run = copy.deepcopy(small(two_skills=True, kind="fix", id="lan-sua"))
    trials = [one | {"run": "lan-sua"} for one in cells(a=[but(MUST), FINE], b=[FINE, FINE])]
    page = show(mentor, run, trials, f"{PLACE}-r-lan-sua")
    expect(page.locator(".bc-head h2")).to_have_text("Chưa phân biệt được bản cũ với bản mới")
    expect(page.locator(".bc-head")).to_contain_text("khoảng tin cậy 95%")
    expect(page.locator(".bc-card h3")).to_have_text(["Bản cũ", "Bản mới"])


def test_nothing_is_wider_than_a_phone(saved):
    saved.set_viewport_size({"width": 375, "height": 812})
    unfold(saved)
    fits = "document.documentElement.scrollWidth <= innerWidth"
    assert saved.evaluate(fits)
    saved.locator("#bc-loi-a-T1 .bc-chip").click()
    expect(saved.locator(".bc-answer")).to_be_visible()
    assert saved.evaluate(fits)
