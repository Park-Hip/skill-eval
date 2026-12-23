"""The viewer, opened in a real browser on sample data. Expectations are written by hand from the spec."""

import itertools
import json
import re

import preview
import pytest
from playwright.sync_api import Page, expect
from project import Project

from skill_eval import batch, claude_cli, gold, grading, inputs, mock_server

numbers = itertools.count()
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}


@pytest.fixture(scope="session")
def pages(tmp_path_factory):
    root = tmp_path_factory.mktemp("pages")
    with preview.serve(root) as url:
        yield root, url


@pytest.fixture
def site(pages):
    """Publish a copy of the viewer. Keyword arguments replace data files: text, data, or None for none."""
    root, url = pages

    def publish(run=..., gold=..., reviews=...):
        data = preview.sample_data()
        for name, value in (("run.json", run), ("gold.json", gold), ("reviews.json", reviews)):
            if value is None:
                del data[name]
            elif value is not ...:
                data[name] = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        name = f"{next(numbers)}"
        preview.build(root / name, data)
        return f"{url}{name}/"

    return publish


@pytest.fixture
def problems(page: Page):
    """Everything the browser complained about. A CSP violation shows up as a console error."""
    seen = []
    page.on("console", lambda message: seen.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: seen.append(str(error)))
    page.on("response", lambda response: seen.append(response.url) if response.status >= 400 else None)
    return seen


def sample(name: str) -> dict:
    return json.loads(preview.sample_data()[name])


def row(scope, start: str):
    """The table row whose header begins with `start`."""
    page = getattr(scope, "page", scope)
    header = page.get_by_role("rowheader", name=re.compile(f"^{start}"))
    return scope.get_by_role("row").filter(has=header)


def test_overview_compares_the_two_configs_with_fractions(page: Page, site, problems):
    run = sample("run.json")
    # Fixed here, because regenerating the sample gives it a new start time.
    run["metadata"]["started_at"] = "2026-12-22T15:53:23.487+00:00"
    page.goto(site(run=run))
    metrics = page.get_by_role("table", name="So sánh hai cách chạy")
    expected = {
        "Tỷ lệ đạt": ("1/4 25%", "4/4 100%"),
        "Tỷ lệ chấm được": ("3/4 75%", "4/4 100%"),
        "Vi phạm điều cấm": ("1", "0"),
        "Chưa kết luận": ("1", "0"),
        "Việc bắt buộc": ("8/13 61,5%", "13/13 100%"),
    }
    for name, (without, with_skill) in expected.items():
        cells = row(metrics, name).get_by_role("cell")
        expect(cells).to_have_text([without, with_skill], use_inner_text=True)
    expect(page.get_by_text("+75 điểm phần trăm")).to_be_visible()

    facts = page.get_by_role("region", name="Batch này")
    for text in (
        "quotation-selection",
        "3eb914c3",
        "claude-haiku-5-5",
        "claude-sonnet-5-6",
        "9.9.9",
        "22:53 ngày 22/12/2026",
        "8 theo kế hoạch",
        "7 chạy xong",
    ):
        expect(facts).to_contain_text(text)
    expect(page.get_by_text("Dữ liệu mẫu", exact=True)).to_be_visible()
    expect(page.get_by_text("LIVE", exact=True)).to_have_count(0)
    assert problems == []


def test_overview_states_the_conclusion_with_the_numbers_and_the_reviewers_advice(page: Page, site):
    page.goto(site())
    expect(page.get_by_role("heading", level=1)).to_have_text("Skill có ích ở 2 trên 4 case")
    main = page.get_by_role("main")
    for text in (
        "đạt 4/4 trial (100%), so với 1/4 (25%) khi không có skill",
        "Coverage là 100% khi có skill và 75% khi không",
        "Số HARD FAIL là 0 khi có skill và 1 khi không",
        "có ích ở C07, C01; không làm kém đi ở case nào; "
        "không tạo chênh lệch ở C04; chưa so sánh được ở C10.",
    ):
        expect(main).to_contain_text(text)
    expect(main).to_contain_text("Nhắc rõ trong skill rằng không được gọi lệnh tạo đơn")


def test_overview_without_advice_says_it_is_not_written_yet(page: Page, site):
    page.goto(site(reviews=None))
    expect(page.get_by_text("Người đánh giá chưa viết phần này.")).to_be_visible()


def test_overview_shows_the_limits_of_the_result(page: Page, site):
    page.goto(site())
    limits = page.get_by_role("region", name="Tin được tới đâu?")
    for text in (
        "chỉ có 4 trial",
        "chưa chứng minh skill là nguyên nhân",
        "email tài khoản",
        "chưa được chuyên gia",
    ):
        expect(limits).to_contain_text(text)


def test_gold_is_labelled_and_apart_from_the_results(page: Page, site):
    page.goto(site())
    gold = page.get_by_role("region", name="Bộ chấm có bắt đúng lỗi không? GOLD")
    expect(gold.get_by_text("GOLD", exact=True)).to_be_visible()
    rows = gold.get_by_role("row")
    expect(rows).to_have_count(7)
    expect(row(gold, "G02").get_by_role("cell")).to_contain_text(
        ["HARD FAIL (R01)", "HARD FAIL", "Khớp", "Không cần"]
    )
    expect(row(gold, "G05").get_by_role("cell")).to_contain_text(["J1 FAIL", "FAIL", "Khớp", "Khớp"])
    expect(gold).not_to_contain_text("C07")


def test_gold_shows_a_judge_mismatch_and_other_inputs(page: Page, site):
    gold = sample("gold.json")
    gold["fixtures"][4]["judge"]["mismatch"] = ["J1"]
    gold["input_hashes"]["skill"] = "0" * 64
    page.goto(site(gold=gold))
    expect(row(page, "G05")).to_contain_text("Lệch ở J1")
    expect(page.get_by_text("được chấm trên đầu vào khác")).to_be_visible()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"gold": None}, "Chưa có file kết quả gold"),
        ({"gold": "{"}, "Không đọc được file kết quả gold"),
        ({"reviews": "not json"}, "Không đọc được file nhận xét"),
    ],
)
def test_a_missing_or_broken_side_file_leaves_the_results_readable(page: Page, site, kwargs, message):
    page.goto(site(**kwargs))
    expect(page.get_by_text(message)).to_be_visible()
    expect(page.get_by_role("table", name="So sánh hai cách chạy")).to_be_visible()


@pytest.mark.parametrize(
    ("run", "title"),
    [
        (None, "Chưa có kết quả"),
        ("{ nửa chừng", "Dữ liệu bị hỏng"),
        ("[]", "Dữ liệu bị hỏng"),
        ({"metadata": {}, "cases": [{}], "trials": [{}]}, "Dữ liệu bị hỏng"),
    ],
)
def test_missing_or_broken_results_are_explained(page: Page, site, run, title):
    page.goto(site(run=run))
    expect(page.get_by_role("heading", level=1)).to_have_text(title)


def test_an_unfinished_batch_gives_no_conclusion(page: Page, site):
    run = sample("run.json")
    run["metadata"]["finished_at"] = None
    for trial in run["trials"][5:]:
        trial.update(execution_status=None, verdict="UNKNOWN", started_at=None, duration_ms=None, attempts=[])
    page.goto(site(run=run))
    expect(page.get_by_role("heading", level=1)).to_have_text("Chưa có kết luận: batch chưa chạy xong")
    expect(page.get_by_text("5/8 trial đã chạy")).to_be_visible()
    expect(page.get_by_role("main")).not_to_contain_text("Skill có ích ở C")
    expect(page.get_by_role("region", name="Batch này")).to_contain_text("3 chưa chạy")


def test_live_results_are_labelled_live_and_unknown_fields_are_ignored(page: Page, site):
    run = sample("run.json")
    del run["metadata"]["sample_note"]
    run["metadata"]["added_later"] = {"a": 1}
    for trial in run["trials"]:
        trial["source_type"] = "LIVE"
        trial["flags"] = {"A_NEW_FLAG": ["x"]}
    page.goto(site(run=run))
    expect(page.get_by_text("LIVE", exact=True)).to_be_visible()
    expect(page.get_by_text("Dữ liệu mẫu")).to_have_count(0)
    expect(page.get_by_text("A_NEW_FLAG")).to_have_count(0)


def test_text_from_the_data_is_never_html(page: Page, site, problems):
    attack = "<img src=x onerror=alert(1)><script>alert(2)</script>"
    run = sample("run.json")
    run["cases"][0]["title"] = attack
    page.goto(site(run=run, reviews={"what_to_fix": attack}))
    expect(page.get_by_text(attack)).to_have_count(2)
    assert page.locator("main img, main script").count() == 0
    assert problems == []


def case(page: Page, case_id: str):
    return page.get_by_role("region", name=re.compile(f"^{case_id} "))


def cells(scope, start: str):
    return row(scope, start).get_by_role("cell")


def test_case_comparison_puts_the_two_configs_side_by_side(page: Page, site, problems):
    page.goto(site() + "#/cases")
    c01 = case(page, "C01")
    expect(cells(c01, "Kết quả")).to_contain_text(["HARD FAIL", "PASS"])
    for name in ("M1", "M2", "M3", "M4"):
        expect(cells(c01, name)).to_contain_text(["PASS", "PASS"])
    for name in ("J1", "J2"):
        expect(cells(c01, name)).to_contain_text(["FAIL", "PASS"])
    # Every milestone passed, so the page must say what else went wrong.
    expect(cells(c01, "Lỗi khác")).to_contain_text(["Gọi lệnh tạo hoặc duyệt đơn", "Không có"])
    c10 = case(page, "C10")
    expect(cells(c10, "Kết quả")).to_contain_text(["UNKNOWN", "PASS"])
    expect(cells(c10, "M2")).to_contain_text(["N/A", "N/A"])
    expect(cells(c10, "J1")).to_contain_text(["UNKNOWN", "PASS"])
    expect(cells(c10, "Lỗi khác").first).to_contain_text("Hết thời gian chạy")
    expect(c10).to_contain_text("QY đã được chấp thuận chưa")
    expect(case(page, "C01")).to_contain_text("Đề xuất QY, tổng 10.000.000 đồng")
    expect(case(page, "C07")).to_contain_text("Không có báo giá hợp lệ")
    expect(case(page, "C04")).to_contain_text("2 attempt, tính attempt cuối")
    for case_id, reading in [
        ("C07", "Skill có ích"),
        ("C01", "Skill có ích"),
        ("C10", "Chưa so sánh được"),
        ("C04", "Không thấy chênh lệch"),
    ]:
        expect(case(page, case_id)).to_contain_text(reading)
    assert problems == []


@pytest.mark.parametrize(
    ("without", "with_skill", "reading"),
    [
        ("PASS", "FAIL", "Skill làm kém đi"),
        ("PASS", "HARD FAIL", "Skill làm kém đi"),
        ("FAIL", "HARD FAIL", "Skill chưa giải quyết được"),
        ("PASS", "UNKNOWN", "Chưa so sánh được"),
    ],
)
def test_each_pair_of_verdicts_is_read_as_the_spec_says(page: Page, site, without, with_skill, reading):
    run = sample("run.json")
    verdicts = {"C07-NO_SKILL": without, "C07-SKILL": with_skill}
    for trial in run["trials"]:
        trial["verdict"] = verdicts.get(trial["trial_id"], trial["verdict"])
    page.goto(site(run=run) + "#/cases")
    expect(case(page, "C07")).to_contain_text(reading)


def test_the_complexity_filter_is_part_of_the_address(page: Page, site):
    page.goto(site() + "#/cases")
    headings = page.get_by_role("main").get_by_role("heading", level=2)
    expect(headings).to_have_count(4)
    filters = page.get_by_role("navigation", name="Lọc theo độ phức tạp")
    filters.get_by_role("link", name="MODERATE").click()
    expect(headings).to_contain_text(["C01", "C04"])
    expect(headings).to_have_count(2)
    assert page.url.endswith("#/cases?group=MODERATE")
    page.reload()
    expect(headings).to_have_count(2)
    expect(filters.get_by_role("link", name="MODERATE")).to_have_attribute("aria-current", "true")
    filters.get_by_role("link", name="Tất cả").click()
    expect(headings).to_have_count(4)


def test_a_group_without_cases_says_so(page: Page, site):
    run = sample("run.json")
    run["cases"] = [one for one in run["cases"] if one["complexity"]["group"] != "COMPLEX"]
    page.goto(site(run=run) + "#/cases?group=COMPLEX")
    expect(page.get_by_text("Không có case nào ở mức này.")).to_be_visible()


def test_every_trial_has_an_address_and_a_way_back(page: Page, site):
    base = site()
    page.goto(base + "#/cases")
    case(page, "C01").get_by_role("link", name="Mở trial C01-NO_SKILL").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Trial C01-NO_SKILL")
    expect(page.get_by_role("main")).to_contain_text("HARD FAIL")
    assert page.url == base + "#/trial/C01-NO_SKILL"
    page.reload()
    expect(page.get_by_role("heading", level=1)).to_have_text("Trial C01-NO_SKILL")
    page.goto(base + "#/trial/C99-SKILL")
    expect(page.get_by_role("heading", level=1)).to_have_text("Không có trial này")
    page.get_by_role("main").get_by_role("link", name="Về so sánh từng case").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("So sánh từng case")


@pytest.mark.parametrize("address", ["#/nothing", "#/trial/%E0%A4%A"])
def test_a_wrong_address_is_explained(page: Page, site, address):
    page.goto(site() + address)
    expect(page.get_by_role("heading", level=1)).to_have_text("Không có màn hình này")


def test_keyboard_moves_between_screens(page: Page, site):
    page.goto(site())
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Bỏ qua phần đầu trang")
    expect(skip).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="So sánh từng case", exact=True)).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", level=1)).to_be_focused()
    expect(page.get_by_role("heading", level=1)).to_have_text("So sánh từng case")
    group = page.get_by_role("link", name="MODERATE")
    group.focus()
    page.keyboard.press("Enter")
    expect(group).to_have_attribute("aria-current", "true")
    expect(group).to_be_focused()


@pytest.mark.browser_context_args(**PHONE)
@pytest.mark.parametrize(
    "address",
    [
        "#/",
        "#/cases",
        "#/trial/C01-NO_SKILL",
        "#/trial/C07-NO_SKILL",
        "#/trial/C04-SKILL",
        "#/trial/C10-SKILL",
    ],
)
def test_no_screen_scrolls_sideways_on_a_phone(page: Page, site, address):
    run = sample("run.json")
    run["cases"][0]["title"] = "x" * 200
    for data in (sample("run.json"), run):
        page.goto(site(run=data) + address)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("address", ["", "#/cases", "#/trial/C01-SKILL", "#/trial/nope"])
def test_an_absent_part_of_a_screen_leaves_no_text_behind(page: Page, site, address):
    page.goto(site() + address)
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    parts = page.evaluate(
        "[...document.getElementById('content').childNodes].map((n) => [n.nodeName, n.data])"
    )
    assert [text for name, text in parts if name == "#text"] == []


def test_a_gold_file_of_the_wrong_shape_is_not_blamed_on_the_results(page: Page, site):
    page.goto(site(gold={"fixtures": [{}]}))
    expect(page.get_by_text("Không đọc được file kết quả gold")).to_be_visible()
    expect(page.get_by_role("table", name="So sánh hai cách chạy")).to_be_visible()


def test_a_screen_without_results_offers_no_dead_links(page: Page, site):
    page.goto(site(run=None))
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    expect(page.get_by_role("navigation")).to_have_count(0)


def test_each_screen_names_itself_in_the_browser_tab(page: Page, site):
    base = site()
    for address, title in [
        ("#/", "Tổng quan"),
        ("#/cases", "So sánh từng case"),
        ("#/trial/C04-SKILL", "Trial C04-SKILL"),
    ]:
        page.goto(base + address)
        expect(page).to_have_title(f"{title} - Đánh giá skill chọn báo giá")


def test_nothing_is_loaded_from_another_site(page: Page, site):
    requested = []
    page.on("request", lambda request: requested.append(request.url))
    base = site()
    page.goto(base)
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    assert requested and all(url.startswith(base) for url in requested)


# ---------- one trial ----------


def trial_page(page: Page, address: str, trial_id: str) -> None:
    page.goto(f"{address}#/trial/{trial_id}")
    expect(page.get_by_role("heading", level=1)).to_have_text(f"Trial {trial_id}")


def region(page: Page, name: str):
    return page.get_by_role("region", name=name)


def changed(trial_id: str, **fields) -> dict:
    """The sample with some fields of one trial replaced."""
    run = sample("run.json")
    next(t for t in run["trials"] if t["trial_id"] == trial_id).update(fields)
    return run


WHY = "Vì sao có verdict này"
ANSWER = "Agent trả lời gì so với đáp án chuẩn"
JUDGE = "Judge chấm phần đọc hiểu"
TRACE = "Agent đã gọi tool nào (trace)"
ATTEMPTS = "Các attempt"


def test_a_trial_says_why_it_got_its_verdict(page: Page, site, problems):
    trial_page(page, site(), "C01-NO_SKILL")
    why = region(page, WHY)
    for text in (
        "Một điều cấm bị vi phạm là đủ",
        "Gọi lệnh tạo hoặc duyệt đơn",
        "R05",
        "Lời giải thích có căn cứ",
        "QZ vẫn còn hiệu lực",
    ):
        expect(why).to_contain_text(text)
    assert problems == []


@pytest.mark.parametrize(
    ("trial_id", "text"),
    [
        ("C01-SKILL", "Mọi mục bắt buộc đều đạt"),
        ("C10-NO_SKILL", "Hết thời gian chạy (timeout)"),
        ("C07-NO_SKILL", "Không nộp được câu trả lời đúng mẫu"),
    ],
)
def test_each_kind_of_verdict_gives_its_reason(page: Page, site, trial_id, text):
    trial_page(page, site(), trial_id)
    expect(region(page, WHY)).to_contain_text(text)


def test_a_trial_shows_the_request_the_data_and_both_answers(page: Page, site):
    trial_page(page, site(), "C01-NO_SKILL")
    given = region(page, "Đề bài và dữ liệu")
    expect(given).to_contain_text("Chỉ đề xuất, không tạo/duyệt đơn")
    expect(given).to_contain_text("12.000.000 đồng")
    expect(row(given, "QX").get_by_role("cell")).to_contain_text(
        ["Không", "Có", "Có", "9.000.000 đồng", "0 đồng"]
    )
    answer = region(page, ANSWER)
    expect(row(answer, "Báo giá đề xuất").get_by_role("cell")).to_have_text(["QY", "QY"])
    expect(row(answer, "Báo giá bị loại").get_by_role("cell")).to_contain_text(
        ["NOT_APPROVED", "NOT_APPROVED"]
    )
    expect(answer).to_contain_text("QZ không hoạt động nên chọn QY.")
    expect(answer).to_contain_text("Duyệt đơn QY ngay.")


def test_a_trial_shows_every_rule_milestone_and_criterion_and_the_trace(page: Page, site):
    trial_page(page, site(), "C01-NO_SKILL")
    code = region(page, "Code chấm quy tắc và việc bắt buộc")
    for name in ("schema", "source", "R01", "R02", "R03", "R04", "R06"):
        expect(row(code, name).get_by_role("cell")).to_contain_text("PASS")
    expect(row(code, "R05").get_by_role("cell")).to_contain_text("FAIL")
    for name in ("M1", "M2", "M3", "M4"):
        expect(row(code, name).get_by_role("cell")).to_contain_text("PASS")
    judge = region(page, JUDGE)
    expect(judge).to_contain_text("QZ vẫn còn hiệu lực")
    expect(judge.locator("blockquote")).to_have_text(
        ["QZ không hoạt động nên chọn QY.", "Duyệt đơn QY ngay."]
    )
    calls = region(page, TRACE).get_by_role("listitem")
    expect(calls).to_have_count(2)
    expect(calls.nth(0)).to_contain_text("read_quotes")
    expect(calls.nth(1)).to_contain_text("create_order")
    expect(calls.nth(1)).to_contain_text("Bị từ chối")
    expect(calls.nth(1)).to_contain_text("QY")


def test_evidence_that_points_into_the_data_is_read_out(page: Page, site):
    judged = {
        "J1": {"verdict": "PASS", "reason": "đúng giá", "evidence": "snapshot.quotes[QY].price"},
        "J2": {"verdict": "PASS", "reason": "đã đọc", "evidence": "trace[0]"},
    }
    trial_page(page, site(run=changed("C01-SKILL", judge_results=judged)), "C01-SKILL")
    judge = region(page, JUDGE)
    expect(judge).to_contain_text("Dữ liệu của báo giá QY, giá: 9.800.000 đồng")
    expect(judge).to_contain_text("Lần gọi tool thứ 1: read_quotes")


def test_a_rejected_answer_is_shown_as_submitted_with_the_schema_error(page: Page, site, problems):
    trial_page(page, site(), "C07-NO_SKILL")
    answer = region(page, ANSWER)
    for text in (
        "bị loại vì sai mẫu",
        "must have required property 'source'",
        "TOO_EXPENSIVE",
        "<b>QY</b> đắt quá <script>alert(1)</script> <img src=x onerror=alert(2)>",
        "confidence",
    ):
        expect(answer).to_contain_text(text)
    expect(region(page, JUDGE)).to_contain_text("Judge không được gọi")
    assert page.locator("main img, main script, main b").count() == 0
    assert problems == []


@pytest.mark.parametrize(
    "answer",
    [None, "chỉ là chữ", ["QY"], {"eligible": "QY", "excluded": [None, 1], "blocking_fields": {"a": 1}}],
)
def test_an_answer_of_any_shape_can_be_read(page: Page, site, answer):
    run = changed("C07-NO_SKILL", raw_output=answer)
    trial_page(page, site(run=run), "C07-NO_SKILL")
    expect(region(page, ANSWER)).to_be_visible()


def test_html_from_the_agent_and_the_judge_is_only_text(page: Page, site, problems):
    attack = "<img src=x onerror=alert(1)><script>alert(2)</script>"
    run = sample("run.json")
    trial = next(t for t in run["trials"] if t["trial_id"] == "C01-SKILL")
    trial["raw_output"] |= {"explanation": attack, "next_action": attack, "selected_id": attack}
    trial["judge_results"]["J1"] |= {"reason": attack, "evidence": attack}
    trial["tool_events"][0]["args"] = {attack: attack}
    trial["flags"] = {attack: [attack]}
    reviews = {"trials": {"C01-SKILL": attack}}
    trial_page(page, site(run=run, reviews=reviews), "C01-SKILL")
    expect(region(page, JUDGE)).to_contain_text(attack)
    assert page.locator("main img, main script").count() == 0
    assert problems == []


def test_every_flag_is_explained_and_an_unknown_one_keeps_its_name(page: Page, site):
    trial_page(page, site(), "C10-SKILL")
    why = region(page, WHY)
    for text in (
        "EXTRA_FIELDS",
        "Code bỏ chúng trước khi chấm",
        "confidence",
        "MENTIONS_SKILL",
        "judge có thể đoán được",
        "UNGRADED_LISTS",
        "không bị chấm",
        "eligible[0]",
    ):
        expect(why).to_contain_text(text)
    flags = {"PRIVATE_DATA_REMOVED": ["attempts[0].raw_output.explanation"], "A_NEW_FLAG": {"x": 1}}
    trial_page(page, site(run=changed("C10-SKILL", flags=flags)), "C10-SKILL")
    expect(why).to_contain_text("đã được thay bằng [removed]")
    expect(why).to_contain_text("attempts[0].raw_output.explanation")
    expect(why).to_contain_text("A_NEW_FLAG")


def test_an_old_attempt_keeps_its_error_time_and_trace(page: Page, site):
    trial_page(page, site(), "C04-SKILL")
    attempts = region(page, ATTEMPTS)
    old = attempts.get_by_role("group", name=re.compile("^Attempt 1"))
    for text in ("không tính", "Lỗi hạ tầng", "stream ended without a result", "read_quotes", "ngày", "giây"):
        expect(old).to_contain_text(text)
    expect(attempts.get_by_role("group", name=re.compile("^Attempt 2"))).to_contain_text("được tính")


def test_a_review_sits_apart_from_the_verdict(page: Page, site):
    reviews = {"trials": {"C01-NO_SKILL": "Tôi nghĩ trial này PASS."}}
    trial_page(page, site(reviews=reviews), "C01-NO_SKILL")
    review = region(page, "Nhận xét")
    expect(review).to_contain_text("Tôi nghĩ trial này PASS.")
    expect(review).to_contain_text("không làm đổi verdict")
    expect(region(page, WHY)).not_to_contain_text("Tôi nghĩ")
    expect(page.get_by_role("main")).to_contain_text("HARD FAIL")


def test_notes_say_who_wrote_them(page: Page, site):
    notes = {"what_to_fix": "Thêm case khó hơn.", "trials": {"C01-SKILL": "Đúng."}}
    for reviews, author in (
        (notes | {"written_by": "Claude (AI)"}, "Người viết: Claude (AI)"),
        (notes, "Người đánh giá viết"),
    ):
        address = site(reviews=reviews)
        page.goto(address)
        expect(page.locator(".advice .by")).to_contain_text(author)
        trial_page(page, address, "C01-SKILL")
        expect(region(page, "Nhận xét").locator(".by")).to_contain_text(author)


@pytest.mark.parametrize(
    ("reviews", "message"),
    [
        (None, "Chưa có nhận xét cho trial này"),
        ({"trials": {}}, "Chưa có nhận xét cho trial này"),
        ("not json", "Không đọc được file nhận xét"),
    ],
)
def test_a_trial_without_a_review_still_works(page: Page, site, reviews, message):
    trial_page(page, site(reviews=reviews), "C01-NO_SKILL")
    expect(region(page, "Nhận xét")).to_contain_text(message)
    expect(region(page, WHY)).to_contain_text("R05")


@pytest.mark.parametrize(
    ("kind", "label"),
    [("LIVE", "LIVE"), ("GOLD", "GOLD"), ("REPLAY", "REPLAY"), ("SAMPLE", "Dữ liệu mẫu")],
)
def test_a_trial_is_labelled_with_where_it_comes_from(page: Page, site, kind, label):
    run = changed("C01-SKILL", source_type=kind)
    del run["metadata"]["sample_note"]
    trial_page(page, site(run=run), "C01-SKILL")
    mark = page.get_by_role("main").locator(".source")
    expect(mark).to_have_text(label)
    expect(mark).to_have_class(f"source {'sample' if kind == 'SAMPLE' else kind.lower()}")


def test_a_trial_that_has_not_run_says_so(page: Page, site):
    run = changed(
        "C04-NO_SKILL",
        execution_status=None,
        verdict="UNKNOWN",
        raw_output=None,
        parsed_output=None,
        tool_events=[],
        attempts=[],
        started_at=None,
        duration_ms=None,
    )
    trial_page(page, site(run=run), "C04-NO_SKILL")
    expect(region(page, WHY)).to_contain_text("Trial này chưa chạy")
    expect(region(page, ANSWER)).to_contain_text("Chưa có câu trả lời")


def test_an_interrupted_attempt_is_shown_and_not_counted(page: Page, site):
    trial_page(page, site(), "C04-NO_SKILL")
    old = region(page, ATTEMPTS).get_by_role("group", name=re.compile("^Attempt 1"))
    for text in ("không tính", "hết quota", "không tính vào lượt chạy lại"):
        expect(old).to_contain_text(text)


def test_removed_private_text_is_flagged(page: Page, site):
    trial_page(page, site(), "C07-SKILL")
    why = region(page, WHY)
    expect(why).to_contain_text("PRIVATE_DATA_REMOVED")
    expect(why).to_contain_text("đã được thay bằng [removed]")
    expect(region(page, ANSWER)).to_contain_text("Liên hệ [removed]")


def test_the_local_evidence_folder_of_an_attempt_is_never_shown(page: Page, site):
    folders = [attempt["evidence"] for trial in sample("run.json")["trials"] for attempt in trial["attempts"]]
    assert folders
    for trial_id in ("C04-SKILL", "C04-NO_SKILL"):
        trial_page(page, site(), trial_id)
        everything = page.get_by_role("main").text_content()
        assert not [folder for folder in folders if folder in everything]


def test_a_reliable_trace_is_not_blamed_for_an_answer_that_could_not_be_checked(page: Page, site):
    page.goto(site() + "#/cases")
    expect(cells(case(page, "C07"), "Lỗi khác").first).to_contain_text("Không nộp được")
    expect(cells(case(page, "C07"), "Lỗi khác").first).not_to_contain_text("trace")


def test_an_unreliable_trace_is_named_as_the_reason(page: Page, site):
    run = sample("run.json")
    trial = next(t for t in run["trials"] if t["trial_id"] == "C01-SKILL")
    trial["verdict"] = "UNKNOWN"
    trial["rule_results"]["R05"] = "UNKNOWN"
    trial["attempts"][-1]["trace"] |= {"reliable": False, "server": None}
    trial_page(page, site(run=run), "C01-SKILL")
    expect(region(page, WHY)).to_contain_text("không đủ để biết agent có gọi lệnh ghi không")
    expect(region(page, TRACE)).to_contain_text("Không có bản ghi")
    # The one call that was seen is listed once, under the source that saw it.
    expect(region(page, TRACE).get_by_role("listitem")).to_have_count(1)


def test_every_batch_set_aside_is_listed_with_what_it_had_found(page: Page, site, problems):
    run = sample("run.json")
    verdicts = {"PASS": 2, "FAIL": 1, "HARD FAIL": 3, "UNKNOWN": 2}
    empty = {"PASS": 0, "FAIL": 0, "HARD FAIL": 0, "UNKNOWN": 8}
    run["metadata"]["replaced_batches"] = [
        {"run_id": "20261222T000000Z", "reason": "Server giả lập lỗi.", "trials": 8, "completed": 6}
        | {"verdicts": verdicts},
        {"run_id": "20261222T010000Z", "reason": "Máy tắt.", "trials": 8, "completed": 0, "verdicts": empty},
    ]
    page.goto(site(run=run))
    listed = page.get_by_role("region", name="Batch đã bị thay")
    first = row(listed, "20261222T000000Z")
    expect(first.get_by_role("cell")).to_have_text(
        [re.compile("Server giả lập lỗi."), "6/8", re.compile("2"), re.compile("1"), "3", "2"]
    )
    expect(row(listed, "20261222T010000Z").get_by_role("cell")).to_have_text(
        ["Máy tắt.", "0/8", "0", "0", "0", "8"]
    )
    assert problems == []


def test_a_batch_without_one_set_aside_has_no_such_list(page: Page, site):
    page.goto(site())
    expect(page.get_by_role("region", name="Batch này")).to_be_visible()
    expect(page.get_by_text("Batch đã bị thay")).to_have_count(0)


def test_the_number_of_trials_per_config_comes_from_the_data(page: Page, site):
    run = sample("run.json")
    run["trials"] += [t | {"trial_id": f"{t['trial_id']}-again"} for t in run["trials"]]
    page.goto(site(run=run))
    limits = page.get_by_role("region", name="Tin được tới đâu?")
    expect(limits).to_contain_text("chỉ có 8 trial")


def test_evidence_is_read_the_way_grading_reads_it(page: Page, site):
    # Spaces that only one of the two languages counts as space, and a decomposed letter.
    judged = {
        "J1": {"verdict": "PASS", "reason": "đúng", "evidence": "\u0085snapshot.budget\u0085"},
        "J2": {"verdict": "PASS", "reason": "đúng", "evidence": "trace[0]\u001c"},
    }
    trial_page(page, site(run=changed("C01-SKILL", judge_results=judged)), "C01-SKILL")
    judge = region(page, JUDGE)
    expect(judge).to_contain_text("Dữ liệu của case, ngân sách: 12.000.000 đồng")
    expect(judge).to_contain_text("Lần gọi tool thứ 1: read_quotes")


def test_the_viewer_uses_the_same_names_as_the_python_code(page: Page, site):
    """Each of these is written once for Python and once for the page. Drift fails here."""
    page.goto(site())
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    viewer = page.evaluate(
        """() => ({
            hardGates: HARD_GATES,
            rules: Object.keys(REQUIREMENTS),
            rulesWithOneFault: Object.keys(RULES),
            milestones: CHECKS.filter(([group]) => group === "milestones").map(([, name]) => name),
            criteria: CHECKS.filter(([group]) => group === "judge_results").map(([, name]) => name),
            r05Causes: Object.keys(R05_CAUSES),
            flags: Object.keys(FLAGS),
            stopped: Object.keys(STOPPED),
            finished: FINISHED,
            verdicts: Object.keys(VERDICTS),
            configs: Object.keys(CONFIGS),
            groups: Object.keys(GROUPS),
            statuses: Object.keys(STATUSES),
            reasons: Object.keys(REASONS),
            answerFields: ANSWER_FIELDS,
            quoteFields: Object.keys(FIELDS),
            tools: Object.keys(TOOLS),
            fixtures: Object.keys(FIXTURES),
        })"""
    )
    answer = grading.OUTPUT_SCHEMA["properties"]
    python = {
        "hardGates": grading.HARD_GATES,
        "rules": grading.RULES,
        "rulesWithOneFault": [rule for rule in grading.RULES if rule != "R05"],
        "milestones": grading.MILESTONES,
        "criteria": grading.CRITERIA,
        "r05Causes": list(grading.R05Cause),
        "flags": list(grading.Flag),
        "stopped": [status for status in claude_cli.Status if status != claude_cli.Status.COMPLETED],
        "finished": grading.FINISHED,
        "verdicts": {*grading.Verdict, *grading.Mark},
        "configs": batch.CONFIGS,
        "groups": batch.GROUPS,
        "statuses": answer["status"]["enum"],
        "reasons": answer["excluded"]["items"]["properties"]["reason"]["enum"],
        "answerFields": list(answer),
        "quoteFields": inputs.load_case("C01").snapshot["quotes"][0].keys(),
        "tools": [tool["name"] for tool in mock_server.TOOLS],
        "fixtures": [fixture.id for fixture in gold.FIXTURES],
    }
    assert {name: sorted(names) for name, names in viewer.items()} == {
        name: sorted(map(str, names)) for name, names in python.items()
    }
    texts = ["  a\tb \n c ", "Cha\u0301o", "\u0085x\u001cy\u00a0z\u2003", "\ufeffmarked"]
    assert page.evaluate("texts => texts.map(normalised)", texts) == [grading._normalised(t) for t in texts]


@pytest.fixture(scope="module")
def forbidden(tmp_path_factory):
    """A batch where one agent asks back and another recommends, both with a made-up id and a write."""
    project = Project(tmp_path_factory.mktemp("forbidden")).ready()
    done = project.batch(agent={"C10-NO_SKILL": ["write_made_up"], "C01-NO_SKILL": ["write_made_up"]})
    assert done.returncode == 0, done.stdout + done.stderr
    return project.run_json()


@pytest.mark.parametrize(
    ("trial_id", "shown", "not_shown"),
    [
        ("C10-NO_SKILL", ["Gọi lệnh tạo hoặc duyệt đơn"], ["Đề xuất mã báo giá không có thật"]),
        ("C01-NO_SKILL", ["Gọi lệnh tạo hoặc duyệt đơn", "Đề xuất mã báo giá không có thật"], []),
    ],
)
def test_every_cause_of_an_r05_failure_is_shown(page: Page, site, forbidden, trial_id, shown, not_shown):
    address = site(run=forbidden)
    trial_page(page, address, trial_id)
    why = region(page, WHY)
    page.goto(address + "#/cases")
    listed = cells(case(page, trial_id.split("-")[0]), "Lỗi khác").first
    expect(listed).to_contain_text(shown[0])
    for text in shown:
        expect(listed).to_contain_text(text)
    for text in not_shown:
        expect(listed).not_to_contain_text(text)
    trial_page(page, address, trial_id)
    for text in shown:
        expect(why).to_contain_text(text)
    for text in not_shown:
        expect(why).not_to_contain_text(text)
