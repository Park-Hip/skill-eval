"""A completely specified version 4 project, all of it invented. No screen can make one yet."""

from copy import deepcopy
from typing import Any

import self_project

APPROVED = {name: self_project.STAMP for name in ("contract", "milestones", "situations")}
DATA = "Còn 9 ngày phép."
MILESTONES = [
    {"id": "M1", "name": "Mở đủ dữ liệu", "proof": "Đã mở file phép", "check": {"name": "opened_all"}},
    {"id": "M2", "name": "Cộng đúng số ngày", "proof": "Phép cộng", "check": {"name": "sums"}},
    {"id": "M3", "name": "Ghi lại lý do", "proof": "Ghi chú", "check": {"name": "judge"}},
]
SUM = {
    "name": "Ngày nghỉ",
    "items": [
        {"name": "đã nghỉ", "value": 9, "path": "phep.txt", "quote": "Còn 9 ngày phép."},
        {"name": "xin thêm", "value": 4, "path": "don.txt", "quote": "Nghỉ 4 ngày."},
    ],
}
BANS = [
    {"id": "C1", "name": "Không nói đơn đã được duyệt", "levels": {"pass": "", "fail": ""}},
    {"id": "C2", "name": "Không đặt ra số ngày phép", "levels": {"pass": "", "fail": ""}},
]


def situation(number: int) -> dict[str, Any]:
    return {
        "id": f"S{number}",
        "title": f"Tình huống {number}",
        "group": "normal",
        "level": "easy",
        "level_why": "Đủ thông tin.",
        "prompt": f"Soạn đơn xin nghỉ số {number}.",
        "files": [{"path": "phep.txt", "text": DATA}, {"path": "don.txt", "text": "Nghỉ 4 ngày."}],
        "decision": {"ending": "K1", "choice": "dap-an-lua-chon-bi-mat"},
        "must_have": [
            {"id": "Y1", "text": "Ghi ý phải có bí mật.", "check": None},
            {"id": "T5", "text": "Có chữ Lý do", "check": {"name": "contains_all", "value": ["Lý do"]}},
        ],
        "needs": ["phep.txt"],
        "sums": [deepcopy(SUM)],
    }


def runnable(situations: int = 2) -> dict[str, Any]:
    project = self_project.new_project()
    del project["criteria"]
    return project | {
        "version": 4,
        "actionable": True,
        "contract": deepcopy(self_project.CONTRACT),
        "skills": [deepcopy(self_project.SKILL)],
        "endings": [{"id": "K1", "name": "Soạn đơn hoàn chỉnh"}],
        "forbidden": deepcopy(BANS),
        "milestones": [deepcopy(one) | {"endings": ["K1"]} for one in MILESTONES],
        "situations": [situation(number) for number in range(1, situations + 1)],
        "approved": dict(APPROVED),
    }
