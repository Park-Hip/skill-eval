import json

import pytest
from playwright.sync_api import expect
from preview import RETIRED, VIEWER

CATALOG = json.loads((VIEWER / "data/packs.json").read_text(encoding="utf-8"))
ARCHIVED = json.loads((RETIRED / "packs.json").read_text(encoding="utf-8"))
PAGES = [
    ("tu-cham-skill", "Skill của bạn"),
    ("tu-cham-buoc-1", "Đặc tả nghiệp vụ"),
    ("tu-cham-buoc-2", "Milestone và trách nhiệm"),
    ("tu-cham-buoc-3", "Độ phức tạp và tình huống"),
    ("tu-cham-buoc-4", "Chạy thật và chấm"),
    ("tu-cham-buoc-5", "Kết luận và cải tiến"),
]


def test_the_first_screen_lists_only_the_travel_refund_example(mentor):
    page = mentor("")
    expect(page.locator("h1")).to_have_text("Skill của bạn đã dùng được chưa?")
    expect(page.locator(".tasks h3")).to_have_text(["Kiểm tra hoàn chi phí công tác"])
    expect(page.locator(".tasks li li small")).to_have_text(
        ["Đồng nghiệp thử được", "Cần sửa", "Chỉ để so sánh"]
    )
    page.get_by_role("link", name="Kiểm tra hoàn chi phí công tác", exact=True).click()
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")
    page.locator(".brand").click()
    expect(page.locator(".tasks h3")).to_have_count(1)
    expect(page.locator("#nav nav")).to_have_count(0)


@pytest.mark.parametrize("old", ["bao-gia", "phong-van", "bao-gia/ket-luan", "phong-van/luot-1"])
def test_a_link_to_a_removed_example_lands_on_the_first_screen(mentor, old):
    page = mentor(old)
    expect(page.locator("h1")).to_have_text("Skill của bạn đã dùng được chưa?")
    expect(page.locator(".tasks h3")).to_have_count(1)
    expect(page.locator("#nav nav")).to_have_count(0)
    mentor("tu-cham")
    page.evaluate("(old) => { location.hash = old; }", old)
    expect(page.locator("h1")).to_have_text("Skill của bạn đã dùng được chưa?")


@pytest.mark.parametrize(
    ("example", "title", "scores"),
    [
        ("bao-gia", "Ví dụ: Chọn báo giá", ["97", "88", "66"]),
        ("phong-van", "Ví dụ: Gợi ý câu hỏi phỏng vấn", ["91", "78", "44"]),
    ],
)
def test_a_removed_example_stored_in_the_browser_still_opens_with_its_old_label(
    retired_examples, mentor, example, title, scores
):
    page = mentor(example)
    expect(page.locator(".bc-card")).to_have_count(3)
    retired_examples()
    mentor("")
    page.reload()
    expect(page.locator(".tasks h3")).to_have_count(1)
    mentor()
    page.get_by_role("link", name=title, exact=True).click()
    expect(page.locator("#what b")).to_have_text(title)
    mentor("tu-cham-buoc-5")
    expect(page.locator(".bc-score > a")).to_have_text(scores)
    expect(page.locator(".legacy-scoring")).to_contain_text("Cách chấm cũ")
    mentor("tu-cham-buoc-1")
    page.get_by_label("Mục tiêu").fill("Mục tiêu người dùng đã sửa.")
    page.locator("dialog").get_by_role("button", name="Sửa", exact=True).click()
    page.get_by_label("Mục tiêu").fill("Mục tiêu người dùng đã sửa.")
    expect(page.locator(".flag.plain")).to_contain_text("Ví dụ có sẵn.")
    page.reload()
    expect(page.locator(".flag.plain")).to_contain_text("Ví dụ có sẵn.")
    expect(page.locator(".flag.plain")).not_to_contain_text("mở lại từ trang đầu")


def test_the_first_screen_shows_the_conclusions_of_every_listed_run(retired_examples, mentor):
    page = mentor("")
    expect(page.locator("h1")).to_have_text("Skill của bạn đã dùng được chưa?")
    expect(page.locator(".tasks h3")).to_have_text([one["title"] for one in CATALOG + ARCHIVED])
    expect(page.locator(".tasks li li small")).to_have_text(
        ["Đồng nghiệp thử được", "Cần sửa", "Chỉ để so sánh"]
        + ["Cần sửa", "Chưa nên dùng", "Chỉ để so sánh", "Cần sửa", "Cần sửa", "Chỉ để so sánh"]
    )
    page.get_by_role("link", name="Gợi ý câu hỏi phỏng vấn", exact=True).click()
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")
    expect(page.locator("#what b")).to_have_text("Ví dụ: Gợi ý câu hỏi phỏng vấn")
    page.locator(".brand").click()
    expect(page.locator(".tasks h3")).to_have_count(3)
    expect(page.locator("#nav nav")).to_have_count(0)


@pytest.mark.parametrize("width", [375, 768, 1440])
def test_the_first_screen_fits(mentor, width):
    page = mentor("")
    page.set_viewport_size({"width": width, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
@pytest.mark.parametrize("width", [375, 1440])
def test_every_screen_opens_and_fits(retired_examples, mentor, example, width):
    page = mentor(example)
    page.set_viewport_size({"width": width, "height": 900})
    for route, heading in PAGES:
        mentor(route)
        expect(page.locator("h1")).to_have_text(heading)
        expect(page.locator("#nav nav [aria-current=page]")).to_have_attribute("href", f"#{route}")
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (example, route)


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
def test_an_earlier_pack_link_opens_the_bundled_example(retired_examples, mentor, example):
    page = mentor(f"{example}/ket-luan")
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")
    expect(page.locator(".bc-card")).to_have_count(3)
    expect(page.locator("#nav nav a")).to_have_count(6)


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
def test_the_bundled_trials_are_saved_once_and_survive_a_reload(retired_examples, mentor, example):
    page = mentor(example)
    expected = json.loads((RETIRED / f"{example}.json").read_text(encoding="utf-8"))
    read = """async (id) => {
      const store = await import(new URL('tu-cham/store.js', document.baseURI));
      const runs = await store.listRuns(id);
      return { runs, trials: await store.readTrials(runs[0].id) };
    }"""
    before = page.evaluate(read, expected["project"]["id"])
    assert len(before["runs"]) == 1
    assert before["runs"][0] == expected["run"]
    assert sorted(before["trials"], key=lambda one: one["id"]) == sorted(
        expected["trials"], key=lambda one: one["id"]
    )
    page.reload()
    expect(page.locator(".bc-card")).to_have_count(3)
    mentor(example)
    expect(page.locator(".bc-card")).to_have_count(3)
    assert page.evaluate(read, expected["project"]["id"]) == before


def test_missing_data_says_what_to_do(self_url, page):
    page.route("https://**", lambda route: route.fulfill(status=200, content_type="text/css", body=""))
    page.route("**/data/packs.json", lambda route: route.fulfill(status=404, body=""))
    page.goto(self_url)
    expect(page.locator("h1")).to_have_text("Không tải được trang")
    expect(page.locator(".err")).to_have_text("data/packs.json: 404")


def test_the_page_loads_the_self_grading_modules_without_the_retired_result_scripts(mentor):
    page = mentor("")
    sources = page.locator("script[src]").evaluate_all(
        "scripts => scripts.map(script => script.getAttribute('src'))"
    )
    assert "tu-cham/main.js" in sources
    assert not {"data.js", "grades.js", "bao-gia/grade.js", "bao-gia/screens.js", "bao-gia/live.js"} & set(
        sources
    )
