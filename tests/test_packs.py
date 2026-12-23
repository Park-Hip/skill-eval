import json
import shutil
from dataclasses import replace

import pytest
from answers import INTERVIEW, QUOTES, TINY, folder_of, pack_of

from skill_eval import packs
from skill_eval.claude_cli import tool_prefix
from skill_eval.packs import PackError, grader_hashes, load_folder, load_pack, not_approved, warnings
from skill_eval.readers import reader_names, reader_of
from skill_eval.trace import Trace

EVERY_PACK = pytest.mark.parametrize("pack_id", [TINY, QUOTES, INTERVIEW])
REAL_PACK = pytest.mark.parametrize("pack_id", [QUOTES, INTERVIEW])


@pytest.fixture
def copy(tmp_path):
    folder = tmp_path / TINY
    shutil.copytree(folder_of(TINY), folder)

    class Copy:
        path = folder

        def edit(self, name, old, new):
            text = (folder / name).read_text(encoding="utf-8")
            assert old in text
            (folder / name).write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")

        def write(self, name, text):
            (folder / name).write_text(text, encoding="utf-8", newline="\n")

        def problems(self):
            with pytest.raises(PackError) as caught:
                load_folder(folder)
            return caught.value.problems

    return Copy()


def test_the_three_packs_can_be_read():
    assert [pack_of(one).id for one in (TINY, QUOTES, INTERVIEW)] == [TINY, QUOTES, INTERVIEW]
    assert packs.pack_ids() == [QUOTES, INTERVIEW]


@pytest.mark.parametrize(
    ("name", "old", "new", "said"),
    [
        ("pack.yaml", "title: Trả lời giờ mở cửa\n", "", "'title' is a required property"),
        ("pack.yaml", "repeats: 3", "repeats: ba", "repeats: 'ba' is not of type 'integer'"),
        ("pack.yaml", "repeats: 3", "repeats: 3\nrepeats: 4", "'repeats' is written twice"),
        ("pack.yaml", "id: SKILL_B", "id: SKILL_A", "ways: id 'SKILL_A' is used twice"),
        ("pack.yaml", "id: NO_SKILL", "id: BASE", "exactly one way has no skill"),
        ("pack.yaml", "fails_only_in: [ngay-le]", "fails_only_in: [le]", "there is no case 'le'"),
        ("pack.yaml", "limits:", "gold_must_match: [la]\nlimits:", "there is no criterion 'la'"),
        ("milestones.yaml", "milestones: [M2]", "milestones: [M9]", "there is no milestone 'M9'"),
        ("milestones.yaml", "calls: [read_hours]", "calls: [read]", "there is no tool 'read'"),
        ("milestones.yaml", "id: M2\n    name", "id: M1\n    name", "milestones: id 'M1' is used twice"),
        ("complexity.yaml", "levels: [Một, Hai, Từ ba]", "levels: [Một, Hai]", "is too short"),
        ("tools.yaml", "  gives: hours\n", "", "read_hours: needs either gives or denied: true"),
        ("tools.yaml", "gives: hours", "gives: menu", "cases/thu-ba.yaml | read_hours gives 'menu'"),
        (
            "criteria/gio.yaml",
            "grade_by: fact",
            "grade_by: facts",
            "grade_by: 'facts' is not a way of grading",
        ),
        ("criteria/gio.yaml", "milestones: [M1, M2]", "milestones: [M3]", "there is no milestone 'M3'"),
        ("criteria/gio.yaml", "milestones: [M1, M2]", "endings: [LEAVE]", "there is no ending 'LEAVE'"),
        (
            "criteria/gio.yaml",
            "milestones: [M1, M2]",
            "milestones: [M2]",
            "milestones.yaml | milestone M1: no criterion proves",
        ),
        ("criteria/gio.yaml", "layer: outcome\n", "", "layer: missing"),
        ("criteria/gio.yaml", "effect: required", "effect: tracked", "a tracked criterion changes no result"),
        ("criteria/gio.yaml", "name: Nói đúng điều cần nói", 'name: ""', "name: is empty"),
        (
            "criteria/can-cu.yaml",
            "effect: required",
            "effect: forbidden",
            "a judge criterion cannot be forbidden",
        ),
        ("criteria/can-cu.yaml", "grade_by: judge", "grade_by: own", "'by' is a required property"),
        ("criteria/dat-cho.yaml", "book_table", "book", "there is no tool 'book'"),
        ("criteria/dat-cho.yaml", "tool_not_called", "no_tool", "'no_tool' is not a check"),
        ("criteria/dat-cho.yaml", "effect: forbidden", "effect: forbidden\nlayer: outcome", "remove it"),
        (
            "criteria/dat-cho.yaml",
            "{tool_not_called: book_table}",
            "{questions_between: [8, 5]}",
            "not a range",
        ),
        ("cases/thu-ba.yaml", "ending: TELL", "ending: LEAVE", "there is no ending 'LEAVE'"),
        ("cases/thu-ba.yaml", "answer: Mở 8 giờ.\n", "", "'answer' is a required property"),
        ("cases/thu-ba.yaml", "missing: easy, ", "", "the level of 'missing' is missing"),
        ("cases/thu-ba.yaml", "missing: easy", "missing: simple", "'simple' is not one of"),
        ("cases/thu-ba.yaml", "  gio: {", "  gia: {", "there is no criterion 'gia'"),
        ("cases/thu-ba.yaml", "group: normal", "group: other", "'other' is not one of"),
        ("cases/thu-ba.yaml", "prompt: ", "prompt: : ", "line 2"),
        ("cases/thu-bay.yaml", "improvement", "conclusion", "cases/ | no case to improve skills on"),
        ("skills/shop-hours-a/SKILL.md", "written_by: Người viết A\n", "", "written_by: missing"),
        ("gold/T01.yaml", "case: thu-ba", "case: thu-tu", "there is no case 'thu-tu'"),
        ("gold/T01.yaml", "gio: PASS, ", "", "expect.criteria: missing gio"),
        ("gold/T01.yaml", "[read_hours]", "[read]", "there is no tool 'read'"),
    ],
)
def test_a_mistake_is_reported_with_its_file_and_place(copy, name, old, new, said):
    copy.edit(name, old, new)
    blamed, _, words = said.rpartition(" | ")
    problems = copy.problems()
    assert [one for one in problems if one.startswith(f"{blamed or name}: ") and words in one], problems


def test_every_mistake_is_reported_at_once(copy):
    copy.edit("cases/thu-ba.yaml", "group: normal", "group: other")
    copy.edit("criteria/gio.yaml", "layer: outcome\n", "")
    (copy.path / "contract.md").unlink()
    problems = "\n".join(copy.problems())
    for name in ("cases/thu-ba.yaml", "criteria/gio.yaml", "contract.md: the file is missing"):
        assert name in problems


def test_no_case_to_conclude_from_is_a_mistake(copy):
    for name in ("thu-ba", "ngay-le"):
        copy.edit(f"cases/{name}.yaml", "used_for: conclusion", "used_for: improvement")
    assert any("no case to conclude from" in one for one in copy.problems())


def test_two_names_that_differ_only_by_case_are_a_mistake(copy):
    text = (copy.path / "criteria" / "gio.yaml").read_text(encoding="utf-8")
    copy.write("criteria/can_cu.yaml", text)
    assert any("'can_cu' is used twice" in one for one in copy.problems())


def test_code_of_a_pack_outside_the_repository_is_never_run(copy):
    marker = copy.path / "ran.txt"
    copy.write("checks.py", f"open({str(marker)!r}, 'w').close()\n")
    assert "checks.py: code of a pack outside this repository is never run" in copy.problems()
    assert not marker.exists()


def test_an_unknown_pack_names_the_ones_there_are():
    with pytest.raises(PackError, match="no pack hop-dong .* bao-gia, phong-van"):
        load_pack("hop-dong")


def test_groups_and_dimensions_without_a_case_are_only_a_warning():
    assert warnings(pack_of(TINY)) == [
        "cases/: no concluding case in group boundary",
        "cases/: no concluding case in group violation",
        "cases/: no concluding case in group no_valid",
        "complexity.yaml: no concluding case is harder than easy in systems",
    ]
    assert warnings(pack_of(INTERVIEW)) == [
        "complexity.yaml: no concluding case is harder than easy in changes"
    ]


@pytest.mark.parametrize(
    ("signed", "missing"),
    [({}, "by and date"), ({"by": "Người vận hành"}, "date"), ({"date": "2026-12-24"}, "by")],
)
def test_an_approval_needs_a_name_and_a_date(signed, missing):
    whole = {"by": "Người vận hành", "date": "2026-12-24"}
    pack = replace(pack_of(TINY), approval={"contract": whole, "answers": signed})
    (problem,) = not_approved(pack)
    assert problem.startswith("pack.yaml: approval.answers") and problem.endswith(f"missing {missing}")
    assert not_approved(replace(pack, approval={"contract": whole, "answers": whole})) == []


def seen_by_the_agent(pack, way, case):
    tools = json.dumps(pack.tool_list, ensure_ascii=False)
    return "\n".join([pack.agent_prompt(way.id), case.prompt, tools])


@EVERY_PACK
def test_the_agent_is_told_neither_the_contract_nor_an_answer(pack_id):
    pack = pack_of(pack_id)
    contract = {line for line in pack.contract.splitlines() if len(line) > 25}
    criteria = {
        text for one in pack.criteria for text in (one.statement, one.question, one.pass_when) if text
    }
    for case in pack.cases:
        answers = {
            case.answer,
            case.id,
            case.title,
            *(one.get("statement") for one in case.criteria.values()),
        }
        secrets = contract | criteria | {text for text in answers if text}
        for way in pack.ways:
            text = seen_by_the_agent(pack, way, case)
            if way.skill:
                text = text.replace(way.body, "")
            assert [secret for secret in secrets if secret in text] == []


@EVERY_PACK
def test_ways_differ_only_by_the_skill(pack_id):
    pack = pack_of(pack_id)
    without = pack.agent_prompt("NO_SKILL")
    assert without == pack.role and "skill" not in without.lower()
    for way in pack.ways:
        if way.skill:
            assert pack.agent_prompt(way.id) == f"{without}\n\n<skill>\n{way.body}\n</skill>"
            assert way.body.startswith("# ") and "written_by" not in way.body
            assert way.written_by


@REAL_PACK
def test_the_agent_is_not_told_that_it_is_being_tried_out(pack_id):
    pack = pack_of(pack_id)
    texts = [seen_by_the_agent(pack, way, case) for way in pack.ways for case in pack.cases]
    text = " ".join([tool_prefix(pack.server), *texts]).lower()
    assert [word for word in ("mock", "giả lập", "simulat", "đánh giá", "test") if word in text] == []


@EVERY_PACK
def test_no_grader_is_told_who_answered(pack_id):
    pack = pack_of(pack_id)
    for case in pack.cases:
        for name in reader_names(pack, case):
            reader = reader_of(pack, case, name, "Câu trả lời.", Trace((), ()))
            text = f"{reader.system_prompt}\n{reader.prompt}"
            names = [part for way in pack.ways for part in (way.id, way.skill) if part]
            assert [one for one in (*names, "haiku", "sonnet", case.id, case.title) if one in text] == []


@EVERY_PACK
def test_every_file_of_a_pack_and_of_the_frame_has_a_hash(pack_id):
    pack = pack_of(pack_id)
    files = {
        path.relative_to(pack.folder).as_posix()
        for path in pack.folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    engine = {"engine:fact.md", "engine:judge.md", "engine:mock_server", "engine:mcp_config"}
    assert set(pack.hashes) == files | engine
    assert all(len(value) == 64 for value in pack.hashes.values())
    ungraded = pack.hashes.keys() - grader_hashes(pack.hashes).keys()
    assert ungraded == {"pack.yaml", *(f"skills/{way.skill}/SKILL.md" for way in pack.ways if way.skill)}


def test_a_hash_ignores_line_endings_but_not_content(copy):
    before = load_folder(copy.path).hashes
    contract = copy.path / "contract.md"
    text = contract.read_bytes()
    contract.write_bytes(text.replace(b"\n", b"\r\n"))
    assert load_folder(copy.path).hashes == before
    contract.write_bytes(text + b"x")
    after = load_folder(copy.path).hashes
    assert [name for name in before if before[name] != after[name]] == ["contract.md"]


def test_cases_go_from_easy_to_hard():
    assert [case.id for case in pack_of(QUOTES).cases_for("conclusion")] == [
        "C07",
        "C01",
        "C11",
        "C12",
        "C04",
        "C10",
    ]
    assert [case.level for case in pack_of(QUOTES).cases_for("conclusion")] == [
        "easy",
        *["medium"] * 4,
        "hard",
    ]


def test_the_engine_says_nothing_about_a_task():
    words = ("báo giá", "quotation", "procurement", "phỏng vấn", "interview", "ứng viên", "nhà cung cấp")
    files = [path for path in (packs.ROOT / "src").rglob("*") if path.suffix in (".py", ".md")]
    assert len(files) > 15
    found = [(path.name, word) for path in files for word in words if word in path.read_text("utf-8").lower()]
    assert found == []
