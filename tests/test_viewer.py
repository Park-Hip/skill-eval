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
    "bang-chung": "Bằng chứng của từng lượt",
    "ket-luan": "Hồ sơ đánh giá",
}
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
    expect(page.locator("#side [aria-current=page]")).to_have_attribute("href", f"#{pack_id}/{screen}")
    page.evaluate("document.querySelectorAll('details').forEach((one) => { one.open = true; })")
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_steps_lead_to_every_screen(viewer, pack_id):
    page = viewer(f"{pack_id}/ket-luan")
    for screen, title in SCREENS.items():
        page.locator(f'#side a[href="#{pack_id}/{screen}"]').click()
        expect(page.locator("h1")).to_contain_text(title)
        expect(page.locator("#side [aria-current=page]")).to_have_attribute("href", f"#{pack_id}/{screen}")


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
    page = viewer(f"{INTERVIEW}/ket-luan")
    page.locator("#pham-vi summary").click()
    expect(page.locator("#pham-vi")).to_contain_text("Chưa thử: biến động trạng thái")


def test_the_limits_are_written_on_the_conclusion(viewer, data):
    page = viewer(f"{INTERVIEW}/ket-luan")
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
    page = viewer(f"{pack_id}/ket-luan", site="real")
    expect(page.locator("#pham-vi")).to_contain_text(said)


@pytest.mark.parametrize(("site", "pack_id"), DATA)
def test_no_kind_of_fault_is_left_out_without_saying_so(viewer, site, pack_id):
    page = viewer(f"{pack_id}/ket-luan", site=site)
    found = page.evaluate("() => waysWith(dataset()).map((way) => way.faults.length)")
    for card, kinds in zip(page.locator("article.end").all(), found, strict=True):
        listed = card.locator("ul a").count()
        rest = card.get_by_text(f"Và {kinds - listed} loại lỗi khác")
        assert listed == kinds or rest.count() == 1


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
    page.locator('#side a[href$="/ket-luan"]').click()
    expect(page.locator(".end b")).to_have_text(["Mốc so sánh", "Chưa phải kết luận", "Chưa phải kết luận"])
    expect(page.locator("[id^=phep-thu]")).to_have_count(0)
    page.locator('[data-do="data"]', has_text="Dữ liệu mẫu").click()
    expect(page.locator(".end b").nth(1)).to_have_text("Phù hợp trong phạm vi đã thử")


def test_markup_in_the_data_is_shown_as_text(changed, viewer):
    markup = '<img src=x onerror="window.broken=1"><script>window.broken=1</script>'

    def change(packs):
        for one in packs.values():
            one["pack"] |= {"title": markup, "summary": markup, "limits": [markup], "contract": markup}
            one["pack"]["overview"][0]["text"] = markup
            one["reviews"]["what_to_fix"] = markup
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
    for place in ["", f"{QUOTES}/chay", *(f"{pack_id}/{screen}" for pack_id, screen in PLACES), *trials]:
        page = viewer(place, site=site)
        assert page.evaluate("window.broken") is None
        assert page.locator("body img, main script").count() == 0
    expect(page.locator("#ans")).to_contain_text(markup)


@pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])
def test_the_conclusion_names_who_wrote_each_skill(viewer, data, pack_id):
    page = viewer(f"{pack_id}/ket-luan")
    page.locator("#ai-viet summary").click()
    for skill in data["sample"][pack_id]["run"]["skills"]:
        expect(page.locator("#ai-viet .inside")).to_contain_text(skill["written_by"])
    expect(page.locator(".flag")).to_contain_text("Dữ liệu mẫu")
    expect(page.locator('a[href="v0.1/index.html"]')).to_have_count(1 if pack_id == QUOTES else 0)


@pytest.mark.parametrize(
    ("pack_id", "way", "name"), [(QUOTES, "skill-c", "Skill C"), (INTERVIEW, "skill-cut", "Skill cắt bớt")]
)
def test_the_skill_cut_on_purpose_is_in_plain_sight_and_labelled(viewer, data, pack_id, way, name):
    page = viewer(f"{pack_id}/ket-luan")
    weak = next(one for one in data["sample"][pack_id]["pack"]["ways"] if one["left_out"])
    card = page.locator(".end", has_text=re.compile(f"^{name},"))
    expect(card).to_contain_text("cố ý viết thiếu")
    expect(card).to_be_in_viewport()
    for table in (".five", ".grid"):
        expect(page.locator(f"{table} thead th").last).to_contain_text("Cố ý viết thiếu")
    card.locator('[data-do="open"]').click()
    expect(page.locator(f"#phep-thu-{way} summary")).to_be_focused()
    expect(page.locator(f"#phep-thu-{way} .inside")).to_be_in_viewport()
    expect(page.locator(f"#phep-thu-{way}")).to_contain_text(weak["left_out"])
    viewer(f"{pack_id}/milestone")
    expect(page.locator(".miles thead th").last).to_contain_text("Cố ý viết thiếu")


def test_the_prediction_says_where_it_was_right_and_where_it_was_wrong(viewer):
    page = viewer(f"{INTERVIEW}/ket-luan")
    page.locator("#phep-thu-skill-cut summary").click()
    lines = page.locator("#phep-thu-skill-cut li")
    expect(lines.nth(0)).to_have_text("Đoán đúng: 2/3 lượt ở tình huống đó trượt.")
    expect(lines.nth(1)).to_contain_text("1 lượt ở tình huống đó vẫn đạt: thiếu mô tả công việc, lượt 3")
    expect(lines.nth(1)).to_contain_text("1 lượt trượt ở tình huống khác: ứng viên trái ngành, lượt 2")
    viewer(f"{QUOTES}/ket-luan", site="real")
    page.locator("#phep-thu-skill-c summary").click()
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
    page = viewer("ket-luan", site=site)
    expect(page.locator(".five")).to_be_visible()
    expect(page.locator("[id^=phep-thu]")).to_have_count(0)
    expect(page.locator(".ends")).not_to_contain_text("Skill C")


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
    expect(page.locator(".end:not(.base)")).to_contain_text("Chưa kết luận được")
    expect(page.locator(".flag")).to_have_count(0)
    page.reload()
    expect(page.locator(".end:not(.base)")).to_contain_text("Chưa kết luận được")
    page.click('[data-do="data"][data-v="cong-bo"]')
    expect(page.locator(".end")).to_have_count(4)


def test_every_case_three_times_is_enough_to_conclude(claude, viewer):
    page = viewer("chay")
    for box in page.locator("[data-pick]").all():
        box.check()
    page.select_option("#times", "3")
    page.click('[data-do="go"]')
    page.click(f'#prog a[href="#{QUOTES}/ket-luan"]')
    expect(page.locator(".end:not(.base)")).to_contain_text("Phù hợp trong phạm vi đã thử")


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
