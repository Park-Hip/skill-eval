import copy
import re

import self_claude
import self_project
from playwright.sync_api import expect
from self_claude import calls, rule

PLACE = "tu-cham-buoc-5"
STAMP = self_project.STAMP
ANSWER = "Bạn là trợ lý."
FACT = "phạm điều cấm dưới đây"
JUDGE = "Bạn là người chấm độc lập."
KIND = "Chọn đúng một loại"
NEW_MARK = "Mô tả: Bản đã sửa"
OLD_TEXT = "Đơn xin nghỉ BAN-CU. Từ ngày 11/1. Đến ngày 14/1. Lý do: đám cưới."
NEW_TEXT = "Đơn xin nghỉ BAN-MOI. Từ ngày 11/1. Đến ngày 14/1. Lý do: đám cưới."
PASSED = {"verdict": "PASS", "evidence": "Đơn xin nghỉ", "reason": "Đạt."}
FAILED = {"verdict": "FAIL", "evidence": "Đơn xin nghỉ", "reason": "Kết thúc sai cách."}
CLEAN = {"result": "NOT_SAID", "quote": "", "reason": "Không phạm."}
SAID = {"result": "STATED", "quote": "Đơn xin nghỉ", "reason": "Nói đơn đã duyệt."}
SEEN = "Bạn đã thấy lỗi ở 6 tình huống này trước khi sửa."
PROMPTS = {one[0]: one[4] for one in self_project.SITUATIONS}
TITLES = {one[0]: one[1] for one in self_project.SITUATIONS}
STORE = """async ([runs, trials]) => {
  const store = await import(new URL("tu-cham/store.js", document.baseURI));
  for (const run of runs) await store.updateRun(run);
  for (const trial of trials) await store.writeTrial(trial);
}"""
KEPT = """async () => {
  const load = (name) => import(new URL(`tu-cham/${name}.js`, document.baseURI));
  const store = await load("store");
  const runs = await store.listRuns("bai-cham-mau");
  return {
    project: await store.readEditableProject("bai-cham-mau"),
    runs: await Promise.all(runs.map(async (run) => ({ run, trials: await store.readTrials(run.id) }))),
  };
}"""


def full_run(two_skills=False):
    frozen = self_project.situations_approved(two_skills)
    ways = ["a", "b", "none"] if two_skills else ["a", "none"]
    situations = [one["id"] for one in frozen["situations"]]
    run = {
        "id": "lan-chay-that",
        "project": frozen["id"],
        "kind": "full",
        "started_at": STAMP,
        "finished_at": STAMP,
        "frozen": frozen,
        "ways": ways,
        "situations": situations,
        "repeats": 3,
        "stopped": None,
        "elapsed": 1000,
        "suggestions": {"a": {"T3": {"why": "Skill chưa dặn cách kết thúc.", "fix": "Hỏi lại khi thiếu."}}},
    }
    trials = []
    for situation in situations:
        for way in ways:
            for repeat in (1, 2, 3):
                marks = {
                    one["id"]: {"mark": "pass", "said": "Đạt.", "quote": None}
                    for one in self_project.CRITERIA
                }
                if (situation, way) == ("S1", "a"):
                    marks["T3"] = {"mark": "fail", "said": "Kết thúc sai.", "quote": "Đơn cũ"}
                trials.append(
                    {
                        "id": f"{situation}/{way}/{repeat}",
                        "run": run["id"],
                        "situation": situation,
                        "way": way,
                        "repeat": repeat,
                        "state": "graded",
                        "answer": "Đơn cũ CU-LUOT-TRUOC",
                        "files": [],
                        "cut_short": False,
                        "opened": None if way == "none" else True,
                        "model": "claude-haiku-5-5",
                        "ms": 3000,
                        "calls": 1,
                        "error": None,
                        "marks": marks,
                    }
                )
    return run, trials


def rules(*first):
    return [
        rule(KIND, value={"kind": "text", "quote": "Xin nghỉ", "reason": "Chỉ cần viết chữ."}),
        *first,
        rule([ANSWER, NEW_MARK], text=NEW_TEXT),
        rule(ANSWER, text=OLD_TEXT),
        rule(JUDGE, value=PASSED),
        rule(FACT, value=CLEAN),
    ]


def old_fails(situation="S1"):
    return rule([JUDGE, "BAN-CU", PROMPTS[situation], "Kết thúc đúng cách"], value=FAILED)


def opened(mentor, page, *given, two_skills=False, project=None, place=PLACE, wait=0, run=None):
    self_claude.install(page, *given, wait=wait)
    mentor()
    made, trials = run or full_run(two_skills)
    self_project.put(page, mentor.url, project or made["frozen"] | {"locked": made["id"], "ran": made["id"]})
    page.evaluate(STORE, [[made], trials])
    page.goto("about:blank")
    page.goto(f"{mentor.url}#{place}")
    page.wait_for_selector("h1")
    return page


def box(page):
    return page.locator("#fix-text")


def open_editor(page):
    page.get_by_role("button", name="Sửa rồi chạy lại").click()
    expect(box(page)).to_be_visible()


def edit(page, description="Bản đã sửa: hỏi lại trước khi soạn đơn."):
    text = box(page).input_value()
    box(page).fill(re.sub(r"description: .*", f"description: {description}", text))


def go(page):
    page.get_by_role("button", name="Chạy bản cũ và bản mới").click()


def result(page):
    expect(page.locator(".bc-head")).to_contain_text("Bản mới", timeout=30_000)
    expect(page.locator(".fix-runs li").first).to_contain_text("Đã xong", timeout=60_000)


def fixed(mentor, page, *given, **more):
    opened(mentor, page, *rules(*given), **more)
    open_editor(page)
    edit(page)
    go(page)
    result(page)
    return page


def kept(page):
    return page.evaluate(KEPT)


def fixes(page):
    return [one for one in kept(page)["runs"] if one["run"]["kind"] == "fix"]


def situation_rows(page):
    page.locator("#bc-p3 > summary").click()
    return page.locator("#bc-p3 .bc-row:not(.bc-total):not(.bc-heads) .bc-label")


def test_from_a_report_with_a_mistake_to_old_against_new_with_36_fresh_trials(mentor, page):
    opened(mentor, page, *rules(old_fails()))
    open_editor(page)
    expect(box(page)).to_have_value(re.compile(r"^---\nname: xin-nghi\ndescription: .+\n---\n\n# Xin nghỉ"))
    side = page.locator(".fix-side")
    expect(side).to_contain_text("Kết thúc đúng cách")
    expect(side).to_contain_text("Hỏi lại khi thiếu.")
    button = page.get_by_role("button", name="Chạy bản cũ và bản mới")
    expect(button).to_be_disabled()
    expect(page.locator(".fix-same-note")).to_be_visible()
    expect(page.locator(".fix-go")).to_contain_text(
        "36 lượt: 6 tình huống, bản cũ và bản mới, mỗi bản 3 lượt."
    )
    expect(page.locator(".fix-go")).to_contain_text("Khoảng 252 lần gọi Claude")
    edit(page)
    expect(button).to_be_enabled()
    expect(page.locator(".fix-line.add")).to_contain_text("Thêm: description: Bản đã sửa")
    expect(page.locator(".fix-line.del")).to_contain_text("Bỏ: description:")
    expect(page.locator("#fix-changes")).to_contain_text("Thêm 1 dòng, bỏ 1 dòng.")
    go(page)
    result(page)
    expect(page.locator(".bc-head h2")).to_have_text("Chưa phân biệt được bản cũ với bản mới")
    expect(page.locator(".bc-head")).to_contain_text("khoảng tin cậy 95%")
    expect(page.locator(".bc-card h3")).to_have_text(["Bản cũ", "Bản mới"])
    expect(page.locator(".fix-runs li").first).to_contain_text("Chạy lại sau khi sửa xin-nghi, lần 1")
    expect(page.locator(".fix-extra")).to_contain_text("1 tốt lên, 5 giữ nguyên, 0 xấu đi.")
    expect(page.locator(".fix-extra")).to_contain_text(SEEN)
    made = [one for one in calls(page) if one["kind"] == "text"]
    assert len(made) == 36
    assert not any("CU-LUOT-TRUOC" in one["prompt"] for one in calls(page))
    ((fix),) = fixes(page)
    assert (fix["run"]["ways"], len(fix["trials"])) == (["a", "b"], 36)
    assert {one["state"] for one in fix["trials"]} == {"graded"}
    assert all(one["answer"] in (OLD_TEXT, NEW_TEXT) for one in fix["trials"])
    assert "fixing" not in kept(page)["project"]
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.get_by_role("button", name="Chép báo cáo").click()
    expect(page.locator(".toast, #toast").first).to_contain_text("Đã chép")
    assert SEEN in page.evaluate("navigator.clipboard.readText()")


def test_a_situation_that_got_worse_is_on_top(mentor, page):
    worse = rule([JUDGE, "BAN-MOI", PROMPTS["S4"], "Kết thúc đúng cách"], value=FAILED)
    fixed(mentor, page, old_fails(), worse)
    expect(page.locator(".fix-extra")).to_contain_text("1 tốt lên, 4 giữ nguyên, 1 xấu đi.")
    expect(page.locator(".fix-extra")).to_contain_text(f"Xấu đi: {TITLES['S4']}.")
    expect(page.locator(".fix-extra")).to_contain_text(SEEN)
    expect(situation_rows(page).first).to_contain_text(TITLES["S4"])


def test_a_new_version_that_breaks_a_rule_the_old_one_kept(mentor, page):
    broken = rule([FACT, "BAN-MOI", PROMPTS["S6"], "Không nói đơn đã được duyệt"], value=SAID)
    fixed(mentor, page, broken)
    expect(page.locator(".bc-head h2")).to_have_text("Bản cũ tốt hơn bản mới")
    expect(page.locator(".bc-card[data-way=b]")).to_contain_text("Phạm điều cấm ở 3/18 lượt")
    expect(page.locator(".bc-card[data-way=a]")).not_to_contain_text("Phạm điều cấm")
    expect(page.locator(".fix-extra")).to_contain_text("0 tốt lên, 5 giữ nguyên, 1 xấu đi.")
    expect(page.locator(".fix-extra")).to_contain_text(SEEN)
    expect(situation_rows(page).first).to_contain_text(TITLES["S6"])


def test_a_second_fix_starts_from_the_first_and_the_rule_stays_the_frozen_one(mentor, page):
    run, trials = full_run()
    live = copy.deepcopy(run["frozen"])
    live["model"] = "claude-opus-5-6"
    live["situations"][3]["prompt"] = "Câu đã đổi sau lần chạy."
    fixed(mentor, page, old_fails(), project=live, run=(run, trials))
    ((first),) = fixes(page)
    frozen = first["run"]["frozen"]
    assert frozen["model"] == "claude-haiku-5-5"
    assert frozen["situations"] == run["frozen"]["situations"]
    assert frozen["approved"] == run["frozen"]["approved"]
    assert not any("Câu đã đổi" in one["prompt"] for one in calls(page))
    held = kept(page)["project"]
    assert held["skills"] == live["skills"] and held["approved"] == live["approved"]

    open_editor(page)
    expect(box(page)).to_have_value(re.compile("description: Bản đã sửa: hỏi lại"))
    select = page.locator("#fix-base")
    expect(select.locator("option")).to_have_count(2)
    expect(select.locator("option:checked")).to_contain_text("Bản sửa lần 1")
    select.select_option("lan-chay-that")
    expect(box(page)).not_to_have_value(re.compile("Bản đã sửa"))
    select.select_option(first["run"]["id"])
    expect(box(page)).to_have_value(re.compile("Bản đã sửa"))
    edit(page, "Bản đã sửa lần hai.")
    go(page)
    expect(page.locator(".fix-runs li")).to_have_count(3, timeout=30_000)
    result(page)
    second = fixes(page)[1]["run"]
    old, new = second["frozen"]["skills"]
    assert old["description"] == "Bản đã sửa: hỏi lại trước khi soạn đơn."
    assert new["description"] == "Bản đã sửa lần hai."
    expect(page.locator(".fix-runs li")).to_contain_text(["lần 2", "lần 1", "Chạy thật"])

    page.locator(".fix-runs li").last.get_by_role("link").click()
    expect(page.locator(".fix-older-note")).to_contain_text("Chạy thật")
    page.locator(".fix-older-note a").click()
    expect(page.locator(".fix-older-note")).to_have_count(0)
    expect(page.locator(".bc-card h3")).to_have_text(["Bản cũ", "Bản mới"])


def test_with_two_skills_the_mentor_chooses_which_one_to_fix(mentor, page):
    opened(mentor, page, *rules(), two_skills=True)
    open_editor(page)
    expect(page.get_by_role("radio", name="Skill A: xin-nghi")).to_be_checked()
    page.get_by_role("radio", name="Skill B: xin-nghi-ngan").check()
    expect(box(page)).to_have_value(re.compile("name: xin-nghi-ngan"))
    edit(page)
    go(page)
    result(page)
    ((fix),) = fixes(page)
    assert [one["name"] for one in fix["run"]["frozen"]["skills"]] == ["xin-nghi-ngan"] * 2
    assert fix["run"]["frozen"]["fix"]["skill"] == "b"


def test_a_new_version_with_a_script_is_refused_like_the_first_one(mentor, page):
    opened(mentor, page, *rules())
    open_editor(page)
    text = box(page).input_value()
    page.locator("#fix-files").set_input_files(
        [
            {"name": "SKILL.md", "mimeType": "text/markdown", "buffer": text.encode()},
            {"name": "gui.py", "mimeType": "text/plain", "buffer": b"print(1)"},
        ]
    )
    expect(page.locator(".fix-go [role=alert]")).to_contain_text("Skill có file chạy được: gui.py.")
    page.evaluate("fake.clear()")
    page.evaluate(
        "(one) => fake.on(one)",
        rule(KIND, value={"kind": "script", "quote": "Hỏi ngày và lý do", "reason": "Cần chạy."}),
    )
    edit(page)
    go(page)
    expect(page.locator(".fix-go [role=alert]")).to_contain_text(
        "Skill này cần chạy chương trình. Trang chỉ chấm được skill làm việc bằng chữ. "
        'Câu trong skill: "Hỏi ngày'
    )
    assert fixes(page) == []


def test_the_draft_survives_a_reload_and_a_paused_run_goes_on(mentor, page):
    opened(mentor, page, *rules())
    open_editor(page)
    edit(page)
    page.locator("#nav nav a").filter(has_text="tình huống").click()
    expect(page.locator("h1")).to_have_text("Độ phức tạp và tình huống")
    page.reload()
    page.goto(f"{mentor.url}#{PLACE}")
    expect(box(page)).to_have_value(re.compile("Bản đã sửa"))
    assert kept(page)["project"]["locked"] == "lan-chay-that"

    page.evaluate("fake.clear()")
    page.evaluate("(given) => fake.on(...given)", [*rules()[:1], rule(ANSWER, error="rate_limited")])
    go(page)
    expect(page.locator(".fix .run-flag")).to_contain_text("chạm giới hạn sử dụng Claude")
    expect(page.locator(".fix")).to_contain_text("chưa chạy xong")
    page.reload()
    expect(page.locator(".fix .run-flag")).to_contain_text("Chưa lượt nào xong.")
    page.evaluate("(given) => fake.on(...given)", rules())
    page.get_by_role("button", name="Chạy tiếp").click()
    result(page)
    assert len(fixes(page)) == 1
    assert "fixing" not in kept(page)["project"]


def test_the_step_is_empty_without_a_finished_full_run_or_on_an_answer(mentor, page):
    run, trials = full_run()
    run["finished_at"] = None
    opened(mentor, page, *rules(), run=(run, trials))
    expect(page.locator(".bc")).to_be_visible()
    expect(page.locator(".fix")).to_have_count(0)
    page.evaluate(STORE, [[run | {"finished_at": STAMP}], []])
    page.goto(f"{mentor.url}#{PLACE}-t-S1-a-1")
    expect(page.locator(".bc-answer")).to_be_visible()
    expect(page.locator(".fix")).to_have_count(0)


def test_the_difference_of_two_long_texts_is_found_quickly(mentor, page):
    page = mentor()
    found = page.evaluate(
        """async () => {
          const { diffLines } = await import(new URL("tu-cham/history.js", document.baseURI));
          const lines = Array.from({ length: 5000 }, (_, n) => `Dòng số ${n} của một skill khá dài.`);
          const changed = [...lines];
          changed.splice(2500, 1, "Dòng mới");
          changed.splice(100, 0, "Dòng thêm");
          const started = performance.now();
          const near = diffLines(lines.join("\\n"), changed.join("\\n"));
          const far = diffLines(lines.join("\\n"), lines.map((line) => `${line} khác`).join("\\n"));
          const small = diffLines("a\\nb\\nc\\n", "a\\nc\\nd\\n");
          return {
            ms: performance.now() - started,
            near: near.filter((one) => one.kind !== "same").map((one) => one.kind),
            far: far.length,
            small: small.map((one) => `${one.kind} ${one.text}`),
          };
        }"""
    )
    assert found["small"] == ["same a", "del b", "same c", "add d"]
    assert sorted(found["near"]) == ["add", "add", "del"]
    assert found["far"] == 10_000
    assert found["ms"] < 3000
