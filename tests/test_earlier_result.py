import json

import preview
from playwright.sync_api import Page, expect
from project import ROOT

EARLIER = ROOT / "archive" / "v0.1"


def test_the_v0_1_result_still_opens(page: Page):
    problems = []
    page.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: problems.append(str(error)))
    with preview.serve(EARLIER) as url:
        page.goto(f"{url}site/")
        expect(page.get_by_role("table", name="So sánh hai cách chạy")).to_be_visible()
        page.goto(f"{url}site/#/trial/C01-SKILL")
        expect(page.get_by_role("heading", level=1)).to_contain_text("C01")
    assert problems == []


def test_the_v0_1_batch_is_kept_with_what_it_was_graded_by():
    (path,) = (EARLIER / "artifacts" / "batches").glob("*/run.json")
    run = json.loads(path.read_text(encoding="utf-8"))
    gold = json.loads((EARLIER / "artifacts" / "gold.json").read_text(encoding="utf-8"))
    shown = json.loads((EARLIER / "site" / "data" / "run.json").read_text(encoding="utf-8"))
    assert run["metadata"]["run_id"] == shown["metadata"]["run_id"] == "20261223T022715Z"
    assert [trial["verdict"] for trial in shown["trials"]] == ["PASS"] * 8
    assert gold["input_hashes"] == run["metadata"]["input_hashes"]
