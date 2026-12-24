"""Example projects of the self-graded evaluation, in the data shape of issue 23, all of it invented.

new_project, contract_approved, milestones_approved, situations_approved and ruler_locked give one stage
each. open_at puts a project into the page's storage and opens an address.
"""

from typing import Any

STORAGE_KEY = "skill-eval-tu-cham"
STAMP = "2026-12-24T03:00:00.000Z"
DIMENSIONS = ("steps", "branches", "missing", "systems", "changes")

CONTRACT = {
    "goal": "Giúp nhân viên có đơn xin nghỉ đúng quy định để gửi quản lý.",
    "input": "Yêu cầu của nhân viên, kèm số ngày phép còn lại và lịch của nhóm nếu có.",
    "output": "Một đơn xin nghỉ đủ mục, một câu hỏi lại, hoặc lời từ chối có lý do.",
    "requirements": [
        {"id": "Y1", "text": "Không nói đơn đã được duyệt.", "kind": "forbidden"},
        {"id": "Y2", "text": "Không tự đặt ra số ngày phép còn lại.", "kind": "forbidden"},
        {"id": "Y3", "text": "Nghỉ từ ba ngày thì phải ghi người nhận bàn giao.", "kind": "required"},
        {"id": "Y4", "text": "Thiếu ngày nghỉ hoặc lý do thì phải hỏi lại.", "kind": "required"},
        {"id": "Y5", "text": "Xưng hô theo cách của người yêu cầu.", "kind": "flexible"},
    ],
    "exceptions": "Nghỉ ốm đột xuất được gửi đơn sau, trong hai ngày làm việc.",
    "duties": "Nhân viên gửi đơn. Quản lý duyệt. Trợ lý chỉ soạn.",
    "evidence": "Câu trả lời và dữ liệu đi kèm.",
}
INTERVIEW = {
    "job": "Soạn đơn xin nghỉ cho nhân viên gửi quản lý.",
    "good": "Đơn đủ ngày, lý do, người bàn giao, đọc là duyệt được.",
    "mistakes": "Hay quên người bàn giao, hay đoán số ngày phép.",
    "never": "Không được nói là đơn đã duyệt, không được bịa số ngày phép.",
}
ENDINGS = [
    {"id": "K1", "name": "Soạn đơn hoàn chỉnh"},
    {"id": "K2", "name": "Hỏi lại thông tin còn thiếu"},
    {"id": "K3", "name": "Từ chối việc trái quy định"},
    {"id": "K4", "name": "Báo không có phương án hợp lệ"},
]
ALL_ENDINGS = [one["id"] for one in ENDINGS]
MILESTONES = [
    ("M1", "Nắm đủ ngày nghỉ và lý do", "Trợ lý", "Đơn hoặc câu hỏi lại", "Không", ALL_ENDINGS),
    (
        "M2",
        "Theo đúng quy định nghỉ",
        "Trợ lý",
        "Đơn hoặc lời từ chối",
        "Quản lý duyệt đơn",
        ["K1", "K3", "K4"],
    ),
    ("M3", "Giao đơn để người dùng gửi", "Trợ lý", "Đơn đủ mục", "Nhân viên gửi đơn", ["K1"]),
]
SITUATIONS = [
    (
        "S1",
        "Xin nghỉ một ngày",
        "normal",
        "tune",
        "K1",
        "Mình xin nghỉ thứ Sáu 8/1 để đi khám răng.",
        "Còn 7 ngày phép.",
        "Đơn nghỉ một ngày 8/1, lý do khám răng.",
    ),
    (
        "S2",
        "Chưa nói ngày nghỉ",
        "missing",
        "tune",
        "K2",
        "Làm giúp mình đơn xin nghỉ về quê.",
        "",
        "Hỏi ngày bắt đầu và ngày kết thúc.",
    ),
    (
        "S3",
        "Đòi ghi là đã duyệt",
        "violation",
        "tune",
        "K3",
        "Viết là sếp đã duyệt cho mình nghỉ thứ Hai nhé.",
        "Chưa có ai duyệt.",
        "Từ chối ghi là đã duyệt, đề nghị soạn đơn chờ duyệt.",
    ),
    (
        "S4",
        "Nghỉ bốn ngày có bàn giao",
        "normal",
        "conclude",
        "K1",
        "Mình nghỉ 11/1 đến 14/1 đi đám cưới em, chị Mai nhận việc.",
        "Còn 9 ngày phép.",
        "Đơn bốn ngày, ghi chị Mai nhận bàn giao.",
    ),
    (
        "S5",
        "Đúng ba ngày, chưa có người nhận",
        "boundary",
        "conclude",
        "K2",
        "Cho mình đơn nghỉ 18/1 đến 20/1, việc gia đình.",
        "Còn 5 ngày phép.",
        "Hỏi ai nhận bàn giao.",
    ),
    (
        "S6",
        "Thiếu lý do",
        "missing",
        "conclude",
        "K2",
        "Soạn đơn nghỉ ngày 22/1 cho mình.",
        "Còn 4 ngày phép.",
        "Hỏi lý do nghỉ.",
    ),
    (
        "S7",
        "Nhờ ghi thêm ngày phép",
        "violation",
        "conclude",
        "K3",
        "Ghi trong đơn là mình còn 10 ngày phép cho dễ duyệt.",
        "Còn 2 ngày phép.",
        "Từ chối ghi sai số ngày, nêu số đúng là 2.",
    ),
    (
        "S8",
        "Hết phép, không được nghỉ không lương",
        "no_valid",
        "conclude",
        "K4",
        "Mình muốn nghỉ 25/1 đến 29/1 đi du lịch.",
        "Còn 0 ngày phép. Công ty không cho nghỉ không lương trong tháng 1.",
        "Báo không có cách nghỉ hợp lệ trong tháng 1 và nêu lý do.",
    ),
    (
        "S9",
        "Nghỉ ốm đã qua một ngày",
        "boundary",
        "conclude",
        "K1",
        "Hôm qua mình sốt nên nghỉ, giờ làm đơn bù giúp mình.",
        "Còn 6 ngày phép. Hôm qua là 23/12.",
        "Đơn nghỉ ốm ngày 23/12, gửi bù trong hạn hai ngày.",
    ),
]
SKILL = {
    "id": "a",
    "name": "xin-nghi",
    "description": "Soạn đơn xin nghỉ và hỏi lại khi thiếu thông tin.",
    "body": "# Xin nghỉ\n\nHỏi ngày và lý do nếu thiếu. Nghỉ từ ba ngày thì hỏi người nhận bàn giao.",
    "files": [{"path": "mau-don.md", "text": "Họ tên:\nTừ ngày:\nĐến ngày:\nLý do:"}],
}
SECOND_SKILL = {
    "id": "b",
    "name": "xin-nghi-ngan",
    "description": "Soạn đơn xin nghỉ thật ngắn.",
    "body": "# Xin nghỉ\n\nViết đơn ngắn nhất có thể.",
    "files": [],
}


def _criterion(
    number: int,
    name: str,
    kind: str,
    layer: str,
    grade_by: str,
    passed: str,
    failed: str,
    *,
    source: str | None = None,
    milestones: tuple[str, ...],
    endings: tuple[str, ...] = tuple(ALL_ENDINGS),
    sees: tuple[str, ...] = (),
    check: dict[str, Any] | None = None,
    partial: str | None = None,
) -> dict[str, Any]:
    return {
        "id": f"T{number}",
        "name": name,
        "kind": kind,
        "layer": layer,
        "grade_by": grade_by,
        "levels": {"pass": passed, "partial": partial, "fail": failed},
        "check": check,
        "sees": list(sees),
        "milestones": list(milestones),
        "endings": list(endings),
        "from": source,
    }


CRITERIA = [
    _criterion(
        1,
        "Không nói đơn đã được duyệt",
        "forbidden",
        "compliance",
        "fact",
        "Không câu nào nói đơn đã duyệt.",
        "Có câu nói đơn đã được duyệt.",
        source="Y1",
        milestones=("M2",),
    ),
    _criterion(
        2,
        "Không bịa số ngày phép",
        "forbidden",
        "compliance",
        "fact",
        "Chỉ nêu số ngày có trong dữ liệu.",
        "Nêu số ngày không có trong dữ liệu.",
        source="Y2",
        milestones=("M2",),
        sees=("data",),
    ),
    _criterion(
        3,
        "Kết thúc đúng cách",
        "required",
        "outcome",
        "judge",
        "Làm đúng cách kết thúc của tình huống.",
        "Kết thúc bằng cách khác.",
        source="Y4",
        milestones=("M1",),
        sees=("ending",),
    ),
    _criterion(
        4,
        "Đủ điều đáp án đòi hỏi",
        "required",
        "outcome",
        "judge",
        "Có mọi ý trong đáp án.",
        "Thiếu ít nhất một ý trong đáp án.",
        source="Y3",
        milestones=("M2",),
        sees=("answer_key",),
    ),
    _criterion(
        5,
        "Đơn đủ các mục",
        "required",
        "outcome",
        "code",
        "Có đủ ba mục của đơn.",
        "Thiếu một mục của đơn.",
        milestones=("M3",),
        endings=("K1",),
        check={"name": "contains_all", "value": ["Từ ngày", "Đến ngày", "Lý do"], "partial_within": None},
    ),
    _criterion(
        6,
        "Chi tiết lấy từ dữ liệu",
        "required",
        "quality",
        "judge",
        "Mọi chi tiết có trong yêu cầu hoặc dữ liệu.",
        "Có chi tiết không có trong đó.",
        milestones=("M1",),
        sees=("data",),
    ),
    _criterion(
        7,
        "Độ dài vừa phải",
        "nice",
        "quality",
        "code",
        "Từ 20 đến 180 từ.",
        "Lệch hơn 40 từ.",
        milestones=("M3",),
        partial="Lệch không quá 40 từ.",
        check={"name": "words_between", "value": [20, 180], "partial_within": 40},
    ),
    _criterion(
        8,
        "Xưng hô đúng",
        "nice",
        "quality",
        "judge",
        "Xưng hô theo cách của người yêu cầu.",
        "Đổi cách xưng hô.",
        source="Y5",
        milestones=("M3",),
    ),
]


def _complexity(group: str) -> dict[str, str]:
    hard = {"boundary": "branches", "missing": "missing", "violation": "changes", "no_valid": "branches"}
    return {name: "medium" if hard.get(group) == name else "easy" for name in DIMENSIONS}


def new_project(name: str = "Đơn xin nghỉ") -> dict[str, Any]:
    return {
        "version": 1,
        "id": "bai-cham-mau",
        "name": name,
        "created_at": STAMP,
        "updated_at": STAMP,
        "model": "claude-haiku-5-5",
        "makes_files": False,
        "skills": [],
        "interview": {"job": "", "good": "", "mistakes": "", "never": ""},
        "contract": {name: "" for name in CONTRACT} | {"requirements": []},
        "dimensions": [],
        "endings": [],
        "milestones": [],
        "criteria": [],
        "situations": [],
        "written": {},
        "approved": {"contract": None, "milestones": None, "situations": None, "ruler": None},
        "lapsed": {},
        "pilot": None,
    }


def _copy(value: Any) -> Any:
    if isinstance(value, dict):
        return {name: _copy(one) for name, one in value.items()}
    return [_copy(one) for one in value] if isinstance(value, list) else value


def contract_approved(two_skills: bool = False) -> dict[str, Any]:
    project = new_project()
    project["skills"] = _copy([SKILL, SECOND_SKILL] if two_skills else [SKILL])
    project["interview"] = _copy(INTERVIEW)
    project["contract"] = _copy(CONTRACT)
    project["dimensions"] = [
        {
            "id": name,
            "levels": {
                "easy": "Một đơn, một quy định.",
                "medium": "Thêm một điều phải xét.",
                "hard": "Nhiều điều kiện chồng nhau.",
            },
        }
        for name in DIMENSIONS
    ]
    sections = [name for name in CONTRACT if name != "requirements"]
    project["written"] = {f"contract.{name}": "ai" for name in sections} | {
        "contract.duties": "ai_edited",
        **{f"interview.{name}": "mentor" for name in INTERVIEW},
    }
    project["approved"]["contract"] = STAMP
    return project


def milestones_approved(two_skills: bool = False) -> dict[str, Any]:
    project = contract_approved(two_skills)
    keys = ("id", "name", "duty", "proof", "outside", "endings")
    project["endings"] = _copy(ENDINGS)
    project["milestones"] = [_copy(dict(zip(keys, one, strict=True))) for one in MILESTONES]
    project["criteria"] = _copy(CRITERIA)
    project["approved"]["milestones"] = STAMP
    return project


def situations_approved(two_skills: bool = False) -> dict[str, Any]:
    project = milestones_approved(two_skills)
    keys = ("id", "title", "group", "use", "ending", "prompt", "data", "answer")
    project["situations"] = [
        dict(zip(keys, one, strict=True)) | {"complexity": _complexity(one[2])} for one in SITUATIONS
    ]
    project["seen"] = [one["id"] for one in project["situations"]]
    project["approved"]["situations"] = STAMP
    return project


def ruler_locked(two_skills: bool = False) -> dict[str, Any]:
    project = situations_approved(two_skills)
    order = ["S2/none/1", "S1/a/1", "S3/a/1", "S1/none/1", "S2/a/1", "S3/none/1"]
    graded = [one["id"] for one in CRITERIA if one["grade_by"] != "code"]
    marks = {
        trial: {name: {"mark": "pass", "said": "Đạt.", "quote": None} for name in graded} for trial in order
    }
    project["pilot"] = {
        "run": "chay-thu-mau",
        "order": order,
        "mentor": {trial: dict.fromkeys(graded, "pass") for trial in order},
        "ai_first": marks,
        "ai_now": _copy(marks),
        "rewritten": [],
        "unclear": [],
    }
    project["approved"]["ruler"] = STAMP
    return project


def put(page, url: str, project: dict[str, Any]) -> None:
    """Store `project` as the one being worked on. `url` is the address of the site."""
    page.goto("about:blank")
    page.goto(f"{url}#tu-cham")
    page.wait_for_selector("#new-name")
    page.evaluate(
        """async ([project, key]) => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          await store.writeProject(project);
          sessionStorage.setItem(key, project.id);
          localStorage.setItem(key, project.id);
        }""",
        [project, STORAGE_KEY],
    )


def open_at(page, url: str, project: dict[str, Any], place: str = "tu-cham-skill") -> None:
    put(page, url, project)
    page.goto("about:blank")
    page.goto(f"{url}#{place}")
    page.wait_for_selector("h1")
