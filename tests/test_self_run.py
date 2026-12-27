import re

import pytest
import self_claude
import self_project
from playwright.sync_api import expect
from self_claude import calls, rule

PLACE = "tu-cham-buoc-4"
ANSWER = "Bạn là trợ lý."
FACT = "phạm điều cấm dưới đây"
JUDGE = "Bạn là người chấm độc lập."
TEXT = "Đơn xin nghỉ. Từ ngày 11/1. Đến ngày 14/1. Lý do: đám cưới."

PASSED = {"verdict": "PASS", "evidence": "Đơn xin nghỉ", "reason": "Đạt."}
CLEAN = {"result": "NOT_SAID", "quote": "", "reason": "Không phạm."}
GRADES = (rule(JUDGE, value=PASSED), rule(FACT, value=CLEAN))


def answers(**more):
    return rule(ANSWER, text=TEXT, **more)


def evaluate(page, body, given=None):
    return page.evaluate(
        f"""async (given) => {{
          const load = (name) => import(new URL(`tu-cham/${{name}}.js`, document.baseURI));
          const store = await load("store");
          const runs = await load("run");
          {body}
        }}""",
        given,
    )


def stored(page):
    return evaluate(
        page,
        """const found = await store.listRuns("bai-cham-mau");
           return Promise.all(found.map((run) => runs.readProgress(run.id)));""",
    )


def opened(mentor, page, *rules, project=None, tools=True, wait=0):
    self_claude.install(page, *rules, tools=tools, wait=wait)
    return mentor(PLACE, project or self_project.situations_approved())


def start(page):
    page.get_by_role("button", name="Chạy thật").click()


def go_on(page):
    page.get_by_role("button", name="Chạy tiếp").click()


def done(page, total=36):
    expect(page.locator(".run-done b")).to_have_text(f"Đã chạy xong {total} lượt.", timeout=30_000)


def of_kind(page, kind):
    return [one for one in calls(page) if one["kind"] == kind]


def states(trials):
    return [trial["state"] for trial in trials]


def test_one_skill_runs_36_trials_and_the_estimate_is_the_number_of_calls(mentor, page):
    texts = [rule(ANSWER, text=f"Đơn xin nghỉ số {number}.", times=1) for number in range(36)]
    opened(mentor, page, *texts, *GRADES)
    offer = page.locator(".run-offer")
    expect(offer).to_contain_text("36 lượt: 6 tình huống, 2 cách chạy, mỗi cách 3 lượt.")
    expect(offer).to_contain_text("Khoảng 252 lần gọi Claude. Đây là ước tính")
    expect(offer).to_contain_text("sẽ trừ vào gói Claude của bạn")
    expect(offer).to_contain_text("Giữ tab này mở")
    start(page)
    done(page)
    made = calls(page)
    assert len(made) == 252
    assert len(of_kind(page, "text")) == 36
    assert not any(one["remembered"] or one["options"]["cache"] for one in made)
    assert {one["options"]["model"] for one in of_kind(page, "text")} == {"claude-haiku-5-5"}
    ((run, trials),) = [(one["run"], one["trials"]) for one in stored(page)]
    assert run["kind"] == "full" and run["finished_at"] and run["ways"] == ["a", "none"]
    assert states(trials) == ["graded"] * 36
    assert [trial["id"] for trial in trials[:4]] == ["S1/a/1", "S1/none/1", "S2/none/1", "S2/a/1"]
    assert [trial["id"] for trial in trials[12:14]] == ["S1/none/2", "S1/a/2"]
    cell = [trial["answer"] for trial in trials if trial["id"].startswith("S1/a/")]
    assert len(cell) == 3 and len(set(cell)) == 3
    assert {trial["opened"] for trial in trials if trial["way"] == "none"} == {None}
    assert {trial["opened"] for trial in trials if trial["way"] == "a"} == {False}
    assert all(sorted(trial["marks"]) == [f"T{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8)] for trial in trials[:2])
    page.get_by_role("link", name="Đọc kết luận ở bước 5").click()
    expect(page.locator("h1")).to_have_text("Kết luận và cải tiến")


def test_two_skills_run_54_trials_one_skill_at_a_time(mentor, page):
    opened(mentor, page, answers(), *GRADES, project=self_project.situations_approved(two_skills=True))
    expect(page.locator(".run-offer")).to_contain_text("54 lượt: 6 tình huống, 3 cách chạy")
    expect(page.locator(".run-offer")).to_contain_text("Khoảng 378 lần gọi Claude.")
    start(page)
    done(page, 54)
    made = of_kind(page, "text")
    assert len(calls(page)) == 378
    named = [(("Tên skill: xin-nghi\n" in one["prompt"]), ("xin-nghi-ngan" in one["prompt"])) for one in made]
    assert (named.count((True, False)), named.count((False, True)), named.count((False, False))) == (
        18,
        18,
        18,
    )
    ((progress),) = stored(page)
    assert [trial["way"] for trial in progress["trials"][:6]] == ["a", "b", "none", "b", "none", "a"]


def test_the_skill_is_offered_and_read_through_tools_and_nothing_of_the_ruler_is_sent(mentor, page):
    used = [
        ["open_skill", {}],
        ["read_skill_file", {"path": "mau-don.md"}],
        ["read_skill_file", {"path": "khong-co.md"}],
    ]
    opened(mentor, page, rule([ANSWER, "Tên skill:"], text=TEXT, tool_calls=used), answers(), *GRADES)
    start(page)
    done(page)
    made = of_kind(page, "text")
    project = self_project.situations_approved()
    hidden = [value for value in project["contract"].values() if isinstance(value, str)]
    hidden += [one["text"] for one in project["contract"]["requirements"]]
    hidden += [one["answer"] for one in project["situations"]]
    hidden += [one["name"] for one in project["milestones"]]
    hidden += [one["name"] for one in project["criteria"]]
    hidden += [text for one in project["criteria"] for text in one["levels"].values() if text]
    for one in made:
        assert not [text for text in hidden if text in one["prompt"]]
        assert "Người nghỉ" not in one["prompt"]
        assert project["skills"][0]["body"] not in one["prompt"]
    with_skill = [one for one in made if "Tên skill:" in one["prompt"]]
    without = [one for one in made if "Tên skill:" not in one["prompt"]]
    assert (len(with_skill), len(without)) == (18, 18)
    assert {tuple(one["options"]["tools"]) for one in with_skill} == {("open_skill", "read_skill_file")}
    assert not any("tools" in one["options"] for one in without)
    roles = {one["input"][0]["content"].split("\n\n")[0] for one in made}
    assert roles == {"Bạn là trợ lý. Hãy làm việc người dùng nhờ dưới đây."}
    asked = {one["input"][1]["content"] for one in with_skill}
    assert asked == {one["input"][1]["content"] for one in without}
    first, second, third = with_skill[0]["tools"]
    assert first["result"] == {"content": project["skills"][0]["body"], "files": ["mau-don.md"]}
    assert second["result"] == {"content": project["skills"][0]["files"][0]["text"]}
    assert third["result"]["error"] == "Không có tệp này."
    trials = stored(page)[0]["trials"]
    assert {(trial["way"], trial["opened"]) for trial in trials} == {("a", True), ("none", None)}


def test_a_project_that_makes_files_gives_every_way_the_tool_and_keeps_the_files(mentor, page):
    written = [
        ["write_file", {"path": "don.md", "content": "Bản đầu"}],
        ["write_file", {"path": "../ra-ngoai.md", "content": "x"}],
        ["write_file", {"path": "/goc.md", "content": "x"}],
        ["write_file", {"path": "C:\\goc.md", "content": "x"}],
        ["write_file", {"path": "to.md", "content": "x" * 100_001}],
        ["write_file", {"path": "./don.md", "content": "Bản sau"}],
    ]
    project = self_project.situations_approved()
    project["makes_files"] = True
    opened(mentor, page, rule(ANSWER, error="empty_completion", tool_calls=written), *GRADES, project=project)
    start(page)
    done(page)
    made = of_kind(page, "text")
    assert all("write_file" in one["options"]["tools"] for one in made)
    assert ["error" in used["result"] for used in made[0]["tools"]] == [False, True, True, True, True, False]
    trials = stored(page)[0]["trials"]
    assert all(trial["files"] == [{"path": "don.md", "text": "Bản sau"}] for trial in trials)
    assert states(trials) == ["graded"] * 36


def test_the_screen_shows_progress_but_no_result_while_running(mentor, page):
    opened(mentor, page, answers(), *GRADES, wait=150)
    start(page)
    expect(page.locator(".wait")).to_contain_text(re.compile(r"Đang chạy: xong [1-9]\d*/36 lượt"))
    expect(page.locator(".run-time")).to_contain_text("Đã chạy")
    expect(page.locator(".run-table tbody tr")).to_have_count(6)
    expect(page.locator(".run-table thead th")).to_have_text(["Tình huống", "xin-nghi", "Không dùng skill"])
    main = page.locator("#main").inner_text()
    assert not re.search(r"Điểm|Đạt|Trượt|lỗi|Phạm", main.split("Chạy thật", 1)[1])
    page.locator("#nav nav a").filter(has_text="tình huống").click()
    expect(page.locator("h1")).to_have_text("Độ phức tạp và tình huống")
    seen = len(calls(page))
    page.wait_for_function(f"fake.calls.length > {seen + 5}")
    page.locator("#nav nav a").filter(has_text="Bằng chứng").click()
    page.get_by_role("button", name="Dừng").click()
    expect(page.locator(".run-flag")).to_contain_text("Lần chạy đang tạm dừng.")
    held = len(calls(page))
    before = stored(page)[0]["trials"]
    page.wait_for_timeout(500)
    assert len(calls(page)) == held
    assert stored(page)[0]["trials"] == before
    page.evaluate("fake.wait = 0")
    go_on(page)
    done(page)
    assert len(stored(page)) == 1


def test_a_reload_leaves_the_run_paused_and_going_on_asks_nothing_twice(mentor, page):
    opened(mentor, page, answers(), *GRADES, wait=60)
    start(page)
    page.wait_for_function("document.querySelector('.run-meter')?.value >= 4")
    assert 4 <= page.locator(".run-meter").evaluate("meter => meter.value") < 36
    page.reload()
    expect(page.locator(".run-flag")).to_contain_text("Lần chạy đang tạm dừng.")
    before = stored(page)[0]["trials"]
    page.wait_for_timeout(300)
    assert calls(page) == []
    waiting = states(before).count("waiting")
    assert 0 < waiting < 36
    page.evaluate("fake.wait = 0")
    go_on(page)
    done(page)
    assert len(of_kind(page, "text")) == waiting
    after = stored(page)[0]["trials"]
    assert [trial["id"] for trial in after] == [trial["id"] for trial in before]
    assert states(after) == ["graded"] * 36
    for old, new in zip(before, after, strict=True):
        if old["state"] != "waiting":
            assert (new["answer"], new["ms"]) == (old["answer"], old["ms"])
        if old["state"] == "graded":
            assert new == old
    graded = sum(6 - len({"T1", "T2", "T3", "T4", "T6", "T8"} & set(one["marks"])) for one in before)
    assert len(of_kind(page, "json")) == graded


@pytest.mark.parametrize(
    ("code", "cause"),
    [
        ("rate_limited", "chạm giới hạn sử dụng Claude"),
        ("session_expired", "Phiên đăng nhập đã hết hạn."),
        ("not_granted", "Bạn chưa cho phép trang này dùng Claude."),
    ],
)
def test_a_stopping_fault_keeps_what_is_done_and_says_how_to_go_on(mentor, page, code, cause):
    opened(mentor, page, answers(times=5), rule(ANSWER, error=code), *GRADES)
    start(page)
    flag = page.locator(".run-flag")
    expect(flag).to_contain_text(cause)
    expect(flag).to_contain_text("Chạy tiếp")
    held = states(stored(page)[0]["trials"])
    graded = held.count("graded")
    assert (graded + held.count("answered"), held.count("waiting")) == (5, 31)
    assert graded >= 4
    expect(flag).to_contain_text(f"Đã giữ {graded} lượt xong")
    page.evaluate("fake.clear()")
    page.evaluate("(rules) => fake.on(...rules)", [answers(), *GRADES])
    go_on(page)
    done(page)
    assert len(of_kind(page, "text")) == 31


def test_an_answer_not_yet_graded_is_graded_later_without_asking_again(mentor, page):
    opened(mentor, page, answers(), rule(JUDGE, error="rate_limited"), GRADES[1])
    start(page)
    expect(page.locator(".run-flag")).to_contain_text("chạm giới hạn")
    before = stored(page)[0]["trials"]
    held = [trial for trial in before if trial["state"] == "answered"]
    assert held and all(trial["answer"] == TEXT for trial in held)
    page.evaluate("fake.clear()")
    page.evaluate("(rules) => fake.on(...rules)", [answers(), *GRADES])
    go_on(page)
    done(page)
    assert len(of_kind(page, "text")) == 36 - len(held)


def test_a_passing_fault_is_tried_once_more_and_only_the_good_attempt_counts(mentor, page):
    used = [["open_skill", {}], ["write_file", {"path": "nhap.md", "content": "nháp"}]]
    project = self_project.situations_approved()
    project["makes_files"] = True
    opened(
        mentor,
        page,
        rule([ANSWER, "Tên skill:"], error="upstream_error", tool_calls=used, times=1),
        answers(),
        *GRADES,
        project=project,
    )
    start(page)
    done(page)
    assert len(of_kind(page, "text")) == 37
    first = stored(page)[0]["trials"][0]
    assert (first["id"], first["state"], first["calls"]) == ("S1/a/1", "graded", 2)
    assert (first["opened"], first["files"]) == (False, [])


def test_a_trial_that_fails_twice_is_left_failed_and_the_run_goes_on(mentor, page):
    broken = rule([ANSWER, "đám cưới", "Tên skill:"], error="upstream_error", times=2)
    opened(mentor, page, broken, answers(), *GRADES)
    start(page)
    done(page)
    expect(page.locator(".run-flag")).to_contain_text("1 lượt thiếu kết quả vì lỗi kỹ thuật.")
    trials = stored(page)[0]["trials"]
    assert (trials[0]["state"], trials[0]["error"], trials[0]["calls"]) == ("failed", "upstream_error", 2)
    assert states(trials[1:]) == ["graded"] * 35


def test_only_what_a_technical_fault_left_out_is_done_again(mentor, page):
    broken = rule([ANSWER, "đám cưới", "Tên skill:"], error="upstream_error", times=2)
    ungraded = rule([JUDGE, "Kết thúc đúng cách"], error="upstream_error", times=2)
    opened(mentor, page, broken, ungraded, answers(), *GRADES)
    start(page)
    done(page)
    expect(page.locator(".run-flag")).to_contain_text("2 lượt thiếu kết quả vì lỗi kỹ thuật.")
    before = stored(page)[0]["trials"]
    faulty = [one["id"] for one in before if any(mark.get("error") for mark in one["marks"].values())]
    assert len(faulty) == 1
    asked = len(calls(page))
    page.get_by_role("button", name="Chạy lại phần lỗi").click()
    expect(page.get_by_role("button", name="Chạy lại phần lỗi")).to_have_count(0)
    done(page)
    after = stored(page)[0]
    assert after["run"]["finished_at"] and states(after["trials"]) == ["graded"] * 36
    assert not [mark for one in after["trials"] for mark in one["marks"].values() if "error" in mark]
    kept = [(old, new) for old, new in zip(before, after["trials"], strict=True) if old["id"] not in faulty]
    assert all(old == new for old, new in kept[1:])
    graded_by_ai = len([one for one in after["trials"][0]["marks"] if one not in ("T5", "T7")])
    assert len(calls(page)) - asked == 1 + graded_by_ai + 1


def test_a_refusal_is_not_asked_again(mentor, page):
    opened(
        mentor, page, rule([ANSWER, "đám cưới", "Tên skill:"], error="refused", times=1), answers(), *GRADES
    )
    start(page)
    done(page)
    expect(page.locator(".run-done")).to_contain_text("1 lượt không có kết quả vì Claude không trả lời được.")
    expect(page.get_by_role("button", name="Chạy lại phần lỗi")).to_have_count(0)


def test_a_dated_name_of_the_chosen_model_is_the_same_model(mentor, page):
    opened(mentor, page, answers(model="claude-haiku-5-5-20261001"), *GRADES)
    start(page)
    done(page)
    assert {trial["model"] for trial in stored(page)[0]["trials"]} == {"claude-haiku-5-5-20261001"}


def test_three_failures_in_a_row_stop_the_run_and_going_on_tries_them_again(mentor, page):
    opened(mentor, page, answers(times=2), rule(ANSWER, error="upstream_error"), *GRADES)
    start(page)
    flag = page.locator(".run-flag")
    expect(flag).to_contain_text("Ba lượt liền nhau bị lỗi kỹ thuật.")
    expect(flag).to_contain_text("thử lại một lần")
    before = states(stored(page)[0]["trials"])
    assert before.count("graded") == 2 and before.count("failed") in (3, 4)
    assert before.count("waiting") == 34 - before.count("failed")
    page.evaluate("fake.clear()")
    page.evaluate("(rules) => fake.on(...rules)", [answers(), *GRADES])
    go_on(page)
    done(page)
    assert states(stored(page)[0]["trials"]) == ["graded"] * 36
    assert len(of_kind(page, "text")) == 34


def test_an_answer_from_another_model_is_dropped_and_the_run_stops(mentor, page):
    opened(mentor, page, answers(times=3), answers(model="claude-sonnet-5-6"), *GRADES)
    start(page)
    flag = page.locator(".run-flag")
    expect(flag).to_contain_text("Claude trả lời bằng Sonnet 5.6 thay vì Haiku 5.5.")
    expect(flag).to_contain_text("Chọn model khác")
    progress = stored(page)[0]
    assert progress["run"]["stopped"] == "model" and not progress["run"]["finished_at"]
    assert states(progress["trials"]).count("graded") == 3
    assert states(progress["trials"]).count("waiting") == 33
    assert {trial["model"] for trial in progress["trials"]} == {"claude-haiku-5-5", None}


def test_a_cut_answer_is_graded_and_noted(mentor, page):
    opened(mentor, page, answers(truncated=True), *GRADES)
    start(page)
    done(page)
    trials = stored(page)[0]["trials"]
    assert all(trial["cut_short"] and trial["state"] == "graded" for trial in trials)


def test_nothing_runs_without_all_three_approvals(mentor, page):
    opened(mentor, page, answers(), *GRADES, project=self_project.milestones_approved())
    refusal = "Duyệt đủ đặc tả, milestone và tình huống rồi mới chạy được."
    expect(page.locator("#main")).to_contain_text(refusal)
    expect(page.get_by_role("button", name="Chạy thật")).to_have_count(0)
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: duyệt tình huống, chạy thật cho xong")
    said = evaluate(
        page,
        """const found = [];
           for (const part of ["contract", "milestones", "situations"]) {
             const project = structuredClone(given);
             project.approved[part] = null;
             for (const kind of ["full", "fix"]) {
               const started = runs.startRun(project, { kind, ways: ["a", "none"] });
               found.push(await started.then(() => "ran", (error) => error.say));
             }
           }
           return found;""",
        self_project.situations_approved(),
    )
    assert said == [refusal] * 6
    assert stored(page) == [] and calls(page) == []


def test_a_fix_compares_old_with_new_and_leaves_the_lock_alone(mentor, page):
    project = self_project.situations_approved()
    opened(mentor, page, answers(), *GRADES, project=project)
    run, locked = evaluate(
        page,
        """const newer = { ...given.skills[0], name: "xin-nghi-moi" };
           const run = await runs.startRun(given, { kind: "fix", skills: [given.skills[0], newer] });
           return [run, given.locked];""",
        project,
    )
    assert run["ways"] == ["a", "b"] and locked is None
    assert [(one["id"], one["name"]) for one in run["frozen"]["skills"]] == [
        ("a", "xin-nghi"),
        ("b", "xin-nghi-moi"),
    ]


def step_five(page):
    return page.locator("#nav nav a[aria-current] small")


def test_the_real_run_locks_the_project_and_the_step_is_done_only_when_the_run_is(mentor, page):
    opened(mentor, page, answers(), rule(FACT, value=CLEAN), rule(JUDGE, error="rate_limited"))
    expect(step_five(page)).to_have_text("Chưa làm")
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: chạy thật cho xong")
    start(page)
    expect(page.locator(".run-flag")).to_contain_text("chạm giới hạn")
    expect(step_five(page)).to_have_text("Đang làm")
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: chạy thật cho xong")
    page.reload()
    expect(step_five(page)).to_have_text("Đang làm")
    page.evaluate("fake.clear()")
    page.evaluate("(rules) => fake.on(...rules)", [answers(), *GRADES])
    go_on(page)
    done(page)
    expect(step_five(page)).to_have_text("Đã xong")
    expect(page.get_by_role("link", name="Sang bước sau")).to_be_visible()
    page.reload()
    expect(step_five(page)).to_have_text("Đã xong")


def test_an_edit_after_the_run_unlocks_and_asks_for_a_new_run(mentor, page):
    opened(mentor, page, answers(), *GRADES)
    start(page)
    done(page)
    page.goto(f"{mentor.url}#tu-cham-skill")
    page.locator("#skill-model").select_option("claude-opus-5-6")
    expect(page.locator("dialog")).to_contain_text("phải chạy thật lại từ đầu")
    page.locator("dialog").get_by_role("button", name="Sửa").click()
    page.goto(f"{mentor.url}#{PLACE}")
    expect(step_five(page)).to_have_text("Cần xem lại")
    expect(page.locator("#main")).to_contain_text("Bài chấm đã đổi sau lần chạy trước")
    expect(page.locator(".run-offer")).to_contain_text("36 lượt")
    expect(page.get_by_role("button", name="Chạy thật")).to_be_enabled()
    page.goto(f"{mentor.url}#tu-cham-buoc-5")
    expect(page.locator(".bc-head h2")).to_be_visible()


def test_changing_the_project_during_a_run_does_not_change_the_run(mentor, page):
    project = self_project.situations_approved()
    opened(mentor, page, answers(), *GRADES, project=project)
    found = evaluate(
        page,
        """const run = await runs.startRun(given, { kind: "full" });
           let changed = false;
           runs.onProgress(() => {
             if (changed) return;
             changed = true;
             for (const one of given.situations) one.prompt = "Đề đã bị sửa";
             given.skills[0].description = "Mô tả đã bị sửa";
             given.criteria.length = 0;
           });
           return runs.continueRun(run.id);""",
        project,
    )
    assert states(found["trials"]) == ["graded"] * 36
    assert not [one for one in calls(page) if "đã bị sửa" in one["prompt"]]
    assert len(calls(page)) == 252


def test_a_page_without_tools_does_not_start(mentor, page):
    opened(mentor, page, answers(), *GRADES, tools=False)
    expect(page.locator(".run-flag")).to_contain_text("chưa cho AI gọi công cụ")
    expect(page.get_by_role("button", name="Chạy thật")).to_be_disabled()
    said = evaluate(
        page,
        """return runs.startRun(given, { kind: "full" }).then(() => "ran", (error) => error.say);""",
        self_project.situations_approved(),
    )
    assert "chưa cho AI gọi công cụ" in said
    assert stored(page) == []


def test_a_second_tab_says_the_run_is_elsewhere_and_cannot_run_it(mentor, page):
    opened(mentor, page, answers(), *GRADES, wait=4000)
    start(page)
    page.wait_for_function("fake.calls.length > 0")
    other = page.context.new_page()
    self_claude.install(other, answers(), *GRADES)
    other.goto(f"{mentor.url}#{PLACE}")
    expect(other.locator(".run-flag")).to_contain_text("đang chạy ở một tab khác")
    expect(other.get_by_role("button", name="Chạy tiếp")).to_have_count(0)
    said = evaluate(
        other,
        """const [run] = await store.listRuns("bai-cham-mau");
           return runs.continueRun(run.id).then(() => "ran", (error) => error.say);""",
    )
    assert "tab khác" in said
    assert calls(other) == []
    page.close()
    expect(other.get_by_role("button", name="Chạy tiếp")).to_be_visible(timeout=15_000)
    other.close()


def test_a_tab_asking_for_a_run_held_elsewhere_never_shows_it_as_its_own(mentor, page):
    opened(mentor, page, answers(), *GRADES, wait=8000)
    start(page)
    page.wait_for_function("fake.calls.length > 0")
    other = page.context.new_page()
    self_claude.install(other, answers(), *GRADES)
    other.goto(f"{mentor.url}#{PLACE}")
    expect(other.locator(".run-flag")).to_contain_text("đang chạy ở một tab khác")
    said = evaluate(
        other,
        """const [run] = await store.listRuns("bai-cham-mau");
           const found = [];
           for (let asked = 0; asked < 4; asked++)
             found.push(await runs.continueRun(run.id).then(() => "ran", (error) => error.say));
           return found;""",
    )
    assert len(said) == 4 and all("tab khác" in one for one in said)
    expect(other.locator(".run-flag")).to_contain_text("đang chạy ở một tab khác")
    expect(other.locator("[data-elapsed]")).to_have_count(0)
    page.close()
    expect(other.get_by_role("button", name="Chạy tiếp")).to_be_visible(timeout=15_000)
    assert calls(other) == []
    other.close()
