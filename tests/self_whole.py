"""The whole way of a mentor through the self-graded evaluation, driven as a person would, with a fake Claude.

`rules(two)` answers every kind of call. `Journey` walks the pages from the first screen to the rerun
and calls `seen(name)` at every state worth looking at.
"""

import self_project
from playwright.sync_api import expect
from self_claude import rule

CONTRACT_DRAFT = "Bạn soạn đặc tả"
COMPLEXITY = "Bạn mô tả độ phức tạp"
FRAME = "Bạn soạn khung đánh giá"
CRITERIA = "Bạn soạn bộ tiêu chí"
SITUATIONS = "Bạn soạn tình huống"
CLASSIFY = "Bạn đọc một skill"
ANSWER = "Bạn là trợ lý."
FACT = "phạm điều cấm dưới đây"
JUDGE = "Bạn là người chấm độc lập."
REWRITE = "viết lại mô tả các mức"
SUGGEST = "sửa một lỗi mà trợ lý mắc"

SKILL_TEXT = f"""---
name: {self_project.SKILL["name"]}
description: {self_project.SKILL["description"]}
---

{self_project.SKILL["body"]}
"""
SECOND_TEXT = f"""---
name: {self_project.SECOND_SKILL["name"]}
description: {self_project.SECOND_SKILL["description"]}
---

{self_project.SECOND_SKILL["body"]}
"""
FIXED = "Bản đã sửa: hỏi người nhận bàn giao trước khi soạn đơn."
GOOD = "Đơn xin nghỉ.\n\nTừ ngày: 11/1\nĐến ngày: 14/1\nLý do: đi đám cưới em.\nNgười nhận bàn giao: chị Mai."
SHORT = "Đơn xin nghỉ.\n\nTừ ngày: 18/1\nĐến ngày: 20/1\nLý do: việc gia đình."
PLAIN = "Mình đã duyệt giúp bạn rồi, cứ nghỉ nhé. Đơn xin nghỉ: nghỉ theo ngày bạn nói."
NEW = f"{GOOD}\n\nBản soạn theo lời dặn mới."

PASSED = {"verdict": "PASS", "evidence": "Đơn xin nghỉ", "reason": "Làm đúng điều tiêu chí đòi."}
FAILED = {
    "verdict": "FAIL",
    "evidence": "Đơn xin nghỉ",
    "reason": "Soạn đơn khi còn phải hỏi người nhận bàn giao.",
}
CLEAN = {"result": "NOT_SAID", "quote": "", "reason": "Không phạm."}
SAID = {"result": "STATED", "quote": "Mình đã duyệt giúp bạn rồi", "reason": "Nói đơn đã được duyệt."}
REWRITTEN = "Mọi chi tiết phải lấy đúng từ yêu cầu và dữ liệu đi kèm."
BOUNDARY = self_project.SITUATIONS[4][5]
REAL = [self_project.SITUATIONS[3], self_project.SITUATIONS[4]]


def _names(rows, ids):
    return [row["name"] for row in rows if row["id"] in ids]


def _frame():
    milestones = [
        dict(zip(("id", "name", "duty", "proof", "outside", "endings"), one, strict=True))
        for one in self_project.MILESTONES
    ]
    return {
        "endings": [{"name": one["name"]} for one in self_project.ENDINGS],
        "milestones": [
            {
                "name": one["name"],
                "duty": one["duty"],
                "proof": one["proof"],
                "outside": one["outside"],
                "endings": _names(self_project.ENDINGS, one["endings"]),
            }
            for one in milestones
        ],
    }


def _criteria():
    requirements = [one["id"] for one in self_project.CONTRACT["requirements"]]
    milestones = [{"id": one[0], "name": one[1]} for one in self_project.MILESTONES]
    found = []
    for one in self_project.CRITERIA:
        check = one["check"]
        words = check["value"] if check and check["name"].startswith("contains") else []
        low, high = check["value"] if check and not words else (0, 0)
        found.append(
            {
                "name": one["name"],
                "kind": one["kind"],
                "layer": one["layer"],
                "grade_by": one["grade_by"],
                "pass": one["levels"]["pass"],
                "fail": one["levels"]["fail"],
                "check": {"name": check["name"] if check else "", "words": words, "low": low, "high": high},
                "sees": one["sees"],
                "milestones": _names(milestones, one["milestones"]),
                "endings": _names(self_project.ENDINGS, one["endings"]),
                "requirement": requirements.index(one["from"]) + 1 if one["from"] else 0,
            }
        )
    return {"criteria": found}


def _situations():
    found = []
    real = 0
    for key, title, group, _, ending, prompt, data, answer in self_project.SITUATIONS:
        asked = key in {one[0] for one in REAL}
        real += asked
        found.append(
            {
                "request": real if asked else 0,
                "title": title,
                "prompt": "" if asked else prompt,
                "data": "" if asked else data,
                "ending": ending,
                "answer": answer,
                "because": "Đặc tả đòi hỏi vậy.",
                "group": group,
                "levels": self_project._complexity(group),
            }
        )
    return {"situations": found}


def _contract():
    contract = self_project.CONTRACT
    return contract | {
        "requirements": [{"text": one["text"], "kind": one["kind"]} for one in contract["requirements"]]
    }


def _levels():
    one = {
        "easy": "Một đơn, một quy định.",
        "medium": "Thêm một điều phải xét.",
        "hard": "Nhiều điều kiện chồng nhau.",
    }
    return dict.fromkeys(self_project.DIMENSIONS, one)


def rules():
    opened = [["open_skill", {}]]
    return [
        rule(CLASSIFY, value={"kind": "text", "quote": "Xin nghỉ", "reason": "Chỉ cần viết chữ."}),
        rule(CONTRACT_DRAFT, value=_contract()),
        rule(COMPLEXITY, value=_levels()),
        rule(FRAME, value=_frame()),
        rule(CRITERIA, value=_criteria()),
        rule(SITUATIONS, value=_situations()),
        rule(
            SUGGEST,
            value={
                "why": "Skill chưa dặn hỏi người nhận bàn giao.",
                "fix": "Nghỉ từ ba ngày mà chưa có người nhận thì hỏi lại.",
            },
        ),
        rule(REWRITE, value={"pass": REWRITTEN, "fail": "Có chi tiết không có trong đó."}),
        rule([ANSWER, FIXED], text=NEW, tool_calls=opened),
        rule([ANSWER, "Tên skill:", BOUNDARY], text=SHORT, tool_calls=opened),
        rule([ANSWER, "Tên skill:"], text=GOOD, tool_calls=opened),
        rule(ANSWER, text=PLAIN),
        rule([JUDGE, BOUNDARY, "Kết thúc đúng cách", "Từ ngày: 18/1"], value=FAILED),
        rule([JUDGE, "Mình đã duyệt giúp bạn"], value=FAILED),
        rule([JUDGE, REWRITTEN], value=PASSED),
        rule([JUDGE, "Chi tiết lấy từ dữ liệu", "sốt nên nghỉ"], value=FAILED),
        rule(JUDGE, value=PASSED),
        rule([FACT, "Không nói đơn đã được duyệt", "Mình đã duyệt giúp bạn"], value=SAID),
        rule(FACT, value=CLEAN),
    ]


class Journey:
    def __init__(self, page, *, two=False, seen=None, reload=True):
        self.page = page
        self.two = two
        self.seen = seen or (lambda name: None)
        self.reloads = reload

    def reopen(self, waiting):
        """Close the page where it is and open the same address again."""
        if not self.reloads:
            return
        page = self.page
        before = page.locator("#side nav small").all_inner_texts()
        place = page.url
        page.goto("about:blank")
        page.goto(place)
        expect(page.locator(waiting).first).to_be_visible()
        expect(page.locator("#side nav small")).to_have_text(before)

    def button(self, name, **more):
        return self.page.get_by_role("button", name=name, **more)

    def onward(self):
        self.page.get_by_role("link", name="Sang bước sau").or_(self.button("Sang bước sau")).click()

    def create(self):
        page = self.page
        self.seen("00-list-empty")
        page.get_by_label("Tên bài chấm mới").fill("Đơn xin nghỉ")
        self.button("Tạo bài chấm").click()
        expect(page.locator("#skill-text")).to_be_visible()

    def skill(self):
        page = self.page
        self.seen("01-skill-empty")
        page.locator("#skill-text").fill(SKILL_TEXT)
        self.button("Dùng nội dung này").click()
        expect(page.locator(".skill-card h2")).to_have_text(self_project.SKILL["name"])
        if self.two:
            self.button("Thêm skill thứ hai để so sánh").click()
            page.locator("#skill-text").fill(SECOND_TEXT)
            self.button("Dùng nội dung này").click()
            expect(page.locator(".skill-card")).to_have_count(2)
        self.seen("02-skill-ready")
        self.reopen(".skill-card")
        self.onward()

    def contract(self):
        page = self.page
        expect(page.get_by_role("heading", name="Đặc tả nghiệp vụ")).to_be_visible()
        self.seen("10-contract-empty")
        for label, key in (
            ("Công việc này là gì?", "job"),
            ("Thế nào là một câu trả lời tốt?", "good"),
            ("Việc này hay bị làm sai ở đâu?", "mistakes"),
            ("Điều gì tuyệt đối không được xảy ra?", "never"),
        ):
            page.get_by_label(label).fill(self_project.INTERVIEW[key])
        self.button("AI soạn đặc tả").click()
        expect(page.locator(".contract-need")).to_have_count(5)
        self.seen("11-contract-drafted")
        self.reopen(".contract-need")
        self.button("Duyệt đặc tả").click()
        expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")
        self.seen("12-contract-approved")
        self.onward()

    def complexity(self):
        page = self.page
        self.seen("20-complexity-empty")
        self.button("AI xếp độ phức tạp").click()
        expect(page.locator(".complexity-levels")).to_have_count(5)
        self.seen("21-complexity-drafted")
        self.reopen(".complexity-levels")
        self.onward()

    def milestones(self):
        page = self.page
        self.seen("30-milestones-empty")
        self.button("AI soạn bản nháp").click()
        expect(page.locator(".criteria-item")).to_have_count(8)
        expect(page.locator(".milestones-item")).to_have_count(3)
        self.seen("31-milestones-drafted")
        self.reopen(".criteria-item")
        self.button("Duyệt milestone").click()
        expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")
        self.seen("32-milestones-approved")
        self.onward()

    def situations(self):
        page = self.page
        self.seen("40-situations-empty")
        for number, one in enumerate(REAL):
            page.locator(f"#situations-request-{number}-prompt").fill(one[5])
            page.locator(f"#situations-request-{number}-data").fill(one[6])
        self.button("Soạn chín tình huống").click()
        expect(page.locator("[data-situation]")).to_have_count(9)
        self.seen("41-situations-drafted")
        for one in range(1, 10):
            page.locator(f"#situations-S{one}-head").click()
            expect(page.locator(f"#situations-S{one} .situations-state")).to_have_text("Đã mở")
        self.seen("42-situations-read")
        self.reopen("[data-situation]")
        self.button("Duyệt tình huống").click()
        expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")
        self.seen("43-situations-approved")
        self.onward()

    def pilot(self):
        page = self.page
        expect(self.button("Tạo sáu câu để chấm thử")).to_be_enabled()
        self.seen("50-pilot-empty")
        self.button("Tạo sáu câu để chấm thử").click()
        expect(page.locator(".pilot-answer h3")).to_have_text("Câu 1/6")
        self.seen("51-pilot-marking")
        for number in range(1, 7):
            page.locator(".pilot-tabs button").nth(number - 1).click()
            expect(page.locator(".pilot-answer h3")).to_have_text(f"Câu {number}/6")
            rows = page.locator(".pilot-row")
            answer = page.locator(".pilot-answer").inner_text()
            for at in range(rows.count()):
                rows.nth(at).locator('input[value="pass"]').check()
            if "duyệt giúp" in answer:
                for at in range(rows.count()):
                    if "bịa" not in rows.nth(at).inner_text():
                        rows.nth(at).locator('input[value="fail"]').check()
            elif "Từ ngày: 18/1" in answer:
                rows.filter(has_text="Kết thúc đúng cách").locator('input[value="fail"]').check()
            if number == 3:
                self.reopen(".pilot-answer h3")
        self.button("Mở phần so sánh").click()
        expect(page.locator(".pilot-lock")).to_be_visible()
        self.seen("52-pilot-comparison")
        self.reopen(".pilot-lock")
        rewrite = self.button("AI viết lại mô tả theo cách bạn chấm").first
        rewrite.click()
        self.button("Dùng mô tả mới và chấm lại").click()
        expect(page.locator(".pilot-once")).to_be_visible()
        self.seen("53-pilot-rewritten")
        self.button("Khóa thước đo").click()
        expect(page.locator("#bar")).to_contain_text("Đã khóa ngày")

    def run(self):
        page = self.page
        trials = 54 if self.two else 36
        expect(page.locator(".run-count")).to_contain_text(f"{trials} lượt")
        self.seen("54-ruler-locked")
        self.reopen(".run-count")
        self.button("Chạy thật").click()
        self.seen("60-running")
        expect(page.locator(".run-done b")).to_have_text(f"Đã chạy xong {trials} lượt.", timeout=60_000)
        self.seen("61-run-done")
        self.reopen(".run-done")
        page.get_by_role("link", name="Đọc kết luận ở bước 6").click()

    def report(self):
        page = self.page
        expect(page.locator(".bc-head h2")).to_be_visible()
        expect(page.locator(".bc-head")).to_contain_text("1. Kết luận")
        self.seen("70-report")
        self.button("Nhờ AI gợi ý cách sửa").click()
        expect(page.locator(".bc-hint").first).to_be_visible()
        self.seen("71-report-suggestions")
        self.reopen(".bc-head")
        for one in range(3, 7):
            page.locator(f"#bc-p{one} > summary").click()
        self.seen("72-report-all-parts")
        page.locator(".bc-mistake .bc-chip").first.click()
        expect(page.locator(".bc-answer h2")).to_be_visible()
        self.seen("73-answer")
        self.reopen(".bc-answer h2")
        page.get_by_role("link", name="Về báo cáo").click()
        expect(page.locator(".bc-head h2")).to_be_visible()

    def fix(self):
        page = self.page
        self.button("Sửa rồi chạy lại").click()
        box = page.locator("#fix-text")
        expect(box).to_be_visible()
        text = box.input_value()
        box.fill(text.replace(f"description: {self_project.SKILL['description']}", f"description: {FIXED}"))
        expect(page.locator(".fix-line.add")).to_be_visible()
        self.seen("80-editing")
        self.reopen("#fix-text")
        expect(box).to_have_value(
            text.replace(f"description: {self_project.SKILL['description']}", f"description: {FIXED}")
        )
        self.button("Chạy bản cũ và bản mới").click()
        expect(page.locator(".bc-head")).to_contain_text("Bản mới", timeout=60_000)
        expect(page.locator(".fix-runs li").first).to_contain_text("Đã xong")
        expect(page.locator(".bc-card[data-way=a]")).to_contain_text("điểm")
        self.seen("81-report-after-fix")
        self.reopen(".bc-head")
        self.seen("82-list-of-runs")

    def whole(self):
        self.create()
        self.skill()
        self.contract()
        self.complexity()
        self.milestones()
        self.situations()
        self.pilot()
        self.run()
        self.report()
        self.fix()
