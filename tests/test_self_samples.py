import json

import pytest
from playwright.sync_api import expect
from preview import VIEWER


def test_the_homepage_shows_the_bundled_scores_and_conclusions(mentor):
    page = mentor("")
    catalog = json.loads((VIEWER / "data/packs.json").read_text(encoding="utf-8"))
    tasks = page.locator(".tasks > li")
    expect(tasks).to_have_count(len(catalog))
    for index, example in enumerate(catalog):
        expect(tasks.nth(index).locator("h3")).to_have_text(example["title"])
        for way in example["ways"]:
            expect(tasks.nth(index)).to_contain_text(f"{way['score']}/100 điểm")
        expect(tasks.nth(index)).not_to_contain_text("undefined")


@pytest.mark.parametrize("example", ["bao-gia", "phong-van"])
def test_a_bundled_example_opens_its_saved_report(mentor, example):
    page = mentor(example)
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")
    expect(page.locator(".flag.plain")).to_contain_text("Ví dụ có sẵn.")
    expect(page.locator(".bc-card")).to_have_count(3)
