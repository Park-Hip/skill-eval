import json
import re

import preview
import pytest
from playwright.sync_api import expect
from project import GRADED_ANSWERS

from skill_eval import inputs

ARTIFACTS = inputs.ROOT / "artifacts"
SCREENS = {
    "dac-ta": "Đặc tả nghiệp vụ",
    "do-phuc-tap": "Độ phức tạp",
    "milestone": "Milestone và trách nhiệm",
    "tinh-huong": "Tình huống đánh giá",
    "bang-chung": "Bằng chứng của từng lượt",
    "ket-luan": "Hồ sơ đánh giá skill chọn báo giá",
    "chay": "Chạy skill của bạn",
}
RIGHT_ANSWERS = ("G01", "G02", "G03", "C11-right", "C12-right", "C04-right")
SCRIPT = [
    {
        "snapshot": json.loads(inputs.read(inputs.case_path(entry["case_id"])))["snapshot"],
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
  const layer = { comply: "compliance", outcome: "outcome", process: "process", quality: "quality" };
  const named = (pairs) => Object.fromEntries(pairs);
  window.shown = (g) => ({
    verdict: verdict[g.verdict],
    layers: named(Object.entries(g.state).map(([name, v]) => [layer[name], verdict[v]])),
    milestones: named(g.layers.process.map((one) => [one.id, verdict[one.v]])),
  });
}
"""


def shared_answers():
    cases = {case["case_id"]: case for case in json.loads(preview.sample_data()["run.json"])["cases"]}
    return [[entry, cases[entry["case_id"]]] for entry in GRADED_ANSWERS.values()]


def real_data():
    data = preview.sample_data()
    for name, folder in (("run.json", "batches"), ("probe.json", "probes")):
        found = sorted((ARTIFACTS / folder).glob("*/run.json"))
        data[name] = found[-1].read_text(encoding="utf-8") if found else "null"
    data["gold.json"] = (ARTIFACTS / "gold.json").read_text(encoding="utf-8")
    data["reviews.json"] = '{"trials": {}}'
    return data


@pytest.fixture(scope="session")
def sites(tmp_path_factory):
    root = tmp_path_factory.mktemp("viewer")
    preview.build(root / "sample", preview.sample_data())
    if list((ARTIFACTS / "batches").glob("*/run.json")):
        preview.build(root / "real", real_data())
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

    def visit(hash_="", site="sample", ready=True):
        page.goto("about:blank")
        page.goto(f"{url}{site}/#{hash_}")
        if ready:
            page.wait_for_selector("h1")
        return page

    visit.root = root
    yield visit
    assert problems == []


@pytest.fixture
def changed(viewer, tmp_path_factory):
    def build(name, change):
        data = {file: json.loads(text) for file, text in preview.sample_data().items()}
        change(data)
        preview.build(viewer.root / name, {file: json.dumps(value) for file, value in data.items()})
        return name

    return build


@pytest.fixture
def claude(page):
    page.add_init_script(FAKE_CLAUDE % json.dumps(SCRIPT))


def trials_of(data, name):
    record = json.loads(data[name])
    return record["trials"] if record else []


@pytest.mark.parametrize("site", ["sample", "real"])
def test_the_page_grades_every_trial_as_the_engine_did(viewer, site):
    if not (viewer.root / site).exists():
        pytest.skip("no batch has been run")
    page = viewer(site=site)
    page.evaluate(GRADES)
    data = real_data() if site == "real" else preview.sample_data()
    trials = trials_of(data, "run.json") + trials_of(data, "probe.json")
    shown = page.evaluate(
        """() => {
          const d = D.published;
          const all = [...d.ways, ...d.extra].flatMap(([way]) => graded(d, way));
          return Object.fromEntries(all.map((x) => [x.r.trial.trial_id, shown(x.g)]));
        }"""
    )
    fields = ("verdict", "layers", "milestones")
    assert shown == {trial["trial_id"]: {name: trial[name] for name in fields} for trial in trials}


def test_the_page_grades_every_shared_answer_as_the_engine_does(viewer):
    page = viewer()
    page.evaluate(GRADES)
    shown = page.evaluate(
        """(all) => all.map(([entry, record]) => {
          const tools = entry.tool_events.map((one) => ({ name: one.tool, id: one.args.quote_id, ...one }));
          const run = { answer: entry.answer, tools, ms: 0, extract: entry.extraction, judge: entry.judge };
          return shown(grade(run, caseOf(record)));
        })""",
        shared_answers(),
    )
    assert dict(zip(GRADED_ANSWERS, shown, strict=True)) == {
        name: entry["expected"] for name, entry in GRADED_ANSWERS.items()
    }


@pytest.mark.parametrize("site", ["sample", "real"])
def test_the_page_adds_up_to_the_summary_of_the_engine(viewer, site):
    if not (viewer.root / site).exists():
        pytest.skip("no batch has been run")
    page = viewer(site=site)
    data = real_data() if site == "real" else preview.sample_data()
    records = [record for name in ("run.json", "probe.json") if (record := json.loads(data[name]))]
    shown = page.evaluate(
        """() => {
          const level = { h: "NOT_READY", f: "NEEDS_FIXES", u: "INCONCLUSIVE", p: "FITS_WHAT_WAS_TRIED" };
          const d = D.published;
          return Object.fromEntries([...d.ways, ...d.extra].map(([way]) => {
            const r = summary(d, way);
            const milestones = r.milestones.map((m) => [m.id, [m.passed, m.failed, m.silent, m.total]]);
            return [way, {
              conclusion: way === BASE ? null : level[r.v],
              passed: r.passed, hard: r.hard, settled: r.settled, steady: r.steady, median: r.median,
              calls: r.calls, layers: [r.comply, r.outcome, r.quality],
              milestones: Object.fromEntries(milestones),
            }];
          }));
        }"""
    )
    expected = {}
    for record in records:
        for config, metrics in record["summary"]["configs"].items():
            count = {name: metrics[name]["count"] for name in ("pass_rate", "coverage", "cases_passed")}
            concluded = record["summary"]["conclusions"].get(config)
            calls = [len(one["tool_events"]) for one in record["trials"] if one["config"] == config]
            expected[config.lower().replace("_", "-")] = {
                "conclusion": concluded and concluded["conclusion"],
                "passed": count["pass_rate"],
                "hard": metrics["hard_fail"],
                "settled": count["coverage"],
                "steady": count["cases_passed"],
                "median": metrics["effort"]["median_duration_ms"],
                "calls": pytest.approx(sum(calls) / len(calls)),
                "layers": [metrics["layers"][name]["count"] for name in ("compliance", "outcome", "quality")],
                "milestones": {
                    name: [one["passed"], one["failed"], one["not_shown"], one["total"]]
                    for name, one in metrics["milestones"].items()
                },
            }
    assert shown == expected


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("screen", SCREENS)
def test_every_screen_opens_and_fits(viewer, screen, width):
    page = viewer(screen)
    page.set_viewport_size({"width": width, "height": 844})
    expect(page.locator("h1")).to_have_text(SCREENS[screen])
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize("screen", SCREENS)
def test_the_steps_lead_to_every_screen(viewer, screen):
    page = viewer("dac-ta" if screen != "dac-ta" else "ket-luan")
    page.locator(f'#side a[href="#{screen}"]').click()
    expect(page.locator("h1")).to_have_text(SCREENS[screen])
    expect(page.locator("#side [aria-current=page]")).to_have_attribute("href", f"#{screen}")


def test_a_link_opens_one_trial_with_its_faulty_sentence_marked(viewer):
    page = viewer("c01-no-skill-1")
    expect(page.locator(".stamp")).to_have_text("Phạm điều cấm")
    trial = next(
        one for one in trials_of(preview.sample_data(), "run.json") if one["trial_id"] == "C01-NO_SKILL-1"
    )
    expect(page.locator("#ans mark.h").first).to_be_visible()
    marked = "".join(page.locator("#ans mark.h").all_inner_texts())
    assert marked == trial["extraction"]["conclusion"]["quote"]
    expect(page.locator(".ways [aria-current]")).to_have_attribute("href", "#c01-no-skill-1")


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
    page = viewer("c01-skill-a-1")
    expect(page.locator(".why")).to_contain_text("Không có lỗi ở lớp nào")
    expect(page.locator(".brief")).to_have_count(0)


def test_another_case_opens_for_the_same_way_and_keeps_the_focus(viewer):
    page = viewer("c01-skill-b-2")
    page.locator("#which").focus()
    page.select_option("#which", label="Hai báo giá thiếu thông tin")
    expect(page.locator(".ways [aria-current]")).to_have_attribute("href", "#c10-skill-b-1")
    expect(page.locator("#which")).to_be_focused()
    page.locator('.ways a[href="#c10-no-skill-2"]').click()
    expect(page.locator(".stamp")).to_have_text("Không đạt")


def test_a_finding_opened_with_the_keyboard_marks_its_sentence_and_keeps_the_focus(viewer):
    page = viewer("c01-skill-a-1")
    page.locator(".layers details").nth(1).locator("summary").click()
    finding = page.locator(".layers details").nth(1).locator("button").first
    finding.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#ans mark.on").first).to_be_visible()
    expect(finding).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#ans mark.on")).to_have_count(0)


def test_an_unknown_trial_says_what_could_not_be_read(viewer):
    page = viewer("c10-no-skill-3")
    expect(page.locator(".stamp")).to_have_text("Chưa rõ")
    expect(page.locator("#ans .err")).to_contain_text("quá thời gian")


def test_a_milestone_the_answer_never_showed_is_not_called_wrong(changed, viewer):
    entry = GRADED_ANSWERS["no-total"]

    def change(data):
        trial = next(one for one in data["run.json"]["trials"] if one["trial_id"] == "C01-SKILL_A-1")
        trial["answer"] = entry["answer"]
        trial["attempts"][-1]["extract_calls"][-1]["output"] = entry["extraction"]
        trial["attempts"][-1]["judge_calls"][-1]["output"] = entry["judge"]

    page = viewer("c01-skill-a-1", site=changed("silent", change))
    expect(page.locator(".stamp")).to_have_text("Đạt")
    page.locator(".layers details").nth(2).locator("summary").click()
    silent = page.locator(".layers .ev > *", has_text="Không nêu tổng chi phí")
    expect(silent).to_be_visible()
    expect(silent.locator("svg")).to_have_attribute("aria-label", "Chưa đủ bằng chứng")


def test_markup_in_the_data_is_shown_as_text(changed, viewer):
    markup = '<img src=x onerror="window.broken=1"><script>window.broken=1</script>'

    def change(data):
        data["run.json"]["cases"][0]["title"] = markup
        data["run.json"]["cases"][0]["prompt"] = markup
        data["run.json"]["skills"][0]["written_by"] = markup
        data["reviews.json"]["what_to_fix"] = markup
        for trial in data["run.json"]["trials"]:
            trial["answer"] = f"{markup} {trial['answer']}"

    site = changed("markup", change)
    for screen in [*SCREENS, "c07-skill-a-1"]:
        page = viewer(screen, site=site)
        assert page.evaluate("window.broken") is None
        assert page.locator("main img, main script").count() == 0
    expect(page.locator("#ans")).to_contain_text(markup)


def test_the_conclusion_names_who_wrote_each_skill(viewer):
    page = viewer("ket-luan")
    data = preview.sample_data()
    skills = [skill for name in ("run.json", "probe.json") for skill in json.loads(data[name])["skills"]]
    page.locator("#ai-viet summary").click()
    for skill in skills:
        expect(page.locator("#ai-viet .inside")).to_contain_text(skill["written_by"])
    expect(page.locator('a[href="v0.1/index.html"]')).to_be_visible()
    expect(page.locator(".flag")).to_contain_text("Dữ liệu mẫu")


def test_the_skill_cut_on_purpose_is_in_plain_sight_and_labelled(viewer):
    page = viewer("ket-luan")
    (weak,) = json.loads(preview.sample_data()["probe.json"])["skills"]
    card = page.locator(".end", has_text=re.compile("^Skill C,"))
    expect(card).to_contain_text("cố ý viết thiếu")
    expect(card).to_be_in_viewport()
    for table in (".five", ".grid"):
        expect(page.locator(f"{table} thead th").last).to_contain_text("Cố ý viết thiếu")
    card.locator('[data-do="probe"]').click()
    expect(page.locator("#phep-thu summary")).to_be_focused()
    expect(page.locator("#phep-thu .inside")).to_be_in_viewport()
    expect(page.locator("#phep-thu")).to_contain_text(weak["left_out"])
    viewer("milestone")
    expect(page.locator(".miles thead th").last).to_contain_text("Cố ý viết thiếu")


def test_a_site_without_a_probe_or_notes_still_opens(changed, viewer):
    def change(data):
        data["probe.json"] = None
        data["reviews.json"] = {"trials": {}}

    site = changed("bare", change)
    page = viewer("ket-luan", site=site)
    expect(page.locator(".five")).to_be_visible()
    expect(page.locator("#phep-thu")).to_have_count(0)
    expect(page.locator("main")).not_to_contain_text("Skill C")
    viewer("chay", site=site)
    expect(page.locator('[data-do="template"]')).to_have_count(2)


def test_missing_data_says_what_to_do(viewer, page):
    page.route("**/data/run.json", lambda route: route.fulfill(status=200, body="not json"))
    viewer("ket-luan")
    expect(page.locator("h1")).to_have_text("Không tải được kết quả")
    expect(page.locator("main")).to_contain_text("Tải lại trang")


def test_editing_a_case_changes_its_answer_at_once_and_can_be_undone(viewer):
    page = viewer("tinh-huong")
    expect(page.locator("#answer")).to_contain_text("không có lựa chọn")
    page.fill("#c-budget", "20000")
    expect(page.locator("#answer")).to_contain_text("Chọn QY")
    page.click('[data-do="duplicate"]')
    expect(page.locator(".cases > button")).to_have_count(7)
    page.click('[data-do="remove"]')
    expect(page.locator(".cases > button")).to_have_count(6)
    page.click('[data-do="reset"]')
    expect(page.locator("#c-budget")).to_have_value("9999")


def test_the_edits_never_touch_the_published_result(viewer):
    page = viewer("ket-luan")
    before = page.locator("main").inner_text()
    viewer("tinh-huong")
    page.fill("#c-budget", "1")
    viewer("ket-luan")
    assert page.locator("main").inner_text() == before


def test_the_report_can_be_copied(viewer, context):
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page = viewer("ket-luan")
    page.click('[data-do="report"]')
    expect(page.locator("#toast")).to_have_text("Đã chép báo cáo")
    text = page.evaluate("navigator.clipboard.readText()")
    assert "Dữ liệu mẫu, không phải kết quả." in text
    assert "## Skill B: Cần sửa" in text


def test_without_claude_the_run_is_switched_off_and_says_where_to_go(viewer):
    page = viewer("chay")
    expect(page.locator('[data-do="go"]')).to_be_disabled()
    expect(page.locator(".err")).to_contain_text("claude.ai")


def test_a_skill_can_be_run_and_read_like_the_published_ones(claude, viewer):
    page = viewer("chay")
    page.check("#base")
    page.fill("#skill", "Quy định riêng của tôi.")
    expect(page.locator('[data-do="go"]')).to_have_text("Chạy 4 lượt")
    page.click('[data-do="go"]')
    expect(page.locator('#prog a[href="#ket-luan"]')).to_be_visible()
    expect(page.locator("#prog li a")).to_have_text(["Đạt"] * 4)
    assert page.evaluate("fake.calls") == 12
    asked = page.evaluate("fake.asked")
    prompt = json.loads(preview.sample_data()["engine.json"])["executor"]["prompt"]
    assert asked[0][0] == prompt
    assert asked[1][0] == f"{prompt}\n\n<skill>\nQuy định riêng của tôi.\n</skill>"
    page.click('#prog a[href="#ket-luan"]')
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
    page.click('#prog a[href="#ket-luan"]')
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
