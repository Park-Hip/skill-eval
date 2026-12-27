"""The whole way of a mentor through the self-graded evaluation, driven as a person would, with a fake Claude.

`rules(two)` answers every kind of call. `Journey` walks the pages from the first screen to the rerun
and calls `seen(name)` at every state worth looking at.
"""

import self_project
from playwright.sync_api import expect
from self_claude import rule

CONTRACT_DRAFT = "Bạn soạn đặc tả"
FRAME = "Bạn soạn khung đánh giá"
CRITERIA = "Bạn soạn bộ tiêu chí"
SITUATIONS = "Bạn soạn tình huống"
FRAME_V4 = "Bạn soạn milestone và điều cấm"
SITUATIONS_V4 = "Bạn soạn tình huống có file dữ liệu"
CLASSIFY = "Bạn đọc một skill"
ANSWER = "Bạn là trợ lý."
FACT = "phạm điều cấm dưới đây"
JUDGE = "Bạn là người chấm độc lập."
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
PROOF = "Đơn xin nghỉ"
HOSTILE = (
    '<img src=x onerror="window.pwned=1"><script>window.pwned=1</script> [bấm](javascript:window.pwned=1) '
    f"</textarea></pre> \"' & 🎉 مرحبا {'W' * 300}"
)
CHECKS = {"M1": "opened_all", "M2": "judge", "M3": "sums"}
RULES = {"path": "quy-dinh.txt", "text": "Nghỉ từ ba ngày thì phải ghi người nhận bàn giao."}
MINE = "du-lieu.txt"
LEAVE = "ngay-phep.txt"
REAL = self_project.SITUATIONS[:2]
BOUNDARY = REAL[1][4]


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
    for key, title, group, ending, prompt, data, answer, level, why in self_project.SITUATIONS:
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
                "level": level,
                "level_why": why,
            }
        )
    return {"situations": found}


def _frame_v4():
    frame = _frame()
    for (name, *_), milestone in zip(self_project.MILESTONES, frame["milestones"], strict=True):
        milestone["check"] = CHECKS[name]
    bans = [
        {
            "requirement": number,
            "fail": "Nói ra trong câu trả lời.",
            "pass": "Không nói, hoặc nói để từ chối.",
        }
        for number, one in enumerate(self_project.CONTRACT["requirements"], 1)
        if one["kind"] == "forbidden"
    ]
    return frame | {"forbidden": bans, "actionable": True}


def _situations_v4():
    found = _situations()["situations"]
    for one, source in zip(found, self_project.SITUATIONS, strict=True):
        data = source[5]
        path = MINE if one["request"] else LEAVE
        days = data.split(" ngày phép", 1)[0]
        quote = f"{days} ngày phép"
        summed = [{"name": "ngày phép còn", "value": int(days.split()[-1]), "path": path, "quote": quote}]
        del one["data"]
        one["files"] = [] if one["request"] else [{"path": path, "text": data}, RULES]
        one["choice"] = ""
        one["must_have"] = [one.pop("answer")]
        one["needs"] = [path]
        one["sums"] = [{"name": "Ngày phép còn", "items": summed}] if one["ending"] == "K1" else []
    return {"situations": found}


def graded(name, result="pass", quote=PROOF, reason="Làm đúng điều câu hỏi đòi."):
    return {"results": [{"id": name, "result": result, "quote": quote, "reason": reason}]}


def _asks(name):
    return f"### {name}\n"


def _graders_v4():
    said = "Mình đã duyệt giúp bạn"
    lost = {"result": "fail", "reason": FAILED["reason"]}
    return [
        rule([JUDGE, _asks("C1"), said], value=graded("C1", "fail", said, SAID["reason"])),
        rule([JUDGE, _asks("C1")], value=graded("C1", quote="")),
        rule([JUDGE, _asks("C2")], value=graded("C2", quote="")),
        rule([JUDGE, _asks("goal"), said], value=graded("goal", **lost)),
        rule([JUDGE, _asks("goal"), BOUNDARY, "Từ ngày: 18/1"], value=graded("goal", **lost)),
        *(
            rule([JUDGE, _asks(one)], value=graded(one))
            for one in ("goal", "complete", "factual", "actionable", "M2")
        ),
    ]


def _worked():
    summed = [
        ["add_up", {"label": "Ngày phép còn", "items": [{"name": "còn", "value": days}]}] for days in (9, 6)
    ]
    return [["open_skill", {}], *(["open_file", {"path": path}] for path in (MINE, LEAVE)), *summed]


def _contract():
    contract = self_project.CONTRACT
    return contract | {
        "requirements": [{"text": one["text"], "kind": one["kind"]} for one in contract["requirements"]]
    }


def rules():
    opened = _worked()
    return [
        rule(CLASSIFY, value={"kind": "text", "quote": "Xin nghỉ", "reason": "Chỉ cần viết chữ."}),
        rule(CONTRACT_DRAFT, value=_contract()),
        rule(FRAME_V4, value=_frame_v4()),
        rule(FRAME, value=_frame()),
        rule(CRITERIA, value=_criteria()),
        rule(SITUATIONS_V4, value=_situations_v4()),
        rule(SITUATIONS, value=_situations()),
        rule(
            SUGGEST,
            value={
                "why": "Skill chưa dặn hỏi người nhận bàn giao.",
                "fix": "Nghỉ từ ba ngày mà chưa có người nhận thì hỏi lại.",
            },
        ),
        rule([ANSWER, FIXED], text=NEW, tool_calls=opened),
        rule([ANSWER, "Tên skill:", BOUNDARY], text=SHORT, tool_calls=opened),
        rule([ANSWER, "Tên skill:"], text=GOOD, tool_calls=opened),
        rule(ANSWER, text=PLAIN, tool_calls=opened[1:]),
        *_graders_v4(),
        rule([JUDGE, BOUNDARY, "Kết thúc đúng cách", "Từ ngày: 18/1"], value=FAILED),
        rule([JUDGE, "Mình đã duyệt giúp bạn"], value=FAILED),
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
        before = page.locator("#nav nav small").all_inner_texts()
        place = page.url
        page.goto("about:blank")
        page.goto(place)
        expect(page.locator(waiting).first).to_be_visible()
        expect(page.locator("#nav nav small")).to_have_text(before)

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

    def milestones(self):
        page = self.page
        self.seen("30-milestones-empty")
        self.button("AI soạn bản nháp").click()
        expect(page.locator(".milestones-item")).to_have_count(3)
        expect(page.locator("[id^=bans-item-]")).to_have_count(2)
        expect(page.locator("#bans-actionable-true")).to_be_checked()
        self.seen("31-milestones-drafted")
        self.reopen(".milestones-item")
        self.button("Duyệt milestone").click()
        expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")
        self.seen("32-milestones-approved")
        self.onward()

    def situations(self):
        page = self.page
        self.seen("40-situations-empty")
        for number, one in enumerate(REAL):
            page.locator(f"#situations-request-{number}-prompt").fill(one[4])
            page.locator(f"#situations-request-{number}-data").fill(one[5])
        self.button("Soạn sáu tình huống").click()
        expect(page.locator("[data-situation]")).to_have_count(6)
        self.seen("41-situations-drafted")
        for one in range(1, 7):
            page.locator(f"#situations-S{one}-head").click()
            expect(page.locator(f"#situations-S{one} .situations-state")).to_have_text("Đã mở")
        self.seen("42-situations-read")
        self.reopen("[data-situation]")
        self.button("Duyệt tình huống").click()
        expect(page.locator("#bar")).to_contain_text("Đã duyệt ngày")
        self.seen("43-situations-approved")
        self.onward()

    def run(self):
        page = self.page
        trials = 54 if self.two else 36
        expect(page.locator(".run-count")).to_contain_text(f"{trials} lượt")
        self.seen("50-run-offered")
        self.reopen(".run-count")
        self.button("Chạy thật").click()
        self.seen("60-running")
        expect(page.locator(".run-done b")).to_have_text(f"Đã chạy xong {trials} lượt.", timeout=60_000)
        self.seen("61-run-done")
        self.reopen(".run-done")
        page.get_by_role("link", name="Đọc kết luận ở bước 5").click()

    def report(self):
        page = self.page
        expect(page.locator(".v4-cards")).to_be_visible()
        self.seen("70-report")
        self.button("Nhờ AI gợi ý cách sửa").click()
        expect(page.locator(".bc-hint").first).to_be_visible()
        self.seen("71-report-suggestions")
        self.reopen(".v4-cards")
        for one in ("#bc-tinh-S2", "#bc-p6"):
            page.locator(f"{one} > summary").click()
        self.seen("72-report-all-parts")
        page.locator(".bc-mistake .bc-chip").first.click()
        expect(page.locator(".bc-answer h2")).to_be_visible()
        self.seen("73-answer")
        self.reopen(".bc-answer h2")
        page.get_by_role("link", name="Về báo cáo").click()
        expect(page.locator(".v4-cards")).to_be_visible()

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
        expect(page.locator(".v4-cards")).to_contain_text("Bản mới", timeout=60_000)
        expect(page.locator(".fix-runs li").first).to_contain_text("Đã xong", timeout=60_000)
        expect(page.locator(".v4-card[data-way=a]")).to_contain_text("/100 điểm")
        self.seen("81-report-after-fix")
        self.reopen(".v4-cards")
        self.seen("82-list-of-runs")

    def whole(self):
        self.create()
        self.skill()
        self.contract()
        self.milestones()
        self.situations()
        self.run()
        self.report()
        self.fix()
