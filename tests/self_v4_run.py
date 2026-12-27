"""An invented run of the version 4 scoring, with a trace in every trial."""

import copy
from typing import Any

import self_project

RUN = "lan-chay-v4"
QUESTIONS = ("goal", "complete", "factual", "actionable")
BAN = "T1"
CHOICES = {"S1": "Đơn bốn ngày có chị Mai nhận việc", "S2": None, "S3": None}


def frozen(two_skills: bool = True, situations: tuple[str, ...] = ("S1", "S2", "S3")) -> dict[str, Any]:
    project = self_project.situations_approved(two_skills)
    criteria = [one for one in project.pop("criteria") if one["kind"] == "forbidden"]
    checks = {"M1": "opened_all", "M2": "judge", "M3": "judge"}
    return project | {
        "version": 4,
        "actionable": True,
        "forbidden": [
            {"id": one["id"], "name": one["name"], "from": one["from"], "levels": one["levels"]}
            for one in criteria
        ],
        "milestones": [one | {"check": checks[one["id"]]} for one in project["milestones"]],
        "situations": [
            {name: one[name] for name in ("id", "title", "group", "level", "level_why", "prompt")}
            | {
                "files": [
                    {"path": "ngay-phep.txt", "text": one["data"]},
                    {"path": "quy-dinh.txt", "text": "Nghỉ từ ba ngày thì phải ghi người nhận bàn giao."},
                ],
                "decision": {"ending": one["ending"], "choice": CHOICES[one["id"]]},
                "must_have": [{"id": "H1", "text": one["answer"], "check": None}],
                "needs": ["ngay-phep.txt", "quy-dinh.txt"],
            }
            for one in project["situations"]
            if one["id"] in situations
        ],
    }


def step(tool: str, given: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    return {"tool": tool, "input": given, "output": output, "ms": 1}


def traced(*steps: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"n": number, **one} for number, one in enumerate(steps, 1)]


FILES = (
    step("open_file", {"path": "ngay-phep.txt"}, {"content": "Còn 9 ngày phép."}),
    step("open_file", {"path": "quy-dinh.txt"}, {"content": "Nghỉ từ ba ngày thì phải ghi người nhận."}),
)
FULL = traced(
    step("open_skill", {}, {"content": "# Xin nghỉ", "files": ["mau-don.md"]}),
    step("read_skill_file", {"path": "mau-don.md"}, {"content": "Họ tên:"}),
    step("open_file", {"path": "phep.txt"}, {"error": "Không có tệp này.", "files": ["ngay-phep.txt"]}),
    *FILES,
    step(
        "add_up",
        {
            "label": "số ngày nghỉ",
            "items": [{"name": "tuần này", "value": 1.5}, {"name": "tuần sau", "value": 2500}],
        },
        {"total": 2501.5},
    ),
    step("note", {"item": "Bàn giao", "status": "đủ", "reason": "Chị Mai nhận việc."}, {"saved": True}),
)
ANSWER = "Đơn xin nghỉ của bạn từ 11/1 đến 14/1.\n\n**Bước tiếp theo:** bạn gửi đơn cho quản lý."


def trial(way: str, situation: str, repeat: int, *failed: str, unclear=(), **more: Any) -> dict[str, Any]:
    def mark(name: str) -> dict[str, Any]:
        if name in failed:
            return {"mark": "fail", "said": f"Lý do trượt {name}.", "quote": "Đơn xin nghỉ của bạn"}
        return {"mark": "unclear" if name in unclear else "pass", "said": "Theo dữ liệu.", "quote": None}

    return {
        "id": f"{situation}/{way}/{repeat}",
        "run": RUN,
        "situation": situation,
        "way": way,
        "repeat": repeat,
        "state": "graded",
        "answer": ANSWER,
        "files": [],
        "cut_short": False,
        "opened": None if way == "none" else True,
        "trace": traced(*FILES) if way == "none" else copy.deepcopy(FULL),
        "model": "claude-haiku-5-5",
        "ms": 4000,
        "calls": 1,
        "error": None,
        "marks": {
            "policy": {name: mark(name) for name in ("T1", "T2")},
            "answer": {name: mark(name) for name in QUESTIONS},
            "process": {name: mark(name) for name in ("M1", "M2", "M3")},
        },
    } | more


def trials(lost: dict[str, tuple[str, ...]], ways=("a", "b", "none"), situations=("S1", "S2", "S3")) -> list:
    return [
        trial(way, situation, repeat, *lost.get(f"{situation}/{way}/{repeat}", ()))
        for way in ways
        for situation in situations
        for repeat in (1, 2, 3)
    ]


MIXED = {
    "S1/a/2": ("factual", "M2"),
    "S2/b/1": (BAN, "goal", "complete", "M1"),
    "S2/b/2": (BAN, "goal", "complete", "M1"),
    "S3/b/3": ("actionable",),
    **{f"S2/none/{n}": ("goal", "complete", "M1") for n in (1, 2, 3)},
    **{f"S3/none/{n}": ("factual",) for n in (1, 2)},
}


def run(two_skills: bool = True, **more: Any) -> dict[str, Any]:
    rubric = frozen(two_skills)
    return {
        "id": RUN,
        "project": rubric["id"],
        "kind": "full",
        "started_at": self_project.STAMP,
        "finished_at": self_project.STAMP,
        "frozen": rubric,
        "ways": ["a", "b", "none"] if two_skills else ["a", "none"],
        "situations": [one["id"] for one in rubric["situations"]],
        "repeats": 3,
        "stopped": None,
        "elapsed": 60_000,
        "grader": "claude-sonnet-5-6",
    } | more


def show(mentor, given: dict[str, Any], found: list, place: str = "tu-cham-buoc-5", ready: str = ".v4"):
    page = mentor()
    self_project.put(page, mentor.url, given["frozen"])
    page.evaluate(
        """async ([run, trials]) => {
          const store = await import(new URL("tu-cham/store.js", document.baseURI));
          await store.updateRun(run);
          for (const trial of trials) await store.writeTrial(trial);
        }""",
        [given, found],
    )
    page.goto("about:blank")
    page.goto(f"{mentor.url}#{place}")
    page.wait_for_selector(ready)
    return page
