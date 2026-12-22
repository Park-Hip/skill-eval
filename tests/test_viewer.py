"""The viewer, opened in a real browser on sample data. Expectations are written by hand from the spec."""

import itertools
import json
import re

import preview
import pytest
from playwright.sync_api import Page, expect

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
        "Việc bắt buộc": ("10/13 76,9%", "13/13 100%"),
    }
    for name, (without, with_skill) in expected.items():
        cells = row(metrics, name).get_by_role("cell")
        expect(cells).to_have_text([without, with_skill], use_inner_text=True)
    expect(page.get_by_text("+75 điểm phần trăm")).to_be_visible()

    facts = page.get_by_role("region", name="Lần chạy này")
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
    expect(page.get_by_role("region", name="Lần chạy này")).to_contain_text("3 chưa chạy")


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
    for name in ("M1", "M2", "M3", "M4", "J1", "J2"):
        expect(cells(c01, name)).to_contain_text(["PASS", "PASS"])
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
    expect(case(page, "C04")).to_contain_text("Đã chạy 2 lần")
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
@pytest.mark.parametrize("address", ["#/", "#/cases", "#/trial/C01-NO_SKILL"])
def test_no_screen_scrolls_sideways_on_a_phone(page: Page, site, address):
    run = sample("run.json")
    run["cases"][0]["title"] = "x" * 200
    for data in (sample("run.json"), run):
        page.goto(site(run=data) + address)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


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
