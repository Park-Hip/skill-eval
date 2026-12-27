import json
from pathlib import Path

import pytest
import self_v4_run
from playwright.sync_api import expect
from self_v4_run import MIXED, RUN, trials
from test_self_report import FINE, cells, show, small

BUTTON = "Tải toàn bộ kết quả"
SAMPLE = "hoan-cong-tac-phi"
PROJECT = f"vi-du-{SAMPLE}"
NAME = f"ket-qua-{PROJECT}.json"
AWKWARD = '\n</textarea><b>&amp;</b> \r\n\u2028 \U0001f600 "\\'
SCORES = [".v4-conclusion", ".v4-total b", ".v4-board .v4-points"]
FAKE = """window.claude = { use: async (name) => name === "downloads" ? { save: async (file) => {
  window.times = (window.times ?? 0) + 1;
  const code = (window.refuse ?? [])[window.times - 1];
  if (code) throw { code };
  window.saved = file;
} } : null };"""


def seeded(mentor, change: str | None = None):
    given = self_v4_run.run()
    sample = {"id": SAMPLE, "cut": "Bản rút gọn.", "limits": ["Ví dụ tự soạn."]}
    project = given["frozen"] | {"id": PROJECT, "sample": sample}
    given = given | {
        "project": PROJECT,
        "frozen": project,
        "grounds": {"a": {"expert": {"checked": True, "by": "Kế toán"}}},
        "suggestions": {"a": {"M2": {"why": "Vì sao.", "fix": "Sửa."}}},
    }
    page = self_v4_run.show(mentor, given, trials(MIXED))
    page.evaluate(
        """async ([id, run, change]) => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          const project = await store.readProject(id);
          project.sample.stamp = project.updated_at;
          const done = { locked: run, ran: run, read: run };
          const edited = { locked: null, ran: run, contract: { ...project.contract, goal: change } };
          await store.writeProject({ ...project, ...(change ? edited : done) });
        }""",
        [PROJECT, RUN, change],
    )
    page.reload()
    page.wait_for_selector(".v4")
    return page, given


def scores(page) -> list:
    return [page.locator(one).all_inner_texts() for one in SCORES]


def exported(page) -> dict:
    page.get_by_role("button", name=BUTTON).click()
    expect(page.locator("#toast")).to_have_text("Đã tải toàn bộ kết quả")
    return json.loads(page.evaluate("saved.data"))


def by_id(found: list) -> list:
    return sorted(found, key=lambda one: one["id"])


def test_the_saved_file_holds_everything_and_opens_with_the_same_scores(mentor, page, browser):
    page.add_init_script(FAKE)
    page, given = seeded(mentor)
    before = scores(page)
    found = exported(page)
    assert page.evaluate("saved.filename") == NAME
    assert found.keys() == {"project", "run", "trials"}
    assert found["run"] == given
    assert by_id(found["trials"]) == by_id(trials(MIXED))
    project = found["project"]
    assert project["id"] == PROJECT
    assert [project[key] for key in ("locked", "ran", "read")] == [RUN] * 3
    assert "stamp" not in project["sample"]
    other = browser.new_context(viewport={"width": 1440, "height": 900})
    clean = other.new_page()
    problems = []
    clean.on("pageerror", lambda error: problems.append(str(error)))
    clean.route("https://**", lambda route: route.fulfill(status=200, content_type="text/css", body=""))
    body = page.evaluate("saved.data")
    clean.route(
        f"**/data/vi-du/{SAMPLE}.json",
        lambda route: route.fulfill(status=200, content_type="application/json", body=body),
    )
    clean.goto(f"{mentor.url}#{SAMPLE}")
    expect(clean.locator(".v4-total b").first).to_be_visible()
    assert scores(clean) == before
    assert problems == []
    other.close()


def test_a_skill_edited_since_the_run_is_saved_as_it_was_run(mentor, page):
    page.add_init_script(FAKE)
    page, given = seeded(mentor, "Mục tiêu đã sửa sau khi chạy.")
    project = exported(page)["project"]
    assert project["contract"] == given["frozen"]["contract"]
    assert project["id"] == PROJECT
    assert [project[key] for key in ("locked", "ran", "read")] == [RUN] * 3


def test_the_stored_run_and_trials_are_saved_without_any_rewriting(mentor, page):
    page.add_init_script(FAKE)
    page, _ = seeded(mentor)
    stored = page.evaluate(
        """async ([id, awkward]) => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          const run = await store.readStoredRun(id);
          const [first] = run.frozen.situations;
          delete first.level;
          delete first.level_why;
          first.complexity = { steps: "hard" };
          await store.updateRun(run);
          const [trial] = await store.readTrials(id);
          await store.writeTrial({ ...trial, answer: awkward });
          return { run: await store.readStoredRun(id), trials: await store.readTrials(id) };
        }""",
        [RUN, AWKWARD],
    )
    page.reload()
    page.wait_for_selector(".v4")
    found = exported(page)
    assert found["run"] == stored["run"]
    assert found["trials"] == stored["trials"]
    assert AWKWARD in [one["answer"] for one in found["trials"]]
    page.evaluate("window.refuse = [null, 'too_large']")
    page.get_by_role("button", name=BUTTON).click()
    assert json.loads(page.locator("#bc-text").input_value()) == found


def test_an_unfinished_run_is_saved_without_being_marked_as_done(mentor, page):
    page.add_init_script(FAKE)
    page, _ = seeded(mentor)
    page.evaluate(
        """async (id) => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          await store.updateRun({ ...(await store.readStoredRun(id)), finished_at: null });
        }""",
        RUN,
    )
    page.reload()
    page.wait_for_selector(".v4")
    found = exported(page)
    assert found["run"]["finished_at"] is None
    assert [found["project"][key] for key in ("locked", "ran", "read")] == [RUN, None, None]


def test_a_declined_save_can_be_tried_again(mentor, page):
    page.add_init_script(FAKE + "window.refuse = ['declined'];")
    page, _ = seeded(mentor)
    button = page.get_by_role("button", name=BUTTON)
    button.click()
    expect(page.locator("#toast")).to_have_text("Chưa tải kết quả.")
    expect(page.locator("#bc-text")).to_have_count(0)
    assert exported(page)["run"]["id"] == RUN


@pytest.mark.parametrize("code", ["too_large", "unavailable", "rejected_extension"])
def test_a_failed_save_leaves_the_whole_result_selected_to_copy(mentor, page, code):
    page.add_init_script(FAKE + f"window.refuse = ['{code}'];")
    page, _ = seeded(mentor)
    page.get_by_role("button", name=BUTTON).click()
    box = page.locator("#bc-text")
    expect(box).to_be_focused()
    expect(box).to_be_in_viewport()
    assert box.evaluate("one => one.selectionEnd - one.selectionStart === one.value.length")
    assert len(json.loads(box.input_value())["trials"]) == 27
    expect(page.locator(".bc-copy label")).to_contain_text(NAME)
    expect(page.get_by_role("button", name=BUTTON)).to_be_visible()


def test_without_the_capability_an_ordinary_browser_downloads_the_file(mentor):
    page, _ = seeded(mentor)
    with page.expect_download() as download:
        page.get_by_role("button", name=BUTTON).click()
    assert download.value.suggested_filename == NAME
    found = json.loads(Path(download.value.path()).read_text(encoding="utf-8"))
    assert len(found["trials"]) == 27
    expect(page.locator("#toast")).to_have_text("Đã tải toàn bộ kết quả")
    expect(page.locator("#bc-text")).to_have_count(0)


def test_on_claude_without_the_capability_the_result_can_also_be_copied(mentor, page):
    page.add_init_script("window.claude = { use: async () => null };")
    page, _ = seeded(mentor)
    page.get_by_role("button", name=BUTTON).click()
    expect(page.locator(".bc-copy label")).to_contain_text("Nếu không thấy tệp")
    assert len(json.loads(page.locator("#bc-text").input_value())["trials"]) == 27


def test_an_old_way_report_has_no_full_result_button(mentor):
    page = show(mentor, small(), cells(a=[FINE, FINE], none=[FINE, FINE]))
    expect(page.get_by_role("button", name="Chép báo cáo")).to_be_visible()
    expect(page.get_by_role("button", name=BUTTON)).to_have_count(0)
