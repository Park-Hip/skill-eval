"""The whole way of a mentor again, with the keyboard only."""

import self_project
from playwright.sync_api import expect
from self_whole import REAL, SKILL_TEXT

FOCUS = """() => {
  const at = document.activeElement;
  if (!at || at === document.body) return "lost";
  if (at.matches("h1")) return "title";
  const ringed = [at, at.closest(".skill-pick, .pilot-choice")]
    .filter(Boolean)
    .some((one) => getComputedStyle(one).outlineStyle !== "none");
  return ringed ? "shown" : "hidden";
}"""


class Keys:
    def __init__(self, page):
        self.page = page

    def focus(self):
        return self.page.evaluate(FOCUS)

    def kept(self, after):
        self.page.evaluate("new Promise((done) => setTimeout(() => requestAnimationFrame(done)))")
        assert self.focus() in ("shown", "title"), f"focus {self.focus()} after {after}"

    def to(self, target):
        expect(target).to_be_visible()
        expect(target).to_be_enabled()
        for back in ("Tab", "Shift+Tab"):
            for _ in range(400):
                if target.evaluate("(node) => node === document.activeElement"):
                    assert self.focus() == "shown", f"focus {self.focus()} on {target}"
                    return
                self.page.keyboard.press(back)
        raise AssertionError(f"the keyboard never reaches {target}")

    def press(self, target, key="Enter"):
        self.to(target)
        self.page.keyboard.press(key)

    def type(self, target, text):
        self.to(target)
        self.page.keyboard.insert_text(text)

    def button(self, name, **more):
        return self.page.get_by_role("button", name=name, **more)

    def click(self, name, done, **more):
        self.press(self.button(name, **more))
        expect(done).to_be_visible(timeout=60_000)
        self.kept(name)

    def onward(self):
        self.press(self.page.get_by_role("link", name="Sang bước sau"))
        self.kept("Sang bước sau")

    def whole(self):
        page = self.page
        bar = page.locator("#bar")
        self.type(page.get_by_label("Tên bài chấm mới"), "Đơn xin nghỉ")
        self.click("Tạo bài chấm", page.locator("#skill-text"))
        self.type(page.locator("#skill-text"), SKILL_TEXT)
        self.click("Dùng nội dung này", page.locator(".skill-card"))
        self.onward()

        for label, key in (
            ("Công việc này là gì?", "job"),
            ("Thế nào là một câu trả lời tốt?", "good"),
            ("Việc này hay bị làm sai ở đâu?", "mistakes"),
            ("Điều gì tuyệt đối không được xảy ra?", "never"),
        ):
            self.type(page.get_by_label(label), self_project.INTERVIEW[key])
        self.click("AI soạn đặc tả", page.locator(".contract-need").first)
        self.click("Duyệt đặc tả", bar.get_by_text("Đã duyệt ngày"))
        self.onward()

        self.click("AI xếp độ phức tạp", page.locator(".complexity-levels").first)
        self.onward()

        self.click("AI soạn bản nháp", page.locator(".criteria-item").nth(7))
        self.press(page.locator(".criteria-item summary").first)
        self.kept("opening a criterion")
        self.click("Duyệt milestone", bar.get_by_text("Đã duyệt ngày"))
        self.onward()

        for number, one in enumerate(REAL):
            self.type(page.locator(f"#situations-request-{number}-prompt"), one[5])
            self.type(page.locator(f"#situations-request-{number}-data"), one[6])
        self.click("Soạn chín tình huống", page.locator("[data-situation]").nth(8))
        for one in range(1, 10):
            self.press(page.locator(f"#situations-S{one}-head"))
            expect(page.locator(f"#situations-S{one} .situations-state")).to_have_text("Đã mở")
            self.kept(f"opening S{one}")
        self.click("Duyệt tình huống", bar.get_by_text("Đã duyệt ngày"))
        self.onward()

        self.click("Tạo sáu câu để chấm thử", page.locator(".pilot-answer h3"))
        for number in range(1, 7):
            if number > 1:
                self.click("Câu sau", page.locator(".pilot-answer h3", has_text=f"Câu {number}/6"))
            rows = page.locator(".pilot-row")
            for at in range(rows.count()):
                choice = rows.nth(at).locator('input[value="pass"]')
                self.to(rows.nth(at).locator("input").first)
                page.keyboard.press("Space")
                self.kept("marking")
                expect(choice).to_be_checked()
        self.click("Mở phần so sánh", page.locator(".pilot-lock"))
        self.click("Khóa thước đo", bar.get_by_text("Đã khóa ngày"))

        self.click("Chạy thật", page.locator(".run-done"))
        self.press(page.get_by_role("link", name="Đọc kết luận ở bước 6"))
        expect(page.locator(".bc-head")).to_be_visible()
        self.kept("opening the report")

        self.press(page.locator("#bc-p3 > summary"))
        self.kept("opening a part")
        self.press(page.locator(".bc-mistake .bc-chip").first)
        expect(page.locator(".bc-answer h2")).to_be_visible()
        self.kept("opening an answer")
        self.press(page.get_by_role("link", name="Về báo cáo"))
        expect(page.locator(".bc-head")).to_be_visible()

        self.click("Sửa rồi chạy lại", page.locator("#fix-text"))
        self.to(page.locator("#fix-text"))
        page.keyboard.press("Control+End")
        page.keyboard.insert_text("\nHỏi người nhận bàn giao trước.")
        self.click("Chạy bản cũ và bản mới", page.locator(".bc-head", has_text="Bản mới"))
