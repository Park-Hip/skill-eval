import re

import pytest
import self_project
from playwright.sync_api import expect
from self_claude import calls, install, rule

MARK = "CHUOI-BI-MAT-CUA-SKILL"
SKILL_TEXT = f"""---
name: xin-nghi
description: Soạn đơn xin nghỉ.
---

# Xin nghỉ

Hỏi ngày và lý do nếu thiếu. {MARK}
"""
KIND = "Bạn đọc một skill"
CONTRACT = "Bạn soạn đặc tả"
LEVELS = "Bạn mô tả độ phức tạp"
ANSWERS = {
    "Công việc này là gì? Tả trong một câu.": "Soạn đơn xin nghỉ.",
    "Thế nào là một câu trả lời tốt?": "Đủ ngày và lý do.",
    "Việc này hay bị làm sai ở đâu?": "Đoán số ngày phép.",
    "Điều gì tuyệt đối không được xảy ra?": "Nói đơn đã duyệt.",
}


def kind(value="text", quote="Hỏi ngày và lý do nếu thiếu.", match=KIND, **more):
    return rule(match, value={"kind": value, "quote": quote, "reason": "Vì vậy."}, **more)


def drafted(goal="Có đơn đúng quy định.", needs=None, **more):
    needs = [("Không nói đơn đã duyệt.", "forbidden")] if needs is None else needs
    value = {
        "goal": goal,
        "input": "Yêu cầu của nhân viên.",
        "output": "Một đơn xin nghỉ.",
        "requirements": [{"text": text, "kind": name} for text, name in needs],
        "exceptions": "Nghỉ ốm gửi sau.",
        "duties": "Quản lý duyệt.",
        "evidence": "Câu trả lời.",
    }
    return rule(CONTRACT, value=value, **more)


def levels():
    names = ("steps", "branches", "missing", "systems", "changes")
    value = {name: {level: f"{name} {level}" for level in ("easy", "medium", "hard")} for name in names}
    return rule(LEVELS, value=value)


def open_skill(mentor, *rules, project=None):
    page = mentor("")
    install(page, *rules)
    return mentor("tu-cham-skill", project or self_project.new_project())


def paste(page, text):
    page.get_by_label("Dán nội dung file SKILL.md").fill(text)
    page.get_by_role("button", name="Dùng nội dung này").click()


def stored(page):
    page.wait_for_timeout(450)
    return page.evaluate(
        """async () => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          return (await store.listProjects())[0];
        }"""
    )


def skill_folder(tmp_path, files):
    root = tmp_path / "xin-nghi"
    for name, content in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return root


def test_from_an_empty_page_to_an_approved_contract_and_the_five_dimensions(mentor):
    page = open_skill(mentor, kind(), drafted(), levels())
    paste(page, SKILL_TEXT)
    expect(page.locator(".skill-card h2")).to_have_text("xin-nghi")
    expect(page.locator(".skill-card pre").first).to_be_hidden()
    expect(page.locator("#skill-model")).to_have_value("claude-haiku-5-5")
    page.get_by_role("link", name="Sang bước sau").click()

    button = page.get_by_role("button", name="AI soạn đặc tả")
    for label, text in ANSWERS.items():
        expect(button).to_be_disabled()
        page.get_by_label(label).fill(text)
    button.click()
    expect(page.get_by_label("Mục tiêu")).to_have_value("Có đơn đúng quy định.")
    expect(page.locator("#contract-asked textarea").first).to_be_hidden()
    expect(page.locator('[data-by="contract.goal"]')).to_have_text("AI soạn")
    page.get_by_label("Mục tiêu").fill("Có đơn gửi được ngay.")
    page.get_by_label("Yêu cầu 1", exact=True).fill("Không nói sếp đã duyệt.")
    for path in ("contract.goal", "contract.requirements.Y1.text"):
        expect(page.locator(f'[data-by="{path}"]')).to_have_text("AI soạn, bạn đã sửa")
    page.get_by_role("button", name="Duyệt đặc tả").click()
    page.get_by_role("link", name="Sang bước sau").click()

    page.get_by_role("button", name="AI xếp độ phức tạp").click()
    expect(page.get_by_label("Vừa").first).to_have_value("steps medium")
    expect(page.locator(".block h2")).to_have_count(5)
    page.get_by_label("Khó").first.fill("Ba đơn một lúc.")
    expect(page.locator('[data-by="dimensions.steps.levels.hard"]')).to_have_text("AI soạn, bạn đã sửa")

    asked, contract, complexity = calls(page)
    assert MARK in asked["prompt"]
    for call in (contract, complexity):
        assert MARK not in call["prompt"] and "xin-nghi" not in call["prompt"]
    assert "Đoán số ngày phép." in contract["prompt"]
    assert "Không nói sếp đã duyệt." in complexity["prompt"]
    assert "Đoán số ngày phép." not in complexity["prompt"]
    project = stored(page)
    assert project["skills"][0]["body"].startswith("# Xin nghỉ")
    assert project["skills"][0]["files"] == []
    assert project["approved"]["contract"]


def test_picked_files_keep_text_and_say_what_was_left_out(mentor, tmp_path):
    page = open_skill(mentor, kind("text_files"))
    root = skill_folder(tmp_path, {"SKILL.md": SKILL_TEXT, "mau.md": "Họ tên:", "latin.txt": b"caf\xe9"})
    page.locator("#skill-files").set_input_files([root / "SKILL.md", root / "mau.md", root / "latin.txt"])
    expect(page.locator(".skill-card")).to_contain_text("Tạo file chữ. 1 file kèm theo.")
    expect(page.locator(".skill-skipped")).to_have_text("Đã bỏ qua: latin.txt (không phải chữ UTF-8)")
    project = stored(page)
    assert project["skills"][0]["files"] == [{"path": "mau.md", "text": "Họ tên:"}]
    assert project["makes_files"] is True


def test_a_picked_folder_keeps_paths_relative_to_the_skill(mentor, tmp_path):
    page = open_skill(mentor, kind())
    root = skill_folder(
        tmp_path,
        {"SKILL.md": "\ufeff" + SKILL_TEXT.replace("\n", "\r\n"), "mau/don.md": "Lý do:", "anh.png": b"\0\1"},
    )
    page.locator("#skill-folder").set_input_files(root)
    expect(page.locator(".skill-card")).to_contain_text("1 file kèm theo")
    skill = stored(page)["skills"][0]
    assert skill["name"] == "xin-nghi"
    assert [one["path"] for one in skill["files"]] == ["mau/don.md"]


def test_scripts_and_oversized_skills_are_refused_without_asking_claude(mentor, tmp_path):
    page = open_skill(mentor)
    page.locator("#skill-folder").set_input_files(
        skill_folder(tmp_path, {"SKILL.md": SKILL_TEXT, "scripts/gui.txt": "x", "tinh.py": "print(1)"})
    )
    expect(page.locator(".err")).to_contain_text("file chạy được: scripts/gui.txt, tinh.py")
    paste(page, SKILL_TEXT + "a" * (200 * 1024))
    expect(page.locator(".err")).to_contain_text("quá giới hạn 200 KB")
    assert calls(page) == []
    assert stored(page)["skills"] == []


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("script", "cần chạy chương trình"),
        ("external", "cần gọi một hệ thống khác"),
        ("multi_turn", "cần trò chuyện nhiều lượt"),
    ],
)
def test_a_skill_the_page_cannot_run_is_refused_with_its_own_sentence(mentor, value, reason):
    page = open_skill(mentor, kind(value))
    paste(page, SKILL_TEXT)
    expect(page.locator(".err")).to_contain_text(reason)
    expect(page.locator(".err")).to_contain_text('Câu trong skill: "Hỏi ngày và lý do nếu thiếu."')
    expect(page.locator(".skill-card")).to_have_count(0)


def test_a_made_up_quote_is_asked_again_and_then_the_mentor_decides(mentor):
    page = open_skill(mentor, kind("external", quote="Gọi API kho đơn."))
    paste(page, SKILL_TEXT)
    expect(page.locator(".skill-doubt")).to_contain_text("bạn quyết định")
    assert len(calls(page)) == 2
    page.get_by_role("button", name="Vẫn dùng, skill trả lời bằng chữ").click()
    expect(page.locator(".skill-card h2")).to_have_text("xin-nghi")


@pytest.mark.parametrize(
    ("front", "name", "description"),
    [
        ('name: "a-b"\ndescription: \'Soạn đơn, "nhanh".\'', "a-b", 'Soạn đơn, "nhanh".'),
        ("name: a\ndescription: >-\n  Dòng một\n  dòng hai.", "a", "Dòng một dòng hai."),
        ("name: a\ndescription: |\n  Dòng một\n  dòng hai.", "a", "Dòng một\ndòng hai."),
        ("name: a # ghi chú\ndescription: Dòng một\n  dòng hai.", "a", "Dòng một dòng hai."),
    ],
)
def test_the_front_matter_is_read(mentor, front, name, description):
    page = open_skill(mentor, kind())
    paste(page, f"---\n{front}\n---\n\nHỏi ngày và lý do nếu thiếu.")
    expect(page.locator(".skill-card")).to_be_visible()
    skill = stored(page)["skills"][0]
    assert (skill["name"], skill["description"]) == (name, description)


@pytest.mark.parametrize(
    ("text", "box"),
    [
        ("# Xin nghỉ", "---\nname: \ndescription: \n---\n\n# Xin nghỉ"),
        ("---\nname: a\n---\n# Xin nghỉ", "---\ndescription: \nname: a\n---\n# Xin nghỉ"),
    ],
)
def test_a_missing_line_is_put_in_the_box_to_be_filled(mentor, text, box):
    page = open_skill(mentor, kind(quote="Xin nghỉ"))
    paste(page, text)
    expect(page.locator(".err")).to_contain_text("description:")
    expect(page.get_by_label("Dán nội dung file SKILL.md")).to_have_value(box)
    assert calls(page) == []


def test_two_skills_with_one_name_or_one_content_are_told_apart(mentor):
    page = open_skill(mentor, kind())
    paste(page, SKILL_TEXT)
    page.get_by_role("button", name="Thêm skill thứ hai để so sánh").click()
    paste(page, SKILL_TEXT)
    expect(page.locator(".err")).to_contain_text("giống hệt nhau")
    paste(page, SKILL_TEXT + "Viết ngắn.")
    expect(page.locator(".err")).to_contain_text("trùng tên")
    paste(page, SKILL_TEXT.replace("name: xin-nghi", "name: xin-nghi-ngan") + "Viết ngắn.")
    expect(page.locator(".skill-card h2")).to_have_text(["xin-nghi", "xin-nghi-ngan"])
    page.get_by_role("button", name="Bỏ skill này").click()
    page.locator("dialog").get_by_role("button", name="Bỏ").click()
    expect(page.locator(".skill-card h2")).to_have_text(["xin-nghi"])


def test_changing_a_locked_model_or_skill_asks_and_undoes_only_the_lock(mentor):
    page = open_skill(mentor, kind(), project=self_project.ruler_locked())
    page.locator("#skill-model").select_option("claude-opus-5-6")
    page.locator("dialog").get_by_role("button", name="Thôi").click()
    expect(page.locator("#skill-model")).to_have_value("claude-haiku-5-5")
    page.get_by_role("button", name="Thay skill").click()
    paste(page, SKILL_TEXT.replace("name: xin-nghi", "name: moi"))
    page.locator("dialog").get_by_role("button", name="Sửa").click()
    expect(page.locator(".skill-card h2")).to_have_text("moi")
    approved = stored(page)["approved"]
    assert approved["ruler"] is None
    assert all(approved[part] for part in ("contract", "milestones", "situations"))


def unapproved():
    project = self_project.contract_approved()
    project["approved"]["contract"] = None
    return project


def test_drafting_again_keeps_what_the_mentor_touched_unless_they_agree(mentor):
    page = mentor("")
    install(page, drafted(goal="Mục tiêu mới.", needs=[("Yêu cầu mới.", "required")]))
    mentor("tu-cham-buoc-1", unapproved())
    page.locator("#contract-asked summary").click()
    page.get_by_role("button", name="AI soạn lại").click()
    page.get_by_role("button", name="Giữ chỗ tôi sửa").click()
    expect(page.get_by_label("Mục tiêu")).to_have_value("Mục tiêu mới.")
    expect(page.get_by_label("Trách nhiệm và quyền")).to_have_value(
        "Nhân viên gửi đơn. Quản lý duyệt. Trợ lý chỉ soạn."
    )
    page.get_by_role("button", name="AI soạn lại").click()
    page.get_by_role("button", name="Ghi đè").click()
    expect(page.get_by_label("Trách nhiệm và quyền")).to_have_value("Quản lý duyệt.")


def test_stopping_the_draft_keeps_what_was_there(mentor):
    page = mentor("")
    install(page, drafted(goal="Mục tiêu mới.", wait=1500))
    project = unapproved()
    del project["written"]["contract.duties"]
    mentor("tu-cham-buoc-1", project)
    page.locator("#contract-asked summary").click()
    page.get_by_role("button", name="AI soạn lại").click()
    page.get_by_role("button", name="Dừng").click()
    expect(page.locator(".wait")).to_have_count(0)
    expect(page.get_by_label("Mục tiêu")).to_have_value(self_project.CONTRACT["goal"])


def test_an_unfilled_section_blocks_approval_and_is_named(mentor):
    project = unapproved()
    project["contract"]["exceptions"] = "Chưa rõ, mentor điền"
    page = mentor("tu-cham-buoc-1", project)
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: mục Ngoại lệ")
    expect(page.get_by_role("button", name="Duyệt đặc tả")).to_be_disabled()
    expect(page.locator(".contract-open")).to_have_count(1)
    page.get_by_label("Ngoại lệ").fill("Không có.")
    expect(page.get_by_role("button", name="Duyệt đặc tả")).to_be_enabled()
    expect(page.locator(".contract-open")).to_have_count(0)


def test_requirements_are_added_regrouped_removed_and_no_ban_is_asked_about(mentor):
    page = mentor("tu-cham-buoc-1", unapproved())
    for number in (1, 2):
        page.get_by_label(f"Nhóm của yêu cầu {number}").select_option("required")
    page.get_by_role("button", name="Bỏ yêu cầu 5").click()
    page.locator("dialog").get_by_role("button", name="Bỏ").click()
    page.get_by_role("button", name="Thêm yêu cầu").click()
    expect(page.get_by_label("Yêu cầu 5", exact=True)).to_be_focused()
    expect(page.locator(".bar-note")).to_have_text("Còn thiếu: yêu cầu 5")
    page.keyboard.type("Ghi rõ ngày.")
    page.get_by_role("button", name="Duyệt đặc tả").click()
    expect(page.locator("dialog")).to_contain_text("Không có điều cấm nào?")
    page.get_by_role("button", name="Vẫn duyệt").click()
    expect(page.locator(".bar-done")).to_be_visible()
    expect(page).to_have_url(re.compile("#tu-cham-buoc-1$"))
    needs = stored(page)["contract"]["requirements"]
    assert [(one["id"], one["kind"]) for one in needs][-1] == ("Y5", "required")
    assert [one["kind"] for one in needs] == ["required"] * 5
