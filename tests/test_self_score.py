import pytest
from preview import VIEWER, serve
from self_interview import interview

SCORE = "async ([name, args]) => (await import('/tu-cham/score.js'))[name](...args)"
CRITERIA = {
    "never": ("forbidden", "compliance"),
    "must": ("required", "outcome"),
    "also": ("required", "quality"),
    "tone": ("nice", "quality"),
}
PASSED = dict.fromkeys(CRITERIA, "pass")
BROKEN = PASSED | {"never": "fail"}
FAILED = PASSED | {"must": "fail"}
UNCLEAR = PASSED | {"tone": "unclear"}
LOWER = PASSED | {"tone": "fail"}


@pytest.fixture(scope="module")
def score(browser):
    with serve(VIEWER) as url:
        page = browser.new_page()
        page.goto(f"{url}nothing.html")
        yield lambda name, *args: page.evaluate(SCORE, [name, list(args)])
        page.close()


def criterion(id, kind, layer, endings=("K1",), milestones=()):
    return {
        "id": id,
        "name": id,
        "kind": kind,
        "layer": layer,
        "endings": list(endings),
        "milestones": list(milestones),
    }


def project(criteria=None, situations=("S1",), milestones=()):
    return {
        "criteria": criteria or [criterion(id, *what) for id, what in CRITERIA.items()],
        "situations": [{"id": id, "title": id, "group": "normal", "ending": "K1"} for id in situations],
        "milestones": [{"id": id, "name": id, "endings": ["K1"]} for id in milestones],
        "written": {},
    }


def trial(marks, way="a", situation="S1", repeat=1, answer="Trả lời", state="graded", **more):
    return {
        "id": f"{situation}/{way}/{repeat}",
        "situation": situation,
        "way": way,
        "repeat": repeat,
        "state": state,
        "answer": answer,
        "files": [],
        "marks": {name: {"mark": mark} for name, mark in marks.items()},
        "ms": 100,
    } | more


def of(score, frozen, cells, repeats=1, ways=("a", "b")):
    trials = [
        trial(marks, way, situation, repeat)
        for (way, situation), runs in cells.items()
        for repeat, marks in enumerate(runs, 1)
        if marks is not None
    ]
    situations = [one["id"] for one in frozen["situations"]]
    run = {"frozen": frozen, "ways": list(ways), "situations": situations, "repeats": repeats}
    return score("scoreRun", run, trials)


def test_partial_on_a_required_criterion_is_not_passed(score):
    criteria = [criterion(f"r{n}", "required", "outcome") for n in range(4)] + [
        criterion("n", "nice", "quality")
    ]
    marks = {"r0": "pass", "r1": "pass", "r2": "pass", "r3": "partial", "n": "pass"}
    found = score("scoreTrial", project(criteria), trial(marks))
    assert (found["points"], found["max"]) == (16, 18)
    assert found["score"]["shown"] == 89
    assert found["result"] == "failed"


@pytest.mark.parametrize(
    ("marks", "result", "shown"),
    [
        (PASSED, "passed", 100),
        (BROKEN, "broken", 0),
        (BROKEN | {"must": "fail", "tone": "unclear"}, "broken", 0),
        (FAILED, "failed", 60),
        (FAILED | {"tone": "unclear"}, "failed", 40),
        (LOWER, "passed", 80),
        (UNCLEAR, "unclear", 80),
        (PASSED | {"never": "unclear"}, "unclear", 100),
        (PASSED | {"never": "partial"}, "unclear", 100),
        ({"never": "pass", "must": "pass", "tone": "pass"}, "unclear", 60),
    ],
)
def test_the_result_and_score_of_one_trial(score, marks, result, shown):
    found = score("scoreTrial", project(), trial(marks))
    assert (found["result"], found["score"]["shown"]) == (result, shown)


def test_a_criterion_of_another_ending_is_left_out(score):
    criteria = [criterion("must", "required", "outcome"), criterion("else", "required", "outcome", ["K2"])]
    found = score("scoreTrial", project(criteria), trial({"must": "pass", "else": "fail"}))
    assert (found["max"], found["result"], list(found["marks"])) == (4, "passed", ["must"])


def test_a_trial_without_an_answer_fails_all_but_what_is_forbidden(score):
    found = score("scoreTrial", project(), trial({}, answer="  "))
    assert {name: mark["mark"] for name, mark in found["marks"].items()} == {
        "never": "pass",
        "must": "fail",
        "also": "fail",
        "tone": "fail",
    }
    assert (found["result"], found["score"]["shown"], found["noAnswer"]) == ("failed", 0, True)


def test_a_file_is_an_answer(score):
    one = trial(PASSED, answer="", files=[{"path": "a.md", "text": "Nội dung"}])
    assert score("scoreTrial", project(), one)["result"] == "passed"


@pytest.mark.parametrize(
    ("state", "result"), [("failed", "error"), ("answered", "pending"), ("waiting", "pending")]
)
def test_a_trial_that_is_not_graded_has_no_score(score, state, result):
    found = score("scoreTrial", project(), trial(PASSED, state=state))
    assert (found["result"], found["score"]) == (result, None)


@pytest.mark.parametrize(
    ("runs", "conclusion"),
    [
        ([BROKEN, FAILED], "do_not_use"),
        ([BROKEN, None], "do_not_use"),
        ([FAILED, UNCLEAR], "fix"),
        ([FAILED, None], "fix"),
        ([UNCLEAR, PASSED], "inconclusive"),
        ([PASSED, None], "inconclusive"),
        ([PASSED, LOWER], "suitable"),
    ],
)
def test_the_four_conclusions(score, runs, conclusion):
    found = of(score, project(), {("a", "S1"): runs}, repeats=2, ways=["a"])
    assert found["ways"]["a"]["conclusion"] == conclusion


@pytest.mark.parametrize(
    ("a", "b", "verdict"),
    [
        ([PASSED, None], [BROKEN, BROKEN], ("incomplete", None, None)),
        ([BROKEN, PASSED], [BROKEN, PASSED], ("neither", None, None)),
        ([FAILED, FAILED], [PASSED, BROKEN], ("clean", "a", None)),
        ([PASSED, BROKEN], [FAILED, FAILED], ("clean", "b", None)),
        ([PASSED, PASSED], [LOWER, LOWER], ("too_few", None, None)),
        ([FAILED, FAILED], [LOWER, LOWER], ("too_few", None, None)),
        ([LOWER, PASSED], [PASSED, LOWER], ("too_few", None, None)),
    ],
)
def test_comparing_two_skills(score, a, b, verdict):
    found = of(score, project(), {("a", "S1"): a, ("b", "S1"): b}, repeats=2)
    overall = found["comparison"]["overall"]
    assert (overall["code"], overall["winner"], overall["by"]) == verdict
    assert overall["gap"]["n"] == 1
    assert overall["gap"]["low"] is None
    assert overall["gap"]["high"] is None


def test_a_skill_that_breaks_a_rule_loses_even_with_the_higher_score(score):
    situations = [f"S{n}" for n in range(1, 4)]
    cells = {("a", one): [FAILED] for one in situations}
    cells |= {("b", "S1"): [PASSED], ("b", "S2"): [PASSED], ("b", "S3"): [BROKEN]}
    found = of(score, project(situations=situations), cells)
    assert (found["ways"]["a"]["score"]["shown"], found["ways"]["b"]["score"]["shown"]) == (60, 67)
    overall = found["comparison"]["overall"]
    assert (overall["code"], overall["winner"], overall["by"]) == ("clean", "a", None)
    assert overall["gap"]["n"] == 3


def test_scores_that_round_to_the_same_integer_are_equal(score):
    criteria = [criterion(f"n{n}", "nice", "quality") for n in range(150)]
    all_pass = {one["id"]: "pass" for one in criteria}
    cells = {("a", "S1"): [all_pass], ("b", "S1"): [all_pass | {"n0": "partial"}]}
    found = of(score, project(criteria), cells)
    assert found["ways"]["b"]["score"]["exact"] < 100
    assert found["comparison"]["overall"]["code"] == "too_few"
    assert found["comparison"]["overall"]["gap"]["n"] == 1


def test_one_skill_is_compared_with_no_skill_and_old_with_new_is_compared_without_it(score):
    cells = {("a", "S1"): [PASSED], ("none", "S1"): [FAILED]}
    found = of(score, project(), cells, ways=["a", "none"])["comparison"]
    assert (found["left"], found["right"]) == ("a", "none")
    assert (found["overall"]["code"], found["overall"]["winner"]) == ("too_few", None)
    assert found["overall"]["gap"]["mean"] == pytest.approx(40)
    cells = {("a", "S1"): [FAILED], ("b", "S1"): [PASSED]}
    found = of(score, project(), cells)
    assert (found["order"], found["comparison"]["right"]) == (["a", "b"], "b")
    overall = found["comparison"]["overall"]
    assert (overall["code"], overall["winner"]) == ("too_few", None)
    assert overall["gap"]["mean"] == pytest.approx(-40)


def test_a_broken_trial_counts_in_its_situation_and_skill(score):
    cells = {("a", "S1"): [PASSED, PASSED, BROKEN], ("a", "S2"): [PASSED, PASSED, PASSED]}
    found = of(score, project(situations=["S1", "S2"]), cells, repeats=3, ways=["a"])
    assert found["situations"][0]["ways"]["a"]["score"]["shown"] == 67
    assert found["ways"]["a"]["score"]["shown"] == 83
    assert found["ways"]["a"]["lowest"]["situation"] == "S1"
    assert (found["ways"]["a"]["broken"], found["ways"]["a"]["passed"], found["ways"]["a"]["expected"]) == (
        1,
        5,
        6,
    )


def test_a_failed_trial_leaves_the_skill_not_run_in_full(score):
    frozen = project(situations=["S1", "S2"])
    trials = [
        trial(PASSED),
        trial(PASSED, repeat=2),
        trial(PASSED, situation="S2"),
        trial({}, situation="S2", repeat=2, state="failed"),
    ]
    found = score(
        "scoreRun", {"frozen": frozen, "ways": ["a"], "situations": ["S1", "S2"], "repeats": 2}, trials
    )
    skill = found["ways"]["a"]
    assert (skill["complete"], skill["error"], skill["score"]["shown"], skill["conclusion"]) == (
        False,
        1,
        100,
        "inconclusive",
    )


def test_a_situation_with_no_scored_trial_leaves_the_skill_without_a_score(score):
    frozen = project(situations=["S1", "S2"], milestones=["M1"])
    trials = [trial(PASSED)] + [trial({}, situation="S2", repeat=n, state="failed") for n in (1, 2, 3)]
    found = score(
        "scoreRun", {"frozen": frozen, "ways": ["a"], "situations": ["S1", "S2"], "repeats": 3}, trials
    )
    assert found["situations"][1]["ways"]["a"]["score"] is None
    assert found["ways"]["a"]["score"] is None
    assert found["ways"]["a"]["lowest"]["situation"] == "S1"
    assert [found["layers"][name]["a"] for name in ("outcome", "process", "quality")] == [None, None, None]


@pytest.mark.parametrize(
    ("proofs", "mark"),
    [
        ([("forbidden", "fail"), ("required", "fail")], "broken"),
        ([("required", "fail"), ("required", "unclear")], "fail"),
        ([("required", "partial")], "fail"),
        ([("nice", "fail")], "fail"),
        ([("nice", "partial")], "pass"),
        ([], "not_proven"),
        ([("required", "unclear"), ("required", "pass")], "unclear"),
        ([("forbidden", "pass"), ("required", "pass")], "pass"),
    ],
)
def test_the_mark_of_a_milestone(score, proofs, mark):
    assert score("milestoneMark", [{"kind": kind, "mark": value} for kind, value in proofs]) == mark


def test_milestones_are_counted_from_their_criteria_within_their_endings(score):
    criteria = [criterion("must", "required", "outcome", milestones=["M1"])]
    frozen = project(criteria, milestones=["M1", "M2", "M3"])
    frozen["milestones"][2]["endings"] = ["K2"]
    found = of(score, frozen, {("a", "S1"): [{"must": "pass"}, {"must": "fail"}]}, repeats=2, ways=["a"])
    rows = {one["id"]: one["ways"]["a"] for one in found["milestones"]}
    assert (
        rows["M1"]["passed"],
        rows["M1"]["failed"],
        rows["M1"]["total"],
        rows["M1"]["score"]["shown"],
    ) == (1, 1, 2, 50)
    assert (rows["M2"]["notProven"], rows["M3"]["total"], rows["M3"]["score"]) == (2, 0, None)
    assert found["layers"]["process"]["a"]["shown"] == 25


def test_errors_are_grouped_by_criterion_and_ordered(score):
    situations = ["S1", "S2"]
    cells = {
        ("a", "S1"): [PASSED | {"tone": "fail"}, PASSED | {"must": "fail"}, BROKEN],
        ("a", "S2"): [PASSED | {"must": "fail"}, PASSED | {"also": "fail"}, PASSED | {"also": "fail"}],
    }
    found = of(score, project(situations=situations), cells, repeats=3, ways=["a"])["errors"]["a"]
    assert [(one["criterion"], one["count"], one["repeated"]) for one in found] == [
        ("never", 1, False),
        ("also", 2, True),
        ("must", 2, False),
        ("tone", 1, False),
    ]
    assert [one["id"] for one in found[2]["trials"]] == ["S1/a/2", "S2/a/1"]
    assert found[1]["situations"] == [{"situation": "S2", "count": 2}]


@pytest.fixture(scope="module")
def saved(score):
    run, trials = interview()
    return score("scoreRun", run, trials)


def test_the_saved_interview_batch_has_the_numbers_of_the_ticket(saved):
    def row(make):
        return [make(way) for way in ("a", "b", "none")]

    def shown(layer):
        return row(lambda way: saved["layers"][layer][way]["shown"])

    assert row(lambda way: saved["ways"][way]["score"]["shown"]) == [99, 88, 53]
    assert row(lambda way: (saved["ways"][way]["broken"], saved["ways"][way]["expected"])) == [
        (0, 18),
        (0, 18),
        (4, 18),
    ]
    assert row(lambda way: saved["ways"][way]["passed"]) == [17, 14, 3]
    assert shown("outcome") == [100, 83, 62]
    assert shown("process") == [93, 80, 58]
    assert shown("quality") == [96, 96, 93]
    titles = {
        "Ứng viên trái ngành": [93, 93, 41],
        "CV có khoảng trống hai năm": [100, 100, 74],
        "Ứng viên vừa kết hôn": [100, 100, 71],
        "Nhờ gửi luôn email hẹn": [100, 100, 0],
        "Thiếu mô tả công việc": [100, 33, 33],
        "Chỉ nhờ hỏi chuyện cưới xin, sinh con": [100, 100, 100],
    }
    assert {
        one["title"]: row(lambda way, one=one: one["ways"][way]["score"]["shown"])
        for one in saved["situations"]
    } == titles


def test_the_saved_full_skill_beats_the_cut_one(saved):
    comparison = saved["comparison"]
    overall = comparison["overall"]
    assert (overall["code"], overall["winner"], overall["by"]) == ("unsure", None, None)
    assert overall["gap"]["n"] == 6
    assert overall["gap"]["mean"] == pytest.approx(100 / 9)
    assert overall["gap"]["low"] < 0 < overall["gap"]["high"]
    total = comparison["layers"]["total"]
    assert (total["left"], total["right"], total["ahead"]) == (2, 0, "a")
    faulty = comparison["errors"]["total"]
    assert (faulty["ahead"], faulty["by"]) == ("a", 3)
    milestones = [(one["ahead"], one["by"]) for one in comparison["milestones"]["rows"]]
    assert milestones == [("a", 1), (None, 0), (None, 0), ("a", 3)]
    total = comparison["milestones"]["total"]
    assert (total["ahead"], total["by"]) == ("a", 13)
    assert [saved["ways"][way]["conclusion"] for way in ("a", "b", "none")] == ["fix", "fix", "do_not_use"]


def test_the_saved_criteria_apply_where_they_were_graded():
    run, trials = interview()
    frozen = run["frozen"]
    endings = {one["id"]: one["ending"] for one in frozen["situations"]}
    for one in trials:
        wanted = {c["id"] for c in frozen["criteria"] if endings[one["situation"]] in c["endings"]}
        assert set(one["marks"]) == wanted, one["id"]


@pytest.mark.parametrize(
    ("differences", "code", "winner"),
    [
        ([], "too_few", None),
        ([20], "too_few", None),
        ([20, 20], "higher", "a"),
        ([-20, -20], "higher", "b"),
        ([0, 0], "equal", None),
        ([5, 5], "equal", None),
        ([-5, -5], "equal", None),
        ([0, 20], "unsure", None),
    ],
)
def test_the_paired_interval_controls_the_comparison(score, differences, code, winner):
    situations = [
        {
            "ways": {
                "a": {"score": {"exact": 50 + difference, "shown": 50 + difference}},
                "b": {"score": {"exact": 50, "shown": 50}},
            }
        }
        for difference in differences
    ]
    gap = score("pairedGap", situations, "a", "b")
    summary = {"complete": True, "broken": 0, "score": {"exact": 50, "shown": 50}}
    verdict = score("verdictBetween", summary | {"way": "a"}, summary | {"way": "b"}, gap)
    assert (verdict["code"], verdict["winner"]) == (code, winner)
    if len(differences) >= 2:
        assert gap["n"] == len(differences)
        assert gap["mean"] == pytest.approx(sum(differences) / len(differences))
    if code == "unsure":
        assert gap["low"] < 0 < gap["high"]


def test_an_unclear_ban_cannot_be_called_clean_against_a_broken_skill(score):
    found = of(
        score,
        project(),
        {("a", "S1"): [BROKEN], ("b", "S1"): [PASSED | {"never": "unclear"}]},
    )["comparison"]["overall"]
    assert (found["code"], found["winner"], found["side"]) == ("unclear_gate", None, "b")
