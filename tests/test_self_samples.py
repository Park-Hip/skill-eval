import json

import pytest
import self_claude
from playwright.sync_api import expect
from preview import RETIRED, VIEWER


def test_the_homepage_shows_the_bundled_scores_and_conclusions(retired_examples, mentor):
    page = mentor("")
    catalog = json.loads((VIEWER / "data/packs.json").read_text(encoding="utf-8"))
    catalog += json.loads((RETIRED / "packs.json").read_text(encoding="utf-8"))
    tasks = page.locator(".tasks > li")
    expect(tasks).to_have_count(len(catalog))
    for index, example in enumerate(catalog):
        expect(tasks.nth(index).locator("h3")).to_have_text(example["title"])
        if "ways" not in example:
            expect(tasks.nth(index)).to_contain_text("Chưa chạy.")
        for way in example.get("ways", []):
            expect(tasks.nth(index)).to_contain_text(f"{way['score']}/100 điểm")
        expect(tasks.nth(index)).not_to_contain_text("undefined")


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
def test_a_bundled_example_opens_its_saved_report(retired_examples, mentor, example):
    page = mentor(example)
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")
    expect(page.locator(".flag.plain")).to_contain_text("Ví dụ có sẵn.")
    expect(page.locator(".bc-card")).to_have_count(3)


def test_the_listed_scores_come_from_the_bundled_run(mentor):
    page = mentor("")
    [listed] = json.loads((VIEWER / "data/packs.json").read_text(encoding="utf-8"))
    bundled = json.loads((VIEWER / f"data/vi-du/{listed['id']}.json").read_text(encoding="utf-8"))
    ways = page.evaluate(
        """async ({ run, trials }) => {
          const { scoreRun } = await import(new URL("tu-cham/v4-score.js", document.baseURI));
          const { order, ways } = scoreRun(run, trials);
          const seen = ({ score, conclusion }) => ({ score: Math.round(score.exact), conclusion });
          return order.map((way) => ({ way, ...seen(ways[way]) }));
        }""",
        bundled,
    )
    assert [{key: one[key] for key in ("way", "score", "conclusion")} for one in listed["ways"]] == ways
    assert listed["started_at"] == bundled["run"]["started_at"]
    assert len(bundled["trials"]) == 54


def test_the_run_example_opens_its_report_with_every_answer(mentor):
    page = mentor("hoan-cong-tac-phi")
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")
    expect(page.locator(".flag.plain")).to_contain_text("chưa được kế toán xác nhận")
    expect(page.locator(".flag.plain")).not_to_contain_text("Bạn đã sửa")
    expect(page.locator(".v4-total b")).to_have_text(["98", "95", "42"])


def test_an_unrun_example_opens_unapproved_and_runs_once_its_three_parts_are_approved(mentor, page):
    self_claude.install(page)
    unrun = json.loads((VIEWER / "data/vi-du/hoan-cong-tac-phi.json").read_text(encoding="utf-8"))
    unrun["project"] |= {"approved": dict.fromkeys(unrun["project"]["approved"])}
    unrun["project"] |= dict.fromkeys(("locked", "ran", "read"))
    page.route(
        "**/data/vi-du/hoan-cong-tac-phi.json",
        lambda route: route.fulfill(json=unrun | {"run": None, "trials": []}),
    )
    mentor("hoan-cong-tac-phi")
    expect(page.locator("h1")).to_have_text("Đặc tả nghiệp vụ")
    expect(page.locator(".flag.plain")).to_contain_text("chưa được kế toán xác nhận")
    expect(page.locator('#nav nav [data-state="approved"]')).to_have_count(0)
    mentor("tu-cham-buoc-4")
    expect(page.locator("main")).to_contain_text(
        "Duyệt đủ đặc tả, milestone và tình huống rồi mới chạy được."
    )
    expect(page.get_by_role("button", name="Chạy thật", exact=True)).to_have_count(0)
    mentor("tu-cham-buoc-1")
    for heading, part in (
        ("Đặc tả nghiệp vụ", "Duyệt đặc tả"),
        ("Milestone và trách nhiệm", "Duyệt milestone"),
        ("Độ phức tạp và tình huống", "Duyệt tình huống"),
    ):
        expect(page.locator("h1")).to_have_text(heading)
        page.get_by_role("button", name=part).click()
        page.get_by_role("link", name="Sang bước sau").click()
    expect(page.locator(".run-count")).to_contain_text("54 lượt")
    expect(page.get_by_role("button", name="Chạy thật", exact=True)).to_be_enabled()
