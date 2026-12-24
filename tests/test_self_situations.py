import self_project
from playwright.sync_api import expect
from self_claude import calls, install, rule

PLACE = "tu-cham-buoc-3"
GROUPS = ("normal", "boundary", "violation", "missing", "no_valid")
LEVELS = ("easy", "medium", "hard")
FIRST = "  Mình nghỉ mai nhé,\n\tsếp   chưa biết.  \n"
FIRST_DATA = "Còn 3 ngày phép.\n\n- Lịch nhóm: trống "
SECOND = 'Cho mình đơn <b>"nghỉ"</b> & về sớm'
THIRD = "Đổi lịch nghỉ giúp mình."


def item(number=0, group="normal", ending="K1", request=0, **changes):
    return {
        "request": request,
        "title": f"Tên {number or request}",
        "prompt": "" if request else f"Câu hỏi {number}",
        "data": "" if request else f"Dữ liệu {number}",
        "ending": ending,
        "answer": f"Đáp án {number or request}",
        "because": "Đặc tả đòi hỏi vậy.",
        "group": group,
        "level": LEVELS[(number or request) % 3],
        "level_why": "Phải xét thêm một điều kiện.",
    } | changes


def reply(*items):
    return {"situations": list(items)}


def two_reals_reply():
    return reply(
        item(request=1),
        item(request=2),
        *[item(n, GROUPS[n % 5]) for n in range(1, 8)],
    )


def ready():
    project = self_project.milestones_approved()
    project["skills"][0] |= {
        "name": "ten-skill-bi-mat",
        "description": "MO-TA-BI-MAT",
        "body": "THAN-SKILL-BI-MAT",
        "files": [{"path": "TEP-BI-MAT.md", "text": "NOI-DUNG-BI-MAT"}],
    }
    return project


def sample():
    project = self_project.situations_approved()
    project["approved"]["situations"] = None
    return project


def stored(page):
    page.wait_for_timeout(450)
    return page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          return (await store.listProjects())[0];
        }"""
    )


def opened(mentor, project, *rules):
    page = mentor()
    install(page, *rules)
    return mentor(PLACE, project)


def box(page, number, name):
    return page.locator(f"#situations-request-{number}-{name}")


def card(page, one):
    return page.locator(f"#situations-{one}")


def unfold(page, one):
    page.locator(f"#situations-{one}-head").click()


def draft_button(page):
    return page.locator('[data-act="draft"]')


def approve(page):
    return page.get_by_role("button", name="Duyệt tình huống")


def fill_two(page):
    box(page, 0, "prompt").fill(FIRST)
    box(page, 0, "data").fill(FIRST_DATA)
    box(page, 1, "prompt").fill(SECOND)


def test_two_real_requests_become_six_approved_situations(mentor):
    page = opened(mentor, ready(), rule(value=two_reals_reply()))
    expect(draft_button(page)).to_be_disabled()
    fill_two(page)
    page.reload()
    expect(box(page, 0, "prompt")).to_have_value(FIRST)
    draft_button(page).click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    expect(page.locator(".situations-real")).to_have_count(2)
    expect(page.locator("#situations-requests")).not_to_have_attribute("open", "")
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: mở xem thêm 6 tình huống")
    expect(approve(page)).to_be_disabled()

    project = stored(page)
    situations = project["situations"]
    assert [one["id"] for one in situations] == [f"S{n}" for n in range(1, 7)]
    assert {one["group"] for one in situations} == set(GROUPS)
    reals = [one for one in situations if project["written"][f"situations.{one['id']}.prompt"] == "mentor"]
    assert [(one["prompt"], one["data"]) for one in reals] == [(FIRST, FIRST_DATA), (SECOND, "")]
    assert all(project["written"][f"situations.{one['id']}.answer"] == "ai" for one in situations)
    assert situations[0]["because"] == "Đặc tả đòi hỏi vậy."
    assert {one["level"] for one in situations} == set(LEVELS)
    assert situations[0]["level_why"] == "Phải xét thêm một điều kiện."
    assert len(calls(page)) == 1

    for number in range(1, 6):
        unfold(page, f"S{number}")
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: mở xem thêm 1 tình huống")
    page.reload()
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: mở xem thêm 1 tình huống")
    unfold(page, "S6")
    approve(page).click()
    expect(page.locator(".bar-done")).to_contain_text("Đã duyệt ngày")
    project = stored(page)
    assert project["approved"]["situations"]
    assert sorted(project["seen"]) == [f"S{n}" for n in range(1, 7)]


def test_three_real_requests_are_all_kept_among_the_six(mentor):
    answer = reply(
        item(request=1),
        item(request=2),
        item(request=3, group="boundary"),
        *[item(n, GROUPS[n % 5]) for n in range(1, 7)],
    )
    page = opened(mentor, ready(), rule(value=answer))
    fill_two(page)
    page.get_by_role("button", name="Thêm yêu cầu thứ ba").click()
    box(page, 2, "prompt").fill(THIRD)
    draft_button(page).click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    project = stored(page)
    reals = [
        one["prompt"]
        for one in project["situations"]
        if project["written"][f"situations.{one['id']}.prompt"] == "mentor"
    ]
    assert reals == [FIRST, SECOND, THIRD]
    assert {one["group"] for one in project["situations"]} == set(GROUPS)


def test_the_skill_never_reaches_the_prompt(mentor):
    again = reply(item(1, request=1, title="Soạn lại"))
    page = opened(mentor, ready(), rule(value=two_reals_reply(), times=1), rule(value=again))
    fill_two(page)
    draft_button(page).click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    unfold(page, "S1")
    card(page, "S1").get_by_role("button", name="Soạn lại tình huống này").click()
    expect(card(page, "S1").locator("summary b")).to_have_text("Soạn lại")
    asked = calls(page)
    assert len(asked) == 2
    for call in asked:
        assert "BI-MAT" not in call["prompt"].upper()
        assert "không đoán trợ lý sẽ làm tốt hay kém" in call["prompt"]
        assert "Không nói đơn đã được duyệt." in call["prompt"]
        assert "Soạn đơn hoàn chỉnh" in call["prompt"]


def test_a_bad_answer_is_asked_again_only_for_what_is_missing(mentor):
    bad = reply(
        item(request=1),
        item(request=2, ending="K9"),
        item(1),
        item(5, ending="K9"),
        item(6, prompt=SECOND),
        item(7, prompt="Câu hỏi 1", data="Dữ liệu 1"),
    )
    good = reply(item(request=2, group="missing"), *[item(n, "violation") for n in (11, 12, 13)])
    page = opened(mentor, ready(), rule(value=bad, times=1), rule(value=good))
    fill_two(page)
    draft_button(page).click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    first, second = [call["prompt"] for call in calls(page)]
    assert "đúng 4 tình huống mới" in first
    assert "đúng 3 tình huống mới" in second
    assert '"request": 2' in second
    assert '"request": 1' not in second
    assert "`violation`" in second and "`normal` (Thông thường)," not in second.split("## Mỗi tình huống")[0]
    project = stored(page)
    assert len({one["prompt"] for one in project["situations"]}) == 6


def test_an_answer_still_short_after_the_second_try_saves_nothing(mentor):
    page = opened(mentor, ready(), rule(value=reply(item(1), item(2))))
    fill_two(page)
    draft_button(page).click()
    expect(page.locator(".err")).to_contain_text("Bấm soạn lại nhé")
    assert len(calls(page)) == 2
    assert stored(page)["situations"] == []
    expect(box(page, 1, "prompt")).to_have_value(SECOND)


def test_redrafting_one_keeps_the_others_and_asks_to_read_it_again(mentor):
    again = reply(item(20, "missing", title="Bản mới", level="medium"))
    page = opened(mentor, sample(), rule(value=again))
    before = stored(page)["situations"]
    unfold(page, "S3")
    card(page, "S3").get_by_label("Đáp án").fill("Tôi sửa đáp án.")
    card(page, "S3").get_by_role("button", name="Soạn lại tình huống này").click()
    page.locator("dialog").get_by_role("button", name="Thôi").click()
    assert calls(page) == []
    card(page, "S3").get_by_role("button", name="Soạn lại tình huống này").click()
    page.locator("dialog").get_by_role("button", name="Soạn lại").click()
    expect(card(page, "S3").locator("summary b")).to_have_text("Bản mới")
    expect(card(page, "S3")).not_to_have_attribute("open", "")
    expect(card(page, "S3").locator(".situations-state")).to_have_text("Chưa mở")
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: mở xem thêm 1 tình huống")
    after = stored(page)
    assert [one for one in after["situations"] if one["id"] != "S3"] == [
        one for one in before if one["id"] != "S3"
    ]
    assert after["situations"][2]["answer"] == "Đáp án 20"
    assert after["written"]["situations.S3.answer"] == "ai"


def test_a_lost_ending_or_answer_blocks_approval_and_names_the_situation(mentor):
    project = sample()
    project["situations"][2]["ending"] = "K9"
    project["situations"][0]["answer"] = " "
    page = opened(mentor, project)
    expect(approve(page)).to_be_disabled()
    expect(page.locator(".bar-note")).to_have_text(
        'Còn thiếu: đáp án của tình huống "Nghỉ bốn ngày có bàn giao", '
        'cách kết thúc đúng của tình huống "Thiếu lý do"'
    )
    expect(page.locator(".situations-broken")).to_have_count(2)
    unfold(page, "S3")
    card(page, "S3").get_by_label("Cách kết thúc đúng").select_option("K2")
    unfold(page, "S1")
    card(page, "S1").get_by_label("Đáp án").fill("Đơn bốn ngày.")
    expect(approve(page)).to_be_enabled()


def test_missing_groups_are_named_and_do_not_block(mentor):
    page = opened(mentor, sample())
    expect(page.locator(".flag").filter(has_text="Chưa có tình huống thuộc nhóm")).to_have_count(0)
    unfold(page, "S5")
    card(page, "S5").get_by_label("Nhóm", exact=True).select_option("normal")
    expect(page.locator(".flag").filter(has_text="Chưa có tình huống thuộc nhóm")).to_contain_text(
        "thuộc nhóm: không có lựa chọn hợp lệ."
    )
    expect(approve(page)).to_be_enabled()


def test_the_level_and_its_reason_can_change(mentor):
    project = sample()
    project["written"]["situations.S1.title"] = "ai"
    page = opened(mentor, project)
    expect(card(page, "S1").locator(".situations-tags")).to_contain_text("Mức dễ")
    unfold(page, "S1")
    card(page, "S1").get_by_label("Mức khó").select_option("hard")
    expect(card(page, "S1").locator(".situations-tags")).to_contain_text("Mức khó")
    card(page, "S1").get_by_label("Vì sao ở mức này").fill("Hai quy định trái nhau.")
    after = stored(page)
    assert after["situations"][0]["level"] == "hard"
    assert after["situations"][0]["level_why"] == "Hai quy định trái nhau."
    assert after["written"]["situations.S1.title"] == "ai_edited"


def test_a_set_without_a_hard_situation_says_so_and_a_redraft_fills_the_gap(mentor):
    project = sample()
    project["situations"][4]["level"] = "medium"
    page = opened(mentor, project, rule(value=reply(item(20, "missing", title="Bản khó", level="hard"))))
    flag = page.locator(".flag").filter(has_text="Chưa có tình huống mức")
    expect(flag).to_contain_text("mức khó.")
    expect(approve(page)).to_be_enabled()
    unfold(page, "S3")
    card(page, "S3").get_by_role("button", name="Soạn lại tình huống này").click()
    expect(card(page, "S3").locator("summary b")).to_have_text("Bản khó")
    expect(card(page, "S3").locator(".situations-tags")).to_contain_text("Mức khó")
    expect(flag).to_have_count(0)
    [asked] = calls(page)
    assert "thuộc nhóm `missing` (Thiếu hoặc mâu thuẫn thông tin) và ở mức `hard` (Khó)" in asked["prompt"]


def all_easy():
    easy = [item(n, GROUPS[n % 5], level="easy") for n in range(1, 5)]
    return reply(item(request=1, level="easy"), item(request=2, level="easy"), *easy)


def test_a_draft_that_is_all_easy_is_asked_once_more_for_the_other_levels(mentor):
    more = reply(item(11, level="medium"), item(12, level="hard"))
    page = opened(mentor, ready(), rule(value=all_easy(), times=1), rule(value=more))
    fill_two(page)
    draft_button(page).click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    first, second = [call["prompt"] for call in calls(page)]
    assert "`easy` (Dễ), `medium` (Vừa), `hard` (Khó)." in first
    assert "đúng 2 tình huống mới" in second
    assert "Các mức khó còn thiếu: `medium` (Vừa), `hard` (Khó)." in second
    assert {one["level"] for one in stored(page)["situations"]} == set(LEVELS)
    expect(page.locator(".flag")).not_to_contain_text("tình huống mức")


def test_a_draft_is_kept_when_asking_for_the_other_levels_fails(mentor):
    page = opened(mentor, ready(), rule(value=all_easy(), times=1), rule(error="rate_limited"))
    fill_two(page)
    draft_button(page).click()
    expect(page.locator("[data-situation]")).to_have_count(6)
    expect(page.locator(".err")).to_have_count(0)
    expect(page.locator(".flag").filter(has_text="Chưa có tình huống mức")).to_contain_text("mức vừa, khó.")


def test_data_over_the_limit_is_refused_and_not_cut(mentor):
    page = opened(mentor, ready())
    fill_two(page)
    box(page, 0, "data").fill("a" * 30001)
    expect(page.locator("#situations-long-0")).to_contain_text("30.001 ký tự, tối đa 30.000")
    expect(draft_button(page)).to_be_disabled()
    expect(box(page, 0, "data")).to_have_value("a" * 30001)
    box(page, 0, "data").fill("a" * 30000)
    expect(page.locator("#situations-long-0")).to_be_hidden()
    expect(draft_button(page)).to_be_enabled()

    page = mentor(PLACE, sample())
    unfold(page, "S1")
    card(page, "S1").get_by_label("Dữ liệu đi kèm").fill("b" * 30002)
    expect(card(page, "S1").locator(".situations-long")).to_contain_text("30.002 ký tự")
    expect(page.locator(".bar-note")).to_have_text(
        'Còn thiếu: dữ liệu ngắn hơn cho tình huống "Nghỉ bốn ngày có bàn giao"'
    )
    assert len(stored(page)["situations"][0]["data"]) == 30002
