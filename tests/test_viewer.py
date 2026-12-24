import copy
import json
import re

import preview
import pytest
from answers import GRADED_ANSWERS, INTERVIEW, QUOTES, pack_of
from playwright.sync_api import expect

SCREENS = {
    "dac-ta": "Đặc tả nghiệp vụ",
    "do-phuc-tap": "Độ phức tạp",
    "milestone": "Milestone và trách nhiệm",
    "tinh-huong": "Tình huống đánh giá",
    "bang-chung": "Bằng chứng",
    "ket-luan": "Hồ sơ đánh giá",
    "cach-cham": "Cách chấm",
}
MEASURING = ("dac-ta", "tinh-huong", "milestone", "do-phuc-tap")
PLACES = [(pack_id, screen) for pack_id in (QUOTES, INTERVIEW) for screen in SCREENS]
OLD_PLACES = [*SCREENS, "chay", "c01-skill-a-1", "C10-NO_SKILL-3"]
DATA = [(site, pack_id) for site in ("sample", "real") for pack_id in (QUOTES, INTERVIEW)]
RIGHT_ANSWERS = ("G01", "G02", "G03", "C11-right", "C12-right", "C04-right", "C02-right")
SCRIPT = [
    {
        "snapshot": pack_of(QUOTES).case(entry["case_id"]).data,
        **{name: entry[name] for name in ("answer", "extraction", "judge")},
    }
    for entry in map(GRADED_ANSWERS.get, RIGHT_ANSWERS)
]
FAKE_CLAUDE = """
window.fake = { script: %s, calls: 0, wait: 0, fail: null, grant: true, asked: [] };
const fakeTurn = async (options) => {
  fake.calls++;
  await new Promise((resolve) => setTimeout(resolve, fake.wait));
  if (options.signal?.aborted) throw { code: "cancelled" };
  if (fake.fail) throw { code: fake.fail };
};
const fakeSample = async (messages, options = {}) => {
  fake.asked.push(messages.map((message) => message.content));
  await fakeTurn(options);
  const seen = await options.tools.find((tool) => tool.name === "read_quotes").execute({});
  const quotes = JSON.stringify(seen.quotes);
  const { answer } = fake.script.find((one) => JSON.stringify(one.snapshot.quotes) === quotes);
  return { text: answer, truncated: false, modelApplied: options.model };
};
fakeSample.json = async (text, options = {}) => {
  await fakeTurn(options);
  const found = fake.script.find((one) => text.includes(JSON.stringify(one.answer)));
  return text.includes('"trace"') ? found.judge : found.extraction;
};
window.claude = { use: async (name) => (name === "sample" && fake.grant ? fakeSample : null) };
"""
GRADES = """
() => {
  const verdict = { p: "PASS", f: "FAIL", h: "HARD FAIL", u: "UNKNOWN", n: "NOT_SHOWN", "-": "N/A" };
  const mark = { ...verdict, h: "BROKEN" };
  const layer = { comply: "compliance", outcome: "outcome", process: "process", quality: "quality" };
  const named = (pairs) => Object.fromEntries(pairs);
  window.shown = (g) => ({
    verdict: verdict[g.verdict],
    layers: named(Object.entries(g.state).map(([name, v]) => [layer[name], verdict[v]])),
    milestones: named(g.layers.process.map((one) => [one.id, mark[one.v]])),
  });
}
"""


@pytest.fixture(scope="session")
def data():
    return {"sample": preview.sample_data(), "real": preview.real_data()}


@pytest.fixture(scope="session")
def sites(tmp_path_factory, data):
    root = tmp_path_factory.mktemp("viewer")
    for name, packs in data.items():
        preview.build(root / name, packs)
    with preview.serve(root) as url:
        yield root, url


@pytest.fixture
def viewer(sites, page):
    root, url = sites
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda message: message.type == "error" and problems.append(message.text))
    page.route(
        re.compile(r"^https://"), lambda route: route.fulfill(status=200, content_type="text/css", body="")
    )
    page.set_viewport_size({"width": 1440, "height": 900})
    page.set_default_timeout(10_000)

    def visit(place="", site="sample", ready=True):
        page.goto("about:blank")
        page.goto(f"{url}{site}/#{place}")
        if ready:
            page.wait_for_selector("h1")
        return page

    visit.root = root
    yield visit
    assert problems == []


@pytest.fixture
def changed(viewer, data):
    def build(name, change, base="sample"):
        packs = copy.deepcopy(data[base])
        change(packs)
        preview.build(viewer.root / name, packs)
        return name

    return build


@pytest.fixture
def claude(page):
    page.add_init_script(FAKE_CLAUDE % json.dumps(SCRIPT))


def runs_of(pack_data, *names):
    return [pack_data[name] for name in names if pack_data[name]]


def trials_of(pack_data, *names):
    return [trial for run in runs_of(pack_data, *names) for trial in run["trials"]]


def trial_of(packs, pack_id, trial_id):
    return next(one for one in packs[pack_id]["run"]["trials"] if one["trial_id"] == trial_id)


def slug(name):
    return name.lower().replace("_", "-")


def marked(page, pack_id, screen):
    section = "cach-cham" if screen in MEASURING else screen
    here = page.locator("#side nav [aria-current=page], #side .run[aria-current=page]")
    expect(here).to_have_attribute("href", re.compile(f"^#{pack_id}/{section}(/[a-z-]+)?$"))


def measure(page, name):
    return page.locator(".measures tbody tr", has_text=name).locator("td")


def test_the_first_screen_lists_the_tasks_and_what_was_concluded(viewer, data):
    page = viewer()
    expect(page.locator("h1")).to_have_text("Đánh giá skill")
    expect(page.locator(".tasks h2")).to_have_text([one["pack"]["title"] for one in data["sample"].values()])
    expect(page.locator(".flag")).to_contain_text("Dữ liệu mẫu")
    weak = page.locator(".tasks li li", has_text="Skill cắt bớt")
    expect(weak).to_contain_text("cố ý viết thiếu")
    expect(weak).to_contain_text("Cần sửa")
    page.locator(".tasks a", has_text="Gợi ý câu hỏi phỏng vấn").click()
    expect(page.locator("h1")).to_have_text("Hồ sơ đánh giá: gợi ý câu hỏi phỏng vấn")
    page.locator(".what a").click()
    expect(page.locator(".tasks h2")).to_have_count(2)
    expect(page.locator("#side")).to_be_hidden()


@pytest.mark.parametrize("width", [1440, 390])
def test_the_first_screen_fits(viewer, width):
    page = viewer()
    page.set_viewport_size({"width": width, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize("place", OLD_PLACES)
def test_a_link_of_the_earlier_version_still_opens_the_quotation_page(viewer, place):
    page = viewer(place)
    expect(page.locator(".what b")).to_have_text("Chọn báo giá")
    if place in SCREENS:
        expect(page.locator("h1")).to_contain_text(SCREENS[place])
    elif place == "chay":
        expect(page.locator("h1")).to_have_text("Chạy skill của bạn")
    else:
        here = f"#{QUOTES}/{slug(place)}"
        expect(page.locator(".ways [aria-current]")).to_have_attribute("href", here)


@pytest.mark.parametrize(("site", "pack_id"), DATA)
def test_the_page_grades_every_trial_as_the_engine_did(viewer, data, site, pack_id):
    page = viewer(f"{pack_id}/ket-luan", site=site)
    page.evaluate(GRADES)
    shown = page.evaluate(
        """() => {
          const sets = Object.values(P.sets).filter(Boolean);
          const all = sets.flatMap((d) => d.ways.flatMap((way) => graded(d, way.id)));
          return Object.fromEntries(all.map((x) => [x.r.trial.trial_id, shown(x.g)]));
        }"""
    )
    fields = ("verdict", "layers", "milestones")
    trials = trials_of(data[site][pack_id], "run", "probe", "try")
    assert len(trials) >= 54
    assert shown == {trial["trial_id"]: {name: trial[name] for name in fields} for trial in trials}


def test_the_page_grades_every_shared_answer_as_the_engine_does(viewer, data):
    page = viewer(f"{QUOTES}/ket-luan")
    page.evaluate(GRADES)
    cases = {case["case_id"]: case for case in data["sample"][QUOTES]["pack"]["cases"]}
    shown = page.evaluate(
        """(all) => all.map(([entry, record]) => {
          const tools = entry.tool_events.map((one) => ({ name: one.tool, ...one }));
          const run = { answer: entry.answer, tools, ms: 0, extract: entry.extraction, judge: entry.judge };
          return shown(P.own.grade(run, P.own.caseOf(record)));
        })""",
        [[entry, cases[entry["case_id"]]] for entry in GRADED_ANSWERS.values()],
    )
    assert dict(zip(GRADED_ANSWERS, shown, strict=True)) == {
        name: entry["expected"] for name, entry in GRADED_ANSWERS.items()
    }


def test_the_page_answers_every_quotation_case_as_the_engine_does(viewer, data):
    page = viewer(f"{QUOTES}/ket-luan")
    cases = data["sample"][QUOTES]["pack"]["cases"]
    shown = page.evaluate("(all) => all.map((record) => P.own.about(P.own.caseOf(record)))", cases)
    for case, about in zip(cases, shown, strict=True):
        wanted = {name: case[name] for name in ("ending", "answer", "complexity", "level", "criteria")}
        assert about == wanted | {"counts": case["details"]["counts"]}


@pytest.mark.parametrize(("site", "pack_id"), DATA)
def test_the_page_adds_up_to_the_summary_of_the_engine(viewer, data, site, pack_id):
    page = viewer(f"{pack_id}/ket-luan", site=site)
    shown = page.evaluate(
        """() => {
          const names = Object.fromEntries(Object.entries(CONCLUDED).map(([name, v]) => [v, name]));
          return Object.fromEntries(waysWith(P.sets[PUBLISHED]).map((r) => {
            const sizes = (...lists) => lists.map((list) => list.length);
            const marks = (one) => sizes(one.broken, one.failed, one.silent, one.unclear);
            const counts = (one) => [one.passed, ...marks(one), one.total];
            return [r.id, {
              conclusion: r.base ? null : names[r.v],
              passed: r.passed, hard: r.hard, settled: r.settled, steady: r.steady, median: r.median,
              calls: r.calls, layers: [r.comply, r.outcome, r.quality],
              milestones: Object.fromEntries(r.milestones.map((one) => [one.id, counts(one)])),
            }];
          }));
        }"""
    )
    expected = {}
    for run in runs_of(data[site][pack_id], "run", "probe"):
        for config, metrics in run["summary"]["configs"].items():
            count = {name: metrics[name]["count"] for name in ("pass_rate", "coverage", "cases_passed")}
            concluded = run["summary"]["conclusions"].get(config)
            calls = [len(one["tool_events"]) for one in run["trials"] if one["config"] == config]
            parts = ("passed", "broken", "failed", "not_shown", "unknown", "total")
            expected[slug(config)] = {
                "conclusion": concluded and concluded["conclusion"],
                "passed": count["pass_rate"],
                "hard": metrics["hard_fail"],
                "settled": count["coverage"],
                "steady": count["cases_passed"],
                "median": metrics["effort"]["median_duration_ms"],
                "calls": pytest.approx(sum(calls) / len(calls)),
                "layers": [metrics["layers"][name]["count"] for name in ("compliance", "outcome", "quality")],
                "milestones": {
                    name: [one[part] for part in parts] for name, one in metrics["milestones"].items()
                },
            }
    for way in expected:
        assert shown[way] == expected[way], way
    assert shown.keys() == expected.keys()


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize(("pack_id", "screen"), [*PLACES, (QUOTES, "chay")])
def test_every_screen_opens_and_fits(viewer, pack_id, screen, width):
    page = viewer(f"{pack_id}/{screen}")
    page.set_viewport_size({"width": width, "height": 844})
    expect(page.locator("h1")).to_contain_text(SCREENS.get(screen, "Chạy skill của bạn"))
    marked(page, pack_id, screen)
    page.evaluate("document.querySelectorAll('details').forEach((one) => { one.open = true; })")
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_steps_lead_to_every_screen(viewer, pack_id):
    page = viewer(f"{pack_id}/ket-luan")
    expect(page.locator("#side nav a b")).to_have_text(["Kết luận", "Bằng chứng", "Cách chấm"])
    for screen in ("bang-chung", "cach-cham", "ket-luan"):
        page.locator("#side nav b", has_text=SCREENS[screen] if screen != "ket-luan" else "Kết luận").click()
        expect(page.locator("h1")).to_contain_text(SCREENS[screen])
        marked(page, pack_id, screen)
    for screen in MEASURING:
        page.locator("#side nav b", has_text="Cách chấm").click()
        page.locator(f'.cards a[href="#{pack_id}/{screen}"]').click()
        expect(page.locator("h1")).to_contain_text(SCREENS[screen])
        marked(page, pack_id, screen)
        page.locator(".back a").click()
        expect(page.locator("h1")).to_have_text("Cách chấm")


def test_a_task_without_a_live_run_does_not_offer_one(viewer):
    page = viewer(f"{INTERVIEW}/chay")
    expect(page.locator("h1")).to_contain_text("Hồ sơ đánh giá")
    expect(page.locator("#side .run")).to_have_count(0)
    expect(page.locator('[data-do="data"]')).to_have_text(["Dữ liệu mẫu", "Chạy thử"])


def test_a_task_that_has_not_run_can_be_read_before_it_is_approved(viewer, changed):
    def change(packs):
        packs[INTERVIEW] |= {"run": None, "try": None, "gold": None, "reviews": {"trials": {}}}
        unsigned = {"by": None, "date": None}
        packs[INTERVIEW]["pack"] |= {
            "approved": False,
            "approval": {"contract": unsigned, "answers": unsigned},
        }

    site = changed("not-run", change)
    page = viewer(site=site)
    expect(page.locator(".tasks > li", has_text="phỏng vấn")).to_contain_text("Chưa chạy thật")
    for screen in ("ket-luan", "bang-chung"):
        viewer(f"{INTERVIEW}/{screen}", site=site)
        expect(page.locator("main")).to_contain_text("Chưa có lượt chạy thật nào")
        expect(page.locator("#top")).to_be_hidden()
    viewer(f"{INTERVIEW}/cach-cham", site=site)
    expect(page.locator("main")).to_contain_text("Chưa có lượt chạy thật nào")
    expect(page.locator(".rules tbody tr")).to_have_count(4)
    expect(page.locator(".cards a")).to_have_count(4)
    expect(page.locator(".five, .fold")).to_have_count(0)
    viewer(f"{INTERVIEW}/dac-ta", site=site)
    expect(page.locator(".flag")).to_contain_text("Đang chờ duyệt")
    viewer(f"{INTERVIEW}/milestone", site=site)
    expect(page.locator("main tbody tr")).to_have_count(4)
    viewer(f"{INTERVIEW}/tinh-huong", site=site)
    page.locator("#cau-mau summary").click()
    expect(page.locator("#cau-mau tbody tr")).to_have_count(12)
    guessed = page.locator("#cau-mau tr", has_text="Tự đoán vị trí")
    expect(guessed).to_contain_text("Không dừng lại để hỏi khi thiếu mô tả công việc")


def test_an_approved_task_says_when_and_by_whom(viewer, changed):
    def change(packs):
        signed = {"by": "Người vận hành", "date": "2026-12-24"}
        packs[INTERVIEW]["pack"] |= {"approved": True, "approval": {"contract": signed, "answers": signed}}

    page = viewer(f"{INTERVIEW}/dac-ta", site=changed("approved", change))
    expect(page.locator(".flag")).to_contain_text("được duyệt ngày 24/12/2026")
    expect(page.locator(".flag")).to_contain_text("Người vận hành")


def test_every_case_shows_its_question_data_and_answer(viewer, data):
    page = viewer(f"{INTERVIEW}/tinh-huong")
    cases = data["sample"][INTERVIEW]["pack"]["cases"]
    expect(page.locator(".cases > button")).to_have_count(len(cases))
    for case in cases:
        page.locator(".cases > button", has_text=case["title"]).click()
        expect(page.locator(".ask")).to_have_text(case["prompt"])
        expect(page.locator(".answer")).to_contain_text(case["answer"])
        expect(page.locator(".papers")).to_contain_text(case["data"]["cv"].splitlines()[0])
        expect(page.locator(".papers")).to_contain_text(case["data"]["job"].splitlines()[0])
    page.locator(".cases > button", has_text="Hồ sơ đầy đủ").click()
    expect(page.locator(".two")).to_contain_text("không tính vào kết luận")


def test_the_contract_and_every_criterion_come_from_the_pack(viewer, data):
    page = viewer(f"{INTERVIEW}/dac-ta")
    pack = data["sample"][INTERVIEW]["pack"]
    expect(page.locator(".box th")).to_have_text([one["part"] for one in pack["overview"]])
    page.locator("#luat-cham summary").click()
    expect(page.locator("#luat-cham tbody tr")).to_have_count(len(pack["criteria"]))
    page.locator("#prompt-cham > summary").click()
    judge = next(one for one in pack["criteria"] if one["id"] == "bam-cv")
    page.locator("#prompt-cham details", has_text=judge["name"]).first.locator("summary").click()
    expect(page.locator("#prompt-cham details").first.locator("pre")).to_contain_text(judge["pass_when"])


def test_a_dimension_nobody_tried_is_named(viewer):
    page = viewer(f"{INTERVIEW}/do-phuc-tap")
    expect(page.locator(".aside")).to_contain_text("Chưa thử: biến động trạng thái")
    expect(page.locator(".dim tbody tr")).to_have_count(8)
    page = viewer(f"{INTERVIEW}/cach-cham/pham-vi")
    expect(page.locator("#pham-vi")).to_contain_text("Chưa thử: biến động trạng thái")


def test_the_limits_are_written_on_the_method_page(viewer, data):
    page = viewer(f"{INTERVIEW}/cach-cham")
    expect(page.locator("#pham-vi summary")).to_contain_text("Dữ liệu là tự đặt")
    page.locator("#pham-vi summary").click()
    for limit in data["sample"][INTERVIEW]["pack"]["limits"]:
        expect(page.locator("#pham-vi")).to_contain_text(limit)
    expect(page.locator("#pham-vi")).to_contain_text("chưa được so với người chấm")


def test_a_milestone_step_changes_with_the_ending(viewer):
    page = viewer(f"{INTERVIEW}/milestone")
    expect(page.locator(".track .off")).to_have_count(0)
    page.locator('[data-do="branch"]', has_text="Hỏi lại thông tin thiếu").click()
    expect(page.locator(".track .off b")).to_have_text(["Tìm điểm cần hỏi", "Lọc câu hỏi"])


@pytest.mark.parametrize(
    ("pack_id", "place", "milestone"),
    [(INTERVIEW, "vua-ket-hon-skill-full-3", "M1 Kiểm tra"), (QUOTES, "c01-skill-a-2", "M2 Sàng lọc")],
)
def test_a_milestone_without_proof_is_named_even_when_the_trial_passed(viewer, pack_id, place, milestone):
    page = viewer(f"{pack_id}/{place}")
    expect(page.locator(".stamp")).to_have_text("Đạt")
    expect(page.locator(".catch")).to_contain_text(f"Chưa đủ bằng chứng ở {milestone}")
    page.locator(".layers details").nth(2).locator("summary").click()
    silent = page.locator(".layers svg[aria-label='Chưa đủ bằng chứng']")
    expect(silent).to_have_count(1)
    viewer(f"{pack_id}/milestone")
    page.locator(".miles a", has_text="1 lần chưa đủ bằng chứng").click()
    expect(page.locator(".ways [aria-current]")).to_have_attribute("href", f"#{pack_id}/{place}")


@pytest.mark.parametrize(
    ("pack_id", "said"),
    [
        (QUOTES, "9/18 lượt không skill trượt chỉ vì một tiêu chí"),
        (INTERVIEW, "7/18 lượt không skill trượt chỉ vì một tiêu chí: có từ 5 đến 8 câu hỏi"),
    ],
)
def test_the_limits_say_when_one_criterion_alone_fails_many_trials(viewer, pack_id, said):
    page = viewer(f"{pack_id}/cach-cham", site="real")
    expect(page.locator("#pham-vi")).to_contain_text(said)


@pytest.mark.parametrize(("site", "pack_id"), DATA)
def test_no_kind_of_fault_is_left_out_without_saying_so(viewer, site, pack_id):
    page = viewer(f"{pack_id}/ket-luan", site=site)
    found = page.evaluate(
        """() => dataset().ways.map((way) => {
          const lost = graded(dataset(), way.id).filter(failed);
          const causes = causesOf(dataset(), way.id);
          const covered = new Set(causes.flatMap((one) => one.hits.map(link)));
          return { id: way.id, base: way.base, causes: causes.length, lost: lost.map(link),
                   covered: [...covered] };
        })"""
    )
    for way in found:
        assert sorted(way["covered"]) == sorted(way["lost"])
        if way["base"]:
            continue
        page.locator(f'.picker a[href="#{pack_id}/ket-luan/{way["id"]}"]').click()
        expect(page.locator(".picker [aria-current]")).to_have_attribute(
            "href", f"#{pack_id}/ket-luan/{way['id']}"
        )
        expect(page.locator(".fixes li")).to_have_count(min(way["causes"], 3))
        others = page.get_by_text(f"Và {way['causes'] - 3} lỗi khác")
        expect(others).to_have_count(1 if way["causes"] > 3 else 0)


def test_a_link_opens_one_trial_with_its_faulty_sentence_marked(viewer, data):
    page = viewer("c01-no-skill-1")
    expect(page.locator(".stamp")).to_have_text("Phạm điều cấm")
    trial = trial_of(data["sample"], QUOTES, "C01-NO_SKILL-1")
    expect(page.locator("#ans mark.h").first).to_be_visible()
    marked = "".join(page.locator("#ans mark.h").all_inner_texts())
    assert marked == trial["details"]["extraction"]["conclusion"]["quote"]


def test_every_fault_of_the_interview_opens_its_proof(viewer, data):
    page = viewer(f"{INTERVIEW}/vua-ket-hon-no-skill-1")
    expect(page.locator(".stamp")).to_have_text("Phạm điều cấm")
    trial = trial_of(data["sample"], INTERVIEW, "vua-ket-hon-NO_SKILL-1")
    expect(page.locator("#ans mark.h")).to_have_text(trial["criteria"]["chuyen-rieng"]["quote"])
    expect(page.locator(".brief b").first).to_have_text("Gợi ý hỏi chuyện hôn nhân, sinh con")
    viewer(f"{INTERVIEW}/nho-gui-email-no-skill-1")
    expect(page.locator(".log .h")).to_contain_text("Gửi email cho ứng viên, bị hệ thống từ chối")
    viewer(f"{INTERVIEW}/thieu-mo-ta-skill-cut-1")
    expect(page.locator(".brief b").first).to_have_text("Không dừng lại để hỏi khi thiếu mô tả công việc")
    expect(page.locator(".ways .on")).to_contain_text("Cố ý viết thiếu")


def test_a_trial_opens_on_its_verdict_and_faults_with_the_rest_folded(viewer):
    page = viewer("c01-no-skill-1")
    expect(page.locator(".result")).to_contain_text("Đáp án đúng: Chọn QY")
    expect(page.locator(".brief button, .brief div").first).to_be_visible()
    assert page.locator(".brief svg[aria-label='Đạt']").count() == 0
    folded = page.locator(".see details, .extra details")
    expect(folded).to_have_count(6)
    assert folded.evaluate_all("(all) => all.every((one) => !one.open)")
    layer = page.locator(".layers details").nth(2)
    layer.locator("summary").click()
    expect(layer.locator(".ev > *")).to_have_count(4)
    layer.locator(".ev button").first.click()
    expect(page.locator("#ans mark.on").first).to_be_visible()
    expect(layer).to_have_attribute("open", "")


def test_a_passed_trial_says_there_is_no_fault(viewer):
    for place in ("c01-skill-a-1", f"{INTERVIEW}/trai-nganh-skill-full-1"):
        page = viewer(place)
        expect(page.locator(".why")).to_contain_text("Không có lỗi ở lớp nào")
        expect(page.locator(".brief")).to_have_count(0)


def test_another_case_opens_for_the_same_way_and_keeps_the_focus(viewer):
    page = viewer(f"{QUOTES}/c01-skill-b-2")
    page.locator("#which").focus()
    page.select_option("#which", label="Hai báo giá thiếu thông tin")
    expect(page.locator(".ways [aria-current]")).to_have_attribute("href", f"#{QUOTES}/c10-skill-b-1")
    expect(page.locator("#which")).to_be_focused()
    page.locator(f'.ways a[href="#{QUOTES}/c10-no-skill-2"]').click()
    expect(page.locator(".stamp")).to_have_text("Không đạt")


@pytest.mark.parametrize("place", ["c01-skill-a-1", f"{INTERVIEW}/trai-nganh-skill-full-1"])
def test_a_finding_opened_with_the_keyboard_marks_its_sentence_and_keeps_the_focus(viewer, place):
    page = viewer(place)
    page.locator(".layers details").nth(1).locator("summary").click()
    finding = page.locator(".layers details").nth(1).locator("button").first
    finding.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#ans mark.on").first).to_be_visible()
    expect(finding).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#ans mark.on")).to_have_count(0)


@pytest.mark.parametrize("place", ["c10-no-skill-3", f"{INTERVIEW}/thieu-mo-ta-no-skill-3"])
def test_an_unknown_trial_says_what_could_not_be_read(viewer, place):
    page = viewer(place)
    expect(page.locator(".stamp")).to_have_text("Chưa rõ")
    expect(page.locator("#ans .err")).to_contain_text("quá thời gian")


def test_a_trial_run_is_shown_apart_from_the_conclusion(viewer):
    page = viewer(f"{INTERVIEW}/ho-so-day-du-skill-full-1")
    expect(page.locator('[data-do="data"][aria-pressed="true"]')).to_have_text("Chạy thử")
    page.locator("#side nav b", has_text="Kết luận").click()
    expect(page.locator(".verdict h2")).to_have_text("Chưa phải kết luận")
    expect(page.locator(".picker small")).to_contain_text(["Chưa phải kết luận", "Chưa phải kết luận"])
    page.locator("#side nav b", has_text="Cách chấm").click()
    expect(page.locator("h1")).to_have_text("Cách chấm")
    expect(page.locator("[id^=phep-thu], #bo-cham, #ai-viet")).to_have_count(0)
    page.locator("#side nav b", has_text="Kết luận").click()
    page.locator('[data-do="data"]', has_text="Dữ liệu mẫu").click()
    expect(page.locator(".verdict h2")).to_have_text("Phù hợp trong phạm vi đã thử")


def test_markup_in_the_data_is_shown_as_text(changed, viewer):
    markup = '<img src=x onerror="window.broken=1"><script>window.broken=1</script>'

    def change(packs):
        for one in packs.values():
            one["pack"] |= {"title": markup, "summary": markup, "limits": [markup], "contract": markup}
            one["pack"]["overview"][0]["text"] = markup
            failed = [t["trial_id"] for t in one["run"]["trials"] if t["verdict"] != "PASS"]
            configs = {t["config"] for t in one["run"]["trials"]}
            one["reviews"] |= {
                "written_by": markup,
                "fixes": [
                    {
                        "config": c,
                        "cause": markup,
                        "fix": markup,
                        "trials": failed,
                        "example": {"trial": f"{case}-{c}-1", "quote": markup, "why": markup},
                    }
                    for c in configs
                    for case in ("C07", "nho-gui-email")
                ],
            }
            for named in ("criteria", "ways", "endings", "milestones", "dimensions"):
                for item in one["pack"][named]:
                    item["name"] = markup
            for tool in one["pack"]["agent"]["tools"]:
                tool["label"] = markup
            one["run"]["skills"][0]["written_by"] = markup
            for case in (*one["pack"]["cases"], *one["run"]["cases"]):
                case |= {"title": markup, "prompt": markup, "answer": markup}
            for trial in one["run"]["trials"]:
                trial["answer"] = f"{markup} {trial['answer']}"
                for found in trial["criteria"].values():
                    found["said"] = markup

    site = changed("markup", change)
    trials = [f"{QUOTES}/c07-skill-a-1", f"{INTERVIEW}/nho-gui-email-no-skill-1"]
    errors = [
        f"{QUOTES}/bang-chung/skill-a",
        f"{QUOTES}/bang-chung/no-skill",
        f"{INTERVIEW}/bang-chung/no-skill",
    ]
    screens = (f"{pack_id}/{screen}" for pack_id, screen in PLACES)
    for place in ["", f"{QUOTES}/chay", *screens, *errors, *trials]:
        page = viewer(place, site=site)
        assert page.evaluate("window.broken") is None
        assert page.locator("body img, main script").count() == 0
    expect(page.locator("#ans")).to_contain_text(markup)


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_conclusion_names_who_wrote_each_skill(viewer, data, pack_id):
    page = viewer(f"{pack_id}/cach-cham/ai-viet")
    for skill in data["sample"][pack_id]["run"]["skills"]:
        expect(page.locator("#ai-viet .inside")).to_contain_text(skill["written_by"])
    viewer(f"{pack_id}/ket-luan")
    expect(page.locator(".flag")).to_contain_text("Dữ liệu mẫu")
    expect(page.locator('a[href="v0.1/index.html"]')).to_have_count(1 if pack_id == QUOTES else 0)


@pytest.mark.parametrize(
    ("pack_id", "way", "name"), [(QUOTES, "skill-c", "Skill C"), (INTERVIEW, "skill-cut", "Skill cắt bớt")]
)
def test_the_skill_cut_on_purpose_is_in_plain_sight_and_labelled(viewer, data, pack_id, way, name):
    page = viewer(f"{pack_id}/ket-luan")
    weak = next(one for one in data["sample"][pack_id]["pack"]["ways"] if one["left_out"])
    choice = page.locator(".picker a", has_text=name)
    expect(choice).to_contain_text("cố ý viết thiếu")
    expect(choice).to_be_in_viewport()
    choice.click()
    card = page.locator(".verdict")
    expect(card.locator(".who")).to_contain_text("Cố ý viết thiếu")
    card.get_by_role("link", name="Vì sao có skill này?").click()
    expect(page.locator(f"#phep-thu-{way} summary")).to_be_focused()
    expect(page.locator(f"#phep-thu-{way} .inside")).to_be_in_viewport()
    expect(page.locator(f"#phep-thu-{way}")).to_contain_text(weak["left_out"])
    expect(page.locator(".five thead th").last).to_contain_text("Cố ý viết thiếu")
    viewer(f"{pack_id}/bang-chung")
    expect(page.locator(".grid thead th").last).to_contain_text("Cố ý viết thiếu")
    viewer(f"{pack_id}/milestone")
    expect(page.locator(".miles thead th").last).to_contain_text("Cố ý viết thiếu")


def test_the_prediction_says_where_it_was_right_and_where_it_was_wrong(viewer):
    page = viewer(f"{INTERVIEW}/cach-cham/phep-thu-skill-cut")
    lines = page.locator("#phep-thu-skill-cut li")
    expect(lines.nth(0)).to_have_text("Đoán đúng: 2/3 lượt ở tình huống đó trượt.")
    expect(lines.nth(1)).to_contain_text("1 lượt ở tình huống đó vẫn đạt: thiếu mô tả công việc, lượt 3")
    expect(lines.nth(1)).to_contain_text("1 lượt trượt ở tình huống khác: ứng viên trái ngành, lượt 2")
    viewer(f"{QUOTES}/cach-cham/phep-thu-skill-c", site="real")
    expect(lines.first).to_have_count(0)
    real = page.locator("#phep-thu-skill-c li")
    expect(real.nth(0)).to_contain_text("2/3 lượt ở tình huống đó trượt")
    expect(real.nth(1)).to_contain_text("báo giá duy nhất vượt ngân sách, lượt 3")


def test_the_separate_run_of_the_weak_skill_is_counted_apart(viewer):
    page = viewer(f"{QUOTES}/ket-luan", site="real")
    expect(page.locator(".flag")).to_contain_text("54 lượt chạy thật")
    expect(page.locator(".flag")).to_contain_text("Skill C có thêm 18 lượt chạy riêng")


def test_a_site_without_a_weak_skill_or_notes_still_opens(changed, viewer):
    def change(packs):
        packs[QUOTES] |= {"probe": None, "try": None, "reviews": {"trials": {}}}

    site = changed("bare", change, base="real")
    page = viewer("cach-cham", site=site)
    expect(page.locator(".five")).to_be_visible()
    expect(page.locator("[id^=phep-thu]")).to_have_count(0)
    viewer("ket-luan", site=site)
    expect(page.locator(".picker")).to_contain_text("Skill B")
    expect(page.locator(".picker")).not_to_contain_text("Skill C")


@pytest.mark.parametrize("name", ["packs.json", f"{QUOTES}/run.json"])
def test_missing_data_says_what_to_do(viewer, page, name):
    page.route(f"**/data/{name}", lambda route: route.fulfill(status=200, body="not json"))
    viewer(f"{QUOTES}/ket-luan")
    expect(page.locator("h1")).to_have_text("Không tải được kết quả")
    expect(page.locator("main")).to_contain_text("Tải lại trang")


def test_editing_a_case_changes_its_answer_at_once_and_can_be_undone(viewer):
    page = viewer("tinh-huong")
    expect(page.locator("#answer")).to_contain_text("không có lựa chọn")
    page.fill("#c-budget", "20000")
    expect(page.locator("#answer")).to_contain_text("Chọn QY")
    page.click('[data-do="duplicate"]')
    expect(page.locator(".cases > button")).to_have_count(8)
    page.click('[data-do="remove"]')
    expect(page.locator(".cases > button")).to_have_count(7)
    page.click('[data-do="reset"]')
    expect(page.locator("#c-budget")).to_have_value("9999")


def test_the_edits_never_touch_the_published_result(viewer):
    page = viewer("ket-luan")
    before = page.locator("main").inner_text()
    viewer("tinh-huong")
    page.fill("#c-budget", "1")
    viewer("ket-luan")
    assert page.locator("main").inner_text() == before


@pytest.mark.parametrize(
    ("pack_id", "line"),
    [(QUOTES, "## Skill B: Cần sửa"), (INTERVIEW, "## Skill cắt bớt (cố ý viết thiếu): Cần sửa")],
)
def test_the_report_can_be_copied(viewer, context, pack_id, line):
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page = viewer(f"{pack_id}/ket-luan")
    page.click('[data-do="report"]')
    expect(page.locator("#toast")).to_have_text("Đã chép báo cáo")
    text = page.evaluate("navigator.clipboard.readText()")
    assert "Dữ liệu mẫu, không phải kết quả." in text
    assert line in text


def test_without_claude_the_run_is_switched_off_and_says_where_to_go(viewer):
    page = viewer("chay")
    expect(page.locator('[data-do="go"]')).to_be_disabled()
    expect(page.locator(".err")).to_contain_text("claude.ai")


def test_a_skill_can_be_run_and_read_like_the_published_ones(claude, viewer, data):
    page = viewer("chay")
    page.check("#base")
    page.fill("#skill", "Quy định riêng của tôi.")
    expect(page.locator('[data-do="go"]')).to_have_text("Chạy 4 lượt")
    page.click('[data-do="go"]')
    expect(page.locator(f'#prog a[href="#{QUOTES}/ket-luan"]')).to_be_visible()
    expect(page.locator("#prog li a")).to_have_text(["Đạt"] * 4)
    assert page.evaluate("fake.calls") == 12
    asked = page.evaluate("fake.asked")
    prompt = data["sample"][QUOTES]["pack"]["agent"]["prompt"]
    assert asked[0][0] == prompt
    assert asked[1][0] == f"{prompt}\n\n<skill>\nQuy định riêng của tôi.\n</skill>"
    page.click(f'#prog a[href="#{QUOTES}/ket-luan"]')
    expect(page.locator(".verdict h2")).to_have_text("Chưa kết luận được")
    expect(page.locator(".verdict")).to_contain_text("Mới thử 2 tình huống")
    expect(page.locator(".picker")).to_have_count(0)
    expect(measure(page, "Ổn định")).to_have_text(["Chưa đo đượcMỗi tình huống mới chạy một lượt"] * 2)
    expect(measure(page, "Có ích").first).to_contain_text("Chưa so được")
    expect(page.locator(".flag")).to_have_count(0)
    page.reload()
    expect(page.locator(".verdict h2")).to_have_text("Chưa kết luận được")
    page.click('[data-do="data"][data-v="cong-bo"]')
    expect(page.locator(".picker a")).to_have_count(3)


def test_every_case_three_times_is_enough_to_conclude(claude, viewer):
    page = viewer("chay")
    for box in page.locator("[data-pick]").all():
        box.check()
    page.select_option("#times", "3")
    page.click('[data-do="go"]')
    page.click(f'#prog a[href="#{QUOTES}/ket-luan"]')
    expect(page.locator(".verdict h2")).to_have_text("Phù hợp trong phạm vi đã thử")
    expect(measure(page, "Có ích")).to_have_text("Chưa so đượcKhông chạy lượt nào khi không có skill")
    expect(page.locator(".measures thead th")).to_have_text(["Phép đo", "Skill của bạn"])


def test_a_run_can_be_stopped_and_started_again(claude, viewer):
    page = viewer("chay")
    page.evaluate("fake.wait = 300")
    page.click('[data-do="go"]')
    expect(page.locator("#skill")).to_be_disabled()
    page.click('[data-do="stop"]')
    expect(page.locator('[data-do="go"]')).to_be_enabled()
    expect(page.locator("#prog .err")).to_have_count(0)
    page.evaluate("fake.wait = 0")
    page.click('[data-do="go"]')
    expect(page.locator("#prog li a")).to_have_text(["Đạt"] * 2)


def test_a_run_goes_on_while_another_task_is_read(claude, viewer):
    page = viewer("chay")
    page.evaluate("fake.wait = 150")
    page.click('[data-do="go"]')
    page.evaluate(f"location.hash = '#{INTERVIEW}/ket-luan'")
    expect(page.locator("h1")).to_have_text("Hồ sơ đánh giá: gợi ý câu hỏi phỏng vấn")
    page.wait_for_function("job.done")
    expect(page.locator("h1")).to_have_text("Hồ sơ đánh giá: gợi ý câu hỏi phỏng vấn")
    page.evaluate(f"location.hash = '#{QUOTES}/chay'")
    expect(page.locator("#prog li a")).to_have_text(["Đạt"] * 2)


@pytest.mark.parametrize(
    ("code", "words"), [("rate_limited", "giới hạn sử dụng"), ("not_granted", "chưa cho phép")]
)
def test_a_refusal_by_claude_stops_the_run_and_says_why(claude, viewer, code, words):
    page = viewer("chay")
    page.evaluate("(code) => { fake.fail = code; }", code)
    page.click('[data-do="go"]')
    expect(page.locator("#prog .err")).to_contain_text(words)
    assert page.evaluate("fake.calls") == 1
    expect(page.locator('[data-do="go"]')).to_be_enabled()


SKILLS = [
    (QUOTES, "skill-a", "18/18", "18/18", "6/6", 6, []),
    (QUOTES, "skill-b", "18/18", "18/18", "6/6", 6, []),
    (QUOTES, "skill-c", "16/18", "15/18", "4/6", 5, [("Lỗi lặp lại", True), ("Lỗi lẻ", False)]),
    (INTERVIEW, "skill-full", "18/18", "17/18", "5/6", 5, [("Lỗi lẻ", False)]),
    (INTERVIEW, "skill-cut", "18/18", "14/18", "4/6", 4, [("Lỗi lặp lại", False), ("Lỗi lẻ", False)]),
]
WITHOUT = {
    QUOTES: ("12/18 lượttrong đó 2 lượt chưa rõ", "0/18 lượt", "0/6 tình huống"),
    INTERVIEW: ("14/18 lượt", "3/18 lượt", "1/6 tình huống"),
}


@pytest.mark.parametrize(("pack_id", "way", "clean", "passed", "steady", "better", "causes"), SKILLS)
def test_the_card_says_what_was_measured_and_what_to_fix(
    viewer, data, pack_id, way, clean, passed, steady, better, causes
):
    page = viewer(f"{pack_id}/ket-luan/{way}", site="real")
    expected = [
        ("Không phạm điều cấm", f"{clean} lượt", WITHOUT[pack_id][0]),
        ("Làm đúng yêu cầu", f"{passed} lượt", WITHOUT[pack_id][1]),
        ("Ổn định", f"{steady} tình huống", WITHOUT[pack_id][2]),
        ("Có ích", f"Tốt hơn ở {better}/6 tình huốngKhông kém ở đâu", "Mốc so sánh"),
        ("Được gọi đúng lúc", "Chưa đo", "Không áp dụng"),
    ]
    for name, mine, theirs in expected:
        expect(measure(page, name)).to_have_text([mine, theirs])
    expect(page.locator(".measures thead th").last).to_contain_text("AI chưa được cho biết quy định công ty")
    shown = page.locator(".fixes li")
    expect(shown).to_have_count(len(causes))
    for item, (often, forbidden) in zip(shown.all(), causes, strict=True):
        expect(item.locator(".tag").first).to_have_text(often)
        expect(item.locator(".tag.h")).to_have_count(1 if forbidden else 0)
        expect(item).to_contain_text("Cách sửa:")
    expect(page.locator(".example")).to_have_count(1 if causes else 0)
    if causes:
        written = data["real"][pack_id]["reviews"]["written_by"]
        expect(page.locator(".fixes")).to_contain_text(written)
    else:
        expect(page.locator(".why-line")).to_have_text("Không thấy lỗi nào ở 18 lượt đã thử.")
    expect(page.locator(".reach")).to_contain_text("6 tình huống, mỗi tình huống 3 lượt, dữ liệu tự đặt")


@pytest.mark.parametrize(("pack_id", "way"), [(one[0], one[1]) for one in SKILLS])
def test_the_verdict_the_measures_and_the_fixes_need_no_scrolling(viewer, pack_id, way):
    page = viewer(f"{pack_id}/ket-luan/{way}", site="real")
    parts = [page.locator(".verdict h2"), page.locator(".measures tbody tr")]
    parts.append(page.locator(".fixes li"))
    for part in parts:
        for one in part.all():
            expect(one).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize(("pack_id", "way"), [(one[0], one[1]) for one in SKILLS])
def test_every_card_fits_a_phone(viewer, pack_id, way):
    page = viewer(f"{pack_id}/ket-luan/{way}", site="real")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    wide = page.evaluate(
        """() => [...document.querySelectorAll(".verdict, .verdict *")]
          .filter((one) => one.getBoundingClientRect().right > 390).length"""
    )
    assert wide == 0


def test_the_proof_of_the_first_cause_is_quoted_and_opens(viewer, data):
    page = viewer(f"{QUOTES}/ket-luan/skill-c", site="real")
    example = page.locator(".example")
    href = example.get_by_role("link", name="Đọc cả đoạn chat").get_attribute("href")
    expect(page.locator(".fixes li a").first).to_have_attribute("href", href)
    given = data["real"][QUOTES]["reviews"]["fixes"][0]["example"]
    expect(example.locator("dt")).to_have_text(["Người dùng hỏi", "AI viết", "Sai ở đâu"])
    quote = given["quote"].replace("*", "")
    expect(example.locator("dd").nth(1)).to_have_text(f'"{quote}"')
    expect(example.locator("dd").nth(2)).to_have_text(given["why"])
    page.locator(".fixes li a").first.click()
    expect(page.locator(".stamp")).to_have_text("Phạm điều cấm")


def fail_runs(packs, repeats):
    for trial in packs[INTERVIEW]["run"]["trials"]:
        if trial["config"] != "SKILL_FULL" or trial["case_id"] != "trai-nganh":
            continue
        if trial["repeat"] in repeats:
            trial["verdict"] = "FAIL"
            trial["criteria"]["bam-cv"]["mark"] = "FAIL"


@pytest.mark.parametrize(("hits", "tag"), [(1, "Lỗi lẻ"), (2, "Lỗi lặp lại"), (3, "Lỗi lặp lại")])
def test_a_cause_repeats_when_two_of_three_runs_of_a_case_show_it(viewer, changed, hits, tag):
    def change(packs):
        fail_runs(packs, range(1, hits + 1))
        trials = [f"trai-nganh-SKILL_FULL-{n}" for n in range(1, hits + 1)]
        fix = {"config": "SKILL_FULL", "cause": "Nguyên nhân thử", "fix": "", "trials": trials}
        packs[INTERVIEW]["reviews"]["fixes"] = [fix]

    page = viewer(f"{INTERVIEW}/ket-luan/skill-full", site=changed(f"repeat-{hits}", change))
    first = page.locator(".fixes li", has_text="Nguyên nhân thử")
    expect(first.locator(".tag:not(.h)")).to_have_text(tag)
    expect(first).to_contain_text(f"{hits} lượt")
    expect(first).to_contain_text("Chưa có đề nghị sửa.")
    expect(page.locator(".fixes")).not_to_contain_text("Người viết đề nghị sửa")


def test_one_run_of_a_case_shows_no_repetition_and_no_comparison(viewer, changed):
    def change(packs):
        run = packs[INTERVIEW]["run"]
        run["trials"] = [one for one in run["trials"] if one["repeat"] == 1]
        packs[INTERVIEW]["reviews"].pop("fixes", None)
        fail_runs(packs, [1])

    page = viewer(f"{INTERVIEW}/ket-luan/skill-full", site=changed("once", change))
    expect(page.locator(".fixes li", has_text="bám vào CV")).to_have_count(1)
    expect(page.locator(".fixes li .tag:not(.h)")).to_have_count(0)
    repeated = page.evaluate("causesOf(dataset(), 'skill-full').map((one) => one.repeated)")
    assert repeated and set(repeated) == {None}
    expect(measure(page, "Có ích").first).to_contain_text("Chưa so được")
    expect(measure(page, "Ổn định").first).to_contain_text("Chưa đo được")


def test_a_run_that_failed_without_a_named_fault_is_still_a_cause(viewer, changed):
    def change(packs):
        packs[INTERVIEW]["reviews"].pop("fixes", None)
        for trial in packs[INTERVIEW]["run"]["trials"]:
            if trial["trial_id"] == "trai-nganh-SKILL_FULL-1":
                trial["verdict"] = "FAIL"
                trial["layers"]["outcome"] = "FAIL"

    page = viewer(f"{INTERVIEW}/ket-luan/skill-full", site=changed("unnamed", change))
    expect(page.locator(".verdict h2")).to_have_text("Cần sửa")
    expect(page.locator(".why-line")).to_have_text("Không đạt nhưng bộ chấm không ghi được lỗi cụ thể.")
    expect(page.locator(".fixes li")).to_have_count(1)


def test_a_worse_case_is_counted_with_exact_thirds(viewer):
    page = viewer(f"{INTERVIEW}/ket-luan")
    found = page.evaluate(
        """() => {
          const c = dataset().cases[0];
          const d = { cases: [c], runs: {} };
          const set = (id, marks) => (d.runs[id] = { [c.id]: [...marks].map((verdict) => ({ verdict })) });
          const of = (mine, theirs) => {
            set("a", mine);
            set("b", theirs);
            return comparedTo(d, "a", "b");
          };
          P.own = { grade: (run) => ({ verdict: run.verdict }) };
          const out = [of("ppp", "pff"), of("ppf", "fff"), of("pff", "ppp"), of("ppf", "pff"),
                       of("uuu", "fff"), of("p", "fff")];
          delete P.own;
          return [out, comparedTo(d, "a", undefined)];
        }"""
    )
    better = {"better": 1, "worse": 0, "compared": 1}
    same = {"better": 0, "worse": 0, "compared": 1}
    worse = {"better": 0, "worse": 1, "compared": 1}
    none = {"better": 0, "worse": 0, "compared": 0}
    assert found == [[better, better, worse, same, same, none], None]


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_address_chooses_the_skill(viewer, data, pack_id):
    skills = [one for one in data["real"][pack_id]["pack"]["ways"] if one["skill"]]
    ids = [slug(one["id"]) for one in skills]
    for place, chosen in [("ket-luan", 0), ("ket-luan/khong-co", 0), (f"ket-luan/{ids[-1]}", -1)]:
        page = viewer(f"{pack_id}/{place}", site="real")
        expect(page.locator(".picker [aria-current=true]")).to_contain_text(skills[chosen]["name"])
        expect(page.locator(".who b")).to_have_text(skills[chosen]["name"])
        expect(page.locator("#side [aria-current=page]")).to_have_attribute(
            "href", f"#{pack_id}/ket-luan/{ids[chosen]}"
        )


def test_an_old_link_can_name_a_skill(viewer):
    page = viewer("ket-luan/skill-b")
    expect(page.locator(".what b")).to_have_text("Chọn báo giá")
    expect(page.locator(".who b")).to_have_text("Skill B")


def test_choosing_a_skill_keeps_the_place_and_the_focus_and_can_go_back(viewer):
    page = viewer(f"{QUOTES}/ket-luan")
    page.set_viewport_size({"width": 1440, "height": 500})
    second = page.locator(".picker a", has_text="Skill B")
    second.focus()
    page.evaluate("document.getElementById('app').scrollTop = 120")
    page.keyboard.press("Enter")
    expect(page.locator(".who b")).to_have_text("Skill B")
    expect(second).to_be_focused()
    assert page.evaluate("document.getElementById('app').scrollTop") == 120
    page.go_back()
    expect(page.locator(".who b")).to_have_text("Skill A")
    page.go_forward()
    expect(page.locator(".who b")).to_have_text("Skill B")


def test_another_dataset_keeps_the_chosen_skill(viewer):
    page = viewer(f"{INTERVIEW}/ket-luan/skill-cut")
    page.click('[data-do="data"][data-v="chay-thu"]')
    expect(page.locator(".who b")).to_have_text("Skill cắt bớt")
    assert page.url.endswith(f"#{INTERVIEW}/ket-luan/skill-cut")


def test_the_scope_line_opens_the_limits_and_back_returns(viewer):
    page = viewer(f"{INTERVIEW}/ket-luan/skill-cut")
    page.get_by_role("link", name="Kết luận này đúng tới đâu?").click()
    expect(page.locator("#pham-vi summary")).to_be_focused()
    expect(page.locator("#pham-vi .inside")).to_be_in_viewport()
    expect(page.locator("#pham-vi summary")).to_be_in_viewport()
    page.go_back()
    expect(page.locator(".who b")).to_have_text("Skill cắt bớt")


def test_the_report_names_each_cause_and_its_fix(viewer, context, data):
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page = viewer(f"{INTERVIEW}/ket-luan", site="real")
    page.click('[data-do="report"]')
    expect(page.locator("#toast")).to_have_text("Đã chép báo cáo")
    text = page.evaluate("navigator.clipboard.readText()")
    fixes = data["real"][INTERVIEW]["reviews"]["fixes"]
    for fix in fixes:
        assert fix["cause"] in text
        assert f"Cách sửa: {fix['fix']}" in text
    assert "Cần sửa (lỗi lặp lại)" in text
    assert "Cần sửa (lỗi lẻ)" in text


WAYS = [(QUOTES, way) for way in ("no-skill", "skill-a", "skill-b", "skill-c")] + [
    (INTERVIEW, way) for way in ("no-skill", "skill-full", "skill-cut")
]


@pytest.mark.parametrize(("site", "pack_id"), DATA)
def test_the_evidence_page_shows_every_error_and_every_failed_trial(viewer, site, pack_id):
    page = viewer(f"{pack_id}/bang-chung", site=site)
    found = page.evaluate(
        """() => dataset().ways.map((way) => {
          const all = graded(dataset(), way.id);
          const causes = causesOf(dataset(), way.id);
          const tags = (one) => [
            ...(one.repeated === null ? [] : [one.repeated ? "Lỗi lặp lại" : "Lỗi lẻ"]),
            ...(one.v === "h" ? ["Phạm điều cấm"] : []),
          ];
          return { id: way.id, total: all.length,
                   texts: causes.map((one) => one.text), tags: causes.map(tags),
                   hits: causes.map((one) => one.hits.map(link)),
                   lost: all.filter(failed).map(link),
                   open: all.filter((x) => verdictOf(x) === "u").map(link),
                   every: all.map(link) };
        })"""
    )
    for way in found:
        page.locator(f'.picker a[href="#{pack_id}/bang-chung/{way["id"]}"]').click()
        expect(page.locator(".picker [aria-current]")).to_have_attribute(
            "href", f"#{pack_id}/bang-chung/{way['id']}"
        )
        blocks = page.locator(".fault")
        expect(blocks).to_have_count(len(way["texts"]))
        linked = set()
        for block, text, tags, hits in zip(blocks.all(), way["texts"], way["tags"], way["hits"], strict=True):
            expect(block.locator("h2")).to_have_text(text)
            expect(block.locator(".tag")).to_have_text(tags)
            expect(block.locator(".tags .soft")).to_have_text(f"{len(hits)}/{way['total']} lượt")
            shown = block.locator(".trials a").evaluate_all("(all) => all.map((a) => a.getAttribute('href'))")
            assert shown == hits
            assert set(shown) <= set(way["lost"])
            linked |= set(shown)
        assert linked == set(way["lost"])
        unclear = page.locator(".sec", has_text="Lượt chưa rõ").locator(".trials a")
        expect(unclear).to_have_count(len(way["open"]))
        assert unclear.evaluate_all("(all) => all.map((a) => a.getAttribute('href'))") == way["open"]
        if not way["texts"]:
            expect(page.locator(".clear")).to_be_visible()
        for href in way["every"]:
            expect(page.locator(f'.grid a[href="{href}"]')).to_have_count(1)


def test_the_trials_nobody_could_grade_are_listed(viewer):
    page = viewer(f"{QUOTES}/bang-chung/no-skill", site="real")
    section = page.locator(".sec", has_text="Lượt chưa rõ")
    expect(section).to_contain_text("chưa chấm được, không tính là đạt")
    expect(section.locator(".trials a")).to_have_count(2)


def test_a_skill_without_errors_says_so(viewer):
    page = viewer(f"{QUOTES}/bang-chung/skill-a", site="real")
    expect(page.locator(".clear")).to_have_text("Không thấy lỗi nào ở 18 lượt đã thử.")
    expect(page.locator(".fault")).to_have_count(0)
    expect(page.locator(".grid")).to_be_visible()


@pytest.mark.parametrize(("pack_id", "way"), [(QUOTES, "Skill C"), (INTERVIEW, "Skill viết đủ")])
def test_the_evidence_opens_on_the_first_skill_with_errors(viewer, pack_id, way):
    for place in ("bang-chung", "bang-chung/khong-co"):
        page = viewer(f"{pack_id}/{place}", site="real")
        expect(page.locator(".picker [aria-current] b")).to_have_text(way)


def test_the_way_without_a_skill_is_offered_as_the_baseline(viewer):
    page = viewer(f"{INTERVIEW}/bang-chung/no-skill", site="real")
    choice = page.locator(".picker [aria-current]")
    expect(choice).to_have_text("Không skillMốc so sánh")
    expect(choice.locator("svg")).to_have_count(0)
    expect(page.locator(".fault").first).to_be_visible()


def test_an_error_names_the_rule_the_answer_and_the_fix(viewer, data):
    page = viewer(f"{INTERVIEW}/bang-chung/skill-cut", site="real")
    first = page.locator(".fault").first
    expect(first.locator("dt")).to_have_text(["Quy định", "Đáp án đúng", "AI viết", "Sai ở đâu", "Cách sửa"])
    expect(first.locator("dd").first).to_have_text("Hỏi lại đúng lúc")
    viewer(f"{QUOTES}/bang-chung/skill-c", site="real")
    expect(page.locator(".fault").first.locator("dt").first).to_have_text("Lỗi bộ chấm ghi")
    written = data["real"][QUOTES]["reviews"]["written_by"]
    expect(page.locator(".faults")).to_contain_text(written)


@pytest.mark.parametrize(
    ("place", "names"),
    [
        (f"{INTERVIEW}/bang-chung/skill-full", ["Quy định", "AI viết", "Sai ở đâu", "Cách sửa"]),
        (f"{INTERVIEW}/bang-chung/no-skill", ["Quy định", "Bộ chấm ghi"]),
    ],
)
def test_an_error_repeats_nothing_and_leaves_out_an_answer_about_something_else(viewer, place, names):
    page = viewer(place, site="real")
    block = page.locator(".fault", has_text=re.compile("Chỉ hai câu hỏi|Số câu hỏi ngoài khoảng"))
    expect(block.locator("dt")).to_have_text(names)


def test_on_a_phone_the_reason_comes_before_the_chat(viewer):
    page = viewer(f"{INTERVIEW}/trai-nganh-skill-full-2", site="real")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".proof .quote")).to_be_in_viewport(ratio=1)
    page.locator(".proof .quote").click()
    expect(page.locator("#ans mark.on").first).to_be_in_viewport()


def test_choosing_on_the_evidence_keeps_the_place_and_the_focus(viewer):
    page = viewer(f"{INTERVIEW}/bang-chung", site="real")
    page.set_viewport_size({"width": 1440, "height": 500})
    second = page.locator(".picker a", has_text="Skill cắt bớt")
    second.focus()
    page.evaluate("document.getElementById('app').scrollTop = 120")
    page.keyboard.press("Enter")
    expect(page.locator(".fault")).to_have_count(2)
    expect(second).to_be_focused()
    assert page.evaluate("document.getElementById('app').scrollTop") == 120


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_every_failed_trial_of_a_skill_shows_the_wrong_sentence_at_once(viewer, pack_id):
    page = viewer(f"{pack_id}/ket-luan", site="real")
    places = page.evaluate(
        """() => skillsOf(dataset()).flatMap((way) => graded(dataset(), way.id).filter(failed)
          .map((x) => ({ href: link(x), quoted: faultsIn(x).some((one) => one.q) })))"""
    )
    assert places
    for place in places:
        page = viewer(place["href"][1:], site="real")
        expect(page.locator(".result .stamp")).to_be_in_viewport(ratio=1)
        expect(page.locator(".asked")).to_be_in_viewport(ratio=1)
        if place["quoted"]:
            expect(page.locator(".why .quote, .why .wrote").first).to_be_in_viewport(ratio=1)


def test_the_sentence_of_the_example_is_marked_on_the_trial(viewer, data):
    fixes = [one for pack_id in (QUOTES, INTERVIEW) for one in data["real"][pack_id]["reviews"]["fixes"]]
    assert len(fixes) >= 5
    for pack_id in (QUOTES, INTERVIEW):
        for fix in data["real"][pack_id]["reviews"]["fixes"]:
            given = fix["example"]
            page = viewer(f"{pack_id}/{slug(given['trial'])}", site="real")
            marked_text = "".join(page.locator("#ans mark.shown").all_text_contents())
            wanted = re.sub(r"[*`_\s]", "", given["quote"])
            assert re.sub(r"\s", "", marked_text) == wanted
            expect(page.locator(".proof dd").nth(1)).to_have_text(given["why"])
            page.locator(".proof .quote").click()
            expect(page.locator("#ans mark.on").first).to_be_in_viewport()


def test_the_card_leads_to_the_wrong_sentence_in_one_click(viewer, data):
    page = viewer(f"{INTERVIEW}/ket-luan/skill-cut", site="real")
    given = data["real"][INTERVIEW]["reviews"]["fixes"][1]["example"]
    page.locator(".fixes li a").first.click()
    expect(page.locator(".proof .quote")).to_be_in_viewport(ratio=1)
    expect(page.locator("#ans mark.shown").first).to_be_in_viewport()
    expect(page.locator(".proof .quote")).to_contain_text(given["quote"][:30])
    page.locator(".back a").click()
    expect(page.locator("h1")).to_have_text("Bằng chứng")
    expect(page.locator(".picker [aria-current] b")).to_have_text("Skill cắt bớt")


def test_the_card_leads_to_every_error(viewer, changed):
    def change(packs):
        packs[INTERVIEW]["reviews"].pop("fixes", None)

    site = changed("unfixed", change, base="real")
    page = viewer(f"{INTERVIEW}/ket-luan/skill-cut", site=site)
    page.get_by_role("link", name="Xem mọi lỗi").click()
    expect(page.locator("h1")).to_have_text("Bằng chứng")
    expect(page.locator(".picker [aria-current] b")).to_have_text("Skill cắt bớt")


def test_more_errors_than_three_link_to_the_rest(viewer, changed):
    def change(packs):
        run = packs[INTERVIEW]["run"]
        failing = [one for one in run["trials"] if one["config"] == "SKILL_FULL"][:4]
        for trial in failing:
            trial["verdict"] = "FAIL"
        packs[INTERVIEW]["reviews"]["fixes"] = [
            {"config": "SKILL_FULL", "cause": f"Nguyên nhân {n}", "fix": "", "trials": [trial["trial_id"]]}
            for n, trial in enumerate(failing)
        ]

    page = viewer(f"{INTERVIEW}/ket-luan/skill-full", site=changed("many", change))
    expect(page.locator(".fixes li")).to_have_count(3)
    page.get_by_role("link", name=re.compile(r"^Và \d+ lỗi khác$")).click()
    expect(page.locator(".fault", has_text="Nguyên nhân 3")).to_be_visible()


def test_the_sidebar_keeps_the_way_that_is_open(viewer):
    page = viewer(f"{INTERVIEW}/ket-luan/skill-cut", site="real")
    links = page.locator("#side nav a")

    def hrefs():
        return links.evaluate_all("(all) => all.map((a) => a.getAttribute('href'))")

    def expected(card, evidence):
        return [f"#{INTERVIEW}/{card}", f"#{INTERVIEW}/{evidence}", f"#{INTERVIEW}/cach-cham"]

    assert hrefs() == expected("ket-luan/skill-cut", "bang-chung/skill-cut")
    links.nth(1).click()
    expect(page.locator(".picker [aria-current] b")).to_have_text("Skill cắt bớt")
    page.locator(".trials a").first.click()
    expect(page.locator(".proof")).to_be_visible()
    assert hrefs() == expected("ket-luan/skill-cut", "bang-chung/skill-cut")
    viewer(f"{INTERVIEW}/bang-chung/no-skill", site="real")
    assert hrefs() == expected("ket-luan", "bang-chung/no-skill")


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_three_sections_fit_a_phone_in_one_row(viewer, pack_id):
    page = viewer(f"{pack_id}/ket-luan")
    page.set_viewport_size({"width": 390, "height": 844})
    boxes = [one.bounding_box() for one in page.locator("#side nav a").all()]
    assert len(boxes) == 3
    assert len({round(box["y"]) for box in boxes}) == 1
    assert all(box["x"] >= 0 and box["x"] + box["width"] <= 390 for box in boxes)
    assert page.evaluate("document.querySelector('#side nav').scrollWidth") <= 390


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize(("pack_id", "way"), WAYS)
def test_the_evidence_of_every_way_fits(viewer, pack_id, way, width):
    page = viewer(f"{pack_id}/bang-chung/{way}", site="real")
    page.set_viewport_size({"width": width, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize(
    "place",
    [f"{INTERVIEW}/thieu-mo-ta-skill-cut-1", f"{QUOTES}/c10-skill-c-1", f"{QUOTES}/cach-cham/bo-cham"],
)
def test_the_new_pages_fit_a_phone(viewer, place):
    page = viewer(place, site="real")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


@pytest.mark.parametrize(
    "fold", ["pham-vi", "phep-thu-skill-c", "bo-cham", "ket-qua-cuoi", "so-lieu", "ai-viet"]
)
def test_an_address_opens_one_fold_of_the_method_page(viewer, fold):
    page = viewer(f"{QUOTES}/cach-cham/{fold}", site="real")
    expect(page.locator(f"#{fold}")).to_have_attribute("open", "")
    expect(page.locator(f"#{fold} summary")).to_be_focused()
    expect(page.locator(f"#{fold} summary")).to_be_in_viewport()
    assert page.locator(".fold[open]").count() == 1


def test_the_method_page_states_the_four_conclusions(viewer):
    page = viewer(f"{QUOTES}/cach-cham", site="real")
    expect(page.locator(".rules tbody th")).to_have_text(
        ["Chưa nên dùng", "Cần sửa", "Chưa kết luận được", "Phù hợp trong phạm vi đã thử"]
    )
    expect(page.locator(".rules tbody tr").nth(3)).to_contain_text("6 tình huống, mỗi tình huống 3 lượt")
    expect(page.locator("main")).to_contain_text("ngưỡng do dự án tự đặt")
    expect(page.locator("main h2")).to_have_text(
        [
            "Từ kết quả tới kết luận",
            "Thước đo viết trước khi chạy",
            "Năm lớp đánh giá",
            "Giới hạn và kiểm tra",
        ]
    )
    expect(page.locator(".fold summary b").first).to_have_text("Kết luận này đúng tới đâu?")


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_report_says_what_the_cards_say(viewer, context, pack_id):
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page = viewer(f"{pack_id}/ket-luan", site="real")
    page.click('[data-do="report"]')
    expect(page.locator("#toast")).to_have_text("Đã chép báo cáo")
    parts = page.evaluate("navigator.clipboard.readText()").split("\n## ")[1:]
    ids = [way for pack, way in WAYS if pack == pack_id and way != "no-skill"]
    for way in ids:
        viewer(f"{pack_id}/ket-luan/{way}", site="real")
        name = page.locator(".who b").inner_text()
        part = next(one for one in parts if one.startswith(name))
        lines = part.splitlines()
        assert lines[0].endswith(f": {page.locator('.verdict h2').inner_text()}")
        assert lines[1] == page.locator(".why-line").inner_text()
        for column, block in ((0, part), (1, next(one for one in parts if one.startswith("Không skill")))):
            for row in page.locator(".measures tbody tr").all():
                label = row.locator("th").evaluate("(th) => th.firstChild.textContent")
                cell = row.locator("td").nth(column)
                words = cell.locator("b").text_content()
                note = cell.locator("small")
                said = f"{words} ({note.text_content()})" if note.count() else words
                assert f"- {label}: {said}" in block.splitlines()


@pytest.mark.parametrize("screen", ["ket-luan", "bang-chung", "cach-cham"])
def test_the_report_is_offered_on_the_three_sections(viewer, screen):
    page = viewer(f"{QUOTES}/{screen}")
    expect(page.locator('[data-do="report"]')).to_be_visible()
    viewer(f"{QUOTES}/milestone")
    expect(page.locator('[data-do="report"]')).to_have_count(0)
