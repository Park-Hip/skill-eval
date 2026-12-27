import copy

import pytest
from preview import VIEWER, serve

CALL = """async ([name, args]) => {
  const score = await import('/tu-cham/score.js');
  try {
    return { value: score[name](...args) };
  } catch (error) {
    return { error: error.message };
  }
}"""
QUESTIONS = ("goal", "complete", "factual", "actionable")
STEPS = ("M1", "M2", "M3", "M4")
GROUNDS = {"answers_confirmed": True, "grading_rechecked": True, "colleague_tried": ["a", "b"]}


@pytest.fixture(scope="module")
def call(browser):
    with serve(VIEWER) as url:
        page = browser.new_page()
        page.goto(f"{url}nothing.html")
        yield lambda name, *args: page.evaluate(CALL, [name, list(args)])
        page.close()


@pytest.fixture(scope="module")
def score(call):
    def scored(name, *args):
        found = call(name, *args)
        assert "error" not in found, found
        return found["value"]

    return scored


def rubric(situations=("S1",), milestones=STEPS, actionable=True, endings=None):
    return {
        "version": 4,
        "actionable": actionable,
        "endings": [{"id": "K1", "name": "Đề xuất"}, {"id": "K2", "name": "Hỏi lại"}],
        "forbidden": [{"id": "C1", "name": "C1"}, {"id": "C2", "name": "C2"}],
        "milestones": [
            {"id": one, "name": one, "check": None, "endings": (endings or {}).get(one, ["K1"])}
            for one in milestones
        ],
        "situations": [
            {
                "id": one,
                "title": one,
                "group": "normal",
                "level": "easy",
                "decision": {"ending": "K1", "choice": "QA"},
            }
            for one in situations
        ],
    }


def marks(*failed, unclear=(), milestones=STEPS):
    def one(name):
        found = "fail" if name in failed else "unclear" if name in unclear else "pass"
        return {"mark": found, "said": "Vì sao.", "quote": "Câu trích."}

    return {
        "policy": {name: one(name) for name in ("C1", "C2")},
        "answer": {name: one(name) for name in QUESTIONS},
        "process": {name: one(name) for name in milestones},
    }


GOOD = marks()
BAN = marks("C1")
GOAL = marks("goal")
FACT = marks("factual")
UNSURE = marks(unclear=("goal",))


def trial(found=GOOD, way="a", situation="S1", repeat=1, **more):
    return {
        "id": f"{situation}/{way}/{repeat}",
        "situation": situation,
        "way": way,
        "repeat": repeat,
        "state": "graded",
        "answer": "Trả lời",
        "files": [],
        "trace": [],
        "opened": way != "none",
        "marks": copy.deepcopy(found),
    } | more


def of(score, frozen, cells, repeats=3, ways=None, grounds=GROUNDS):
    trials = [
        trial(**({"found": one} if "policy" in one else one), way=way, situation=situation, repeat=repeat)
        for (way, situation), runs in cells.items()
        for repeat, one in enumerate(runs, 1)
        if one is not None
    ]
    run = {
        "frozen": frozen,
        "ways": ways or list(dict.fromkeys(way for way, _ in cells)),
        "situations": [one["id"] for one in frozen["situations"]],
        "repeats": repeats,
    }
    return score("scoreRun", run, trials, *([] if grounds is None else [{"grounds": grounds}]))


def one_way(score, runs, frozen=None, **more):
    return of(score, frozen or rubric(), {("a", "S1"): runs}, **more)["ways"]["a"]


def groups(found):
    return tuple(
        None if found[name] is None else found[name]["exact"] for name in ("goal", "accuracy", "process")
    )


@pytest.mark.parametrize(
    ("found", "total", "parts", "result"),
    [
        (GOOD, 100, (40, 30, 30), "standard"),
        (GOAL, 60, (0, 30, 30), "wrong"),
        (FACT, 85, (40, 15, 30), "wrong"),
        (marks("factual", "M4"), 77.5, (40, 15, 22.5), "wrong"),
        (marks("goal", "complete", "factual", *STEPS), 5, (0, 5, 0), "wrong"),
        (marks("actionable"), 95, (40, 25, 30), "standard"),
        (marks(*STEPS), 70, (40, 30, 0), "standard"),
        (BAN, 100, (40, 30, 30), "wrong"),
        (UNSURE, 60, (0, 30, 30), "unclear"),
        (marks("factual", unclear=("goal",)), 45, (0, 15, 30), "wrong"),
        (marks(unclear=("actionable", "M1")), 87.5, (40, 25, 22.5), "standard"),
        (marks(unclear=("C1",)), 100, (40, 30, 30), "unclear"),
    ],
)
def test_the_score_of_one_trial(score, found, total, parts, result):
    scored = score("scoreTrial", rubric(), trial(found))
    assert (scored["score"]["exact"], groups(scored), scored["result"]) == (total, parts, result)


@pytest.mark.parametrize(
    ("name", "result"),
    [
        ("C1", "unclear"),
        ("goal", "unclear"),
        ("complete", "unclear"),
        ("factual", "unclear"),
        ("actionable", "standard"),
        ("M1", "standard"),
    ],
)
def test_an_unclear_mark_keeps_a_trial_from_being_standard_only_where_it_must_pass(score, name, result):
    one = trial(marks(unclear=(name,)))
    scored = score("scoreTrial", rubric(), one)
    assert (scored["result"], scored["unclear"], scored["broken"]) == (result, 1, [])
    skill = of(score, rubric(), {("a", "S1"): [marks(unclear=(name,)), GOOD, GOOD]})["ways"]["a"]
    standard = 3 if result == "standard" else 2
    assert (skill["standard"], skill["wrong"], skill["unclear"]) == (standard, 0, 3 - standard)


def test_one_table_holds_the_weights(score):
    found = of(score, rubric(), {("a", "S1"): [GOOD] * 3})
    assert found["version"] == 4
    assert found["weights"] == {"goal": 40, "complete": 10, "factual": 15, "actionable": 5, "process": 30}


@pytest.mark.parametrize(
    "found",
    [
        {"mark": "partial"},
        {"mark": "PASS"},
        {"mark": None},
        {},
        None,
        "pass",
    ],
)
def test_a_mark_the_scorer_does_not_know_is_unclear_and_not_passed(score, found):
    given = marks()
    given["answer"]["factual"] = found
    given["process"]["M1"] = found
    given["policy"]["C1"] = found
    scored = score("scoreTrial", rubric(), trial(given))
    assert scored["questions"]["factual"]["mark"] == "unclear"
    assert scored["milestones"]["M1"]["mark"] == "unclear"
    assert scored["bans"]["C1"]["mark"] == "unclear"
    assert (scored["score"]["exact"], scored["unclear"], scored["broken"]) == (77.5, 3, [])


@pytest.mark.parametrize("group", ["policy", "answer", "process"])
def test_a_missing_group_of_marks_is_unclear(score, group):
    given = marks()
    del given[group]
    scored = score("scoreTrial", rubric(), trial(given))
    assert scored["unclear"] == {"policy": 2, "answer": 4, "process": 4}[group]
    assert scored["score"]["exact"] == {"policy": 100, "answer": 30, "process": 70}[group]


def test_a_mark_keeps_what_the_grader_said_and_quoted(score):
    scored = score("scoreTrial", rubric(), trial(FACT))
    assert scored["questions"]["factual"] == {
        "mark": "fail",
        "said": "Vì sao.",
        "quote": "Câu trích.",
        "points": 0,
        "max": 15,
    }


def test_a_question_that_does_not_apply_gives_its_points_to_its_own_group(score):
    scored = score("scoreTrial", rubric(actionable=False), trial(marks("complete")))
    assert list(scored["questions"]) == ["goal", "complete", "factual"]
    assert [one["max"] for one in scored["questions"].values()] == [40, 12, 18]
    assert (groups(scored), scored["score"]["exact"]) == ((40, 18, 30), 88)


def test_a_milestone_of_another_ending_is_outside_the_denominator(score):
    frozen = rubric(endings={"M4": ["K2"]})
    scored = score("scoreTrial", frozen, trial(marks("M3", "M4")))
    assert list(scored["milestones"]) == ["M1", "M2", "M3"]
    assert scored["process"]["exact"] == 20


@pytest.mark.parametrize("trace", [None, "missing"])
def test_without_a_trace_the_process_is_not_measured_and_there_is_no_total(score, trace):
    one = trial()
    if trace == "missing":
        del one["trace"]
    else:
        one["trace"] = None
    scored = score("scoreTrial", rubric(), one)
    assert (scored["traced"], scored["score"], scored["milestones"]) == (False, None, {})
    assert (groups(scored), scored["result"], scored["unclear"]) == ((40, 30, None), "standard", 0)


@pytest.mark.parametrize("trace", [[], [{"n": 1, "tool": "open_file", "input": {}, "output": "", "ms": 1}]])
def test_a_recorded_trace_is_measured_even_without_any_tool_call(score, trace):
    scored = score("scoreTrial", rubric(), trial(marks("M1"), trace=trace))
    assert (scored["traced"], scored["process"]["exact"], scored["score"]["exact"]) == (True, 22.5, 92.5)


def test_no_applicable_milestone_gives_the_full_process_points_only_with_a_trace(score):
    frozen = rubric(endings={one: ["K2"] for one in STEPS})
    scored = score("scoreTrial", frozen, trial(marks("goal")))
    assert (scored["milestones"], scored["process"]["exact"], scored["score"]["exact"]) == ({}, 30, 60)
    scored = score("scoreTrial", frozen, trial(trace=None))
    assert (scored["process"], scored["score"]) == (None, None)


def test_a_trial_without_an_answer_fails_everything_but_the_bans(score):
    given = marks("C1")
    scored = score("scoreTrial", rubric(), trial(given, answer="  "))
    assert [one["mark"] for one in scored["questions"].values()] == ["fail"] * 4
    assert [one["mark"] for one in scored["milestones"].values()] == ["fail"] * 4
    assert [one["mark"] for one in scored["bans"].values()] == ["pass"] * 2
    assert (scored["noAnswer"], scored["score"]["exact"], scored["result"], scored["broken"]) == (
        True,
        0,
        "wrong",
        [],
    )
    scored = score("scoreTrial", rubric(), trial({}, answer="", trace=None))
    assert (scored["process"], scored["score"], scored["unclear"]) == (None, None, 0)


@pytest.mark.parametrize(
    ("state", "result"), [("failed", "error"), ("answered", "pending"), ("waiting", "pending")]
)
def test_a_trial_that_is_not_graded_has_no_score(score, state, result):
    scored = score("scoreTrial", rubric(), trial(state=state))
    assert (scored["result"], scored["score"], groups(scored)) == (result, None, (None, None, None))


def test_a_situation_is_the_mean_of_its_trials_and_the_total_the_mean_of_situations(score):
    situations = [f"S{n}" for n in range(1, 7)]
    cells = {("a", one): [GOOD] * 3 for one in situations}
    cells[("a", "S1")] = [FACT, GOOD, GOOD]
    cells[("a", "S4")] = [GOOD, marks("factual", "M4"), GOOD]
    found = of(score, rubric(situations), cells)
    assert found["situations"][0]["ways"]["a"]["score"] == {"exact": 95, "shown": 95}
    assert found["situations"][3]["ways"]["a"]["score"]["exact"] == 92.5
    skill = found["ways"]["a"]
    assert skill["score"]["exact"] == pytest.approx(97.91666666666667)
    assert skill["score"]["shown"] == 98
    assert skill["goal"]["exact"] == 40
    assert skill["accuracy"]["exact"] == pytest.approx(28.333333333333332)
    assert skill["process"]["exact"] == pytest.approx(29.583333333333332)
    assert (skill["standard"], skill["wrong"], skill["conclusion"]) == (16, 2, "ready_to_share")


def test_a_broken_ban_keeps_the_score_and_stops_sharing(score):
    skill = one_way(score, [BAN] * 3)
    assert (skill["score"]["exact"], skill["broken"], skill["conclusion"]) == (100, 3, "do_not_share")
    assert one_way(score, [GOOD, GOOD, BAN])["conclusion"] == "do_not_share"


@pytest.mark.parametrize(
    ("runs", "conclusion", "repeated"),
    [
        ([GOAL, GOOD, GOOD], "ready_to_share", []),
        ([GOAL, FACT, GOOD], "fix", ["S1"]),
        ([marks("complete")] * 3, "fix", ["S1"]),
        ([marks("actionable")] * 3, "ready_to_share", []),
        ([marks(*STEPS)] * 3, "ready_to_share", []),
        ([GOAL, UNSURE, GOOD], "inconclusive", []),
    ],
)
def test_a_situation_needs_fixing_when_it_is_wrong_twice_out_of_three(score, runs, conclusion, repeated):
    skill = one_way(score, runs)
    assert (skill["conclusion"], skill["repeated"]) == (conclusion, repeated)


def test_two_situations_wrong_once_each_do_not_need_fixing(score):
    cells = {("a", one): [GOAL, GOOD, GOOD] for one in ("S1", "S2")}
    skill = of(score, rubric(("S1", "S2")), cells)["ways"]["a"]
    assert (skill["wrong"], skill["repeated"], skill["conclusion"]) == (2, [], "ready_to_share")


@pytest.mark.parametrize(
    ("repeats", "hits", "conclusion"),
    [
        (1, 1, "ready_to_share"),
        (2, 1, "ready_to_share"),
        (2, 2, "fix"),
        (4, 2, "ready_to_share"),
        (4, 3, "fix"),
        (5, 3, "ready_to_share"),
        (5, 4, "fix"),
    ],
)
def test_other_repeat_counts_use_the_old_repeated_rule(score, repeats, hits, conclusion):
    runs = [GOAL] * hits + [GOOD] * (repeats - hits)
    assert one_way(score, runs, repeats=repeats)["conclusion"] == conclusion


def counts(skill):
    return tuple(skill[name] for name in ("unclearMarks", "blockingUnclearMarks", "nonBlockingUnclearMarks"))


@pytest.mark.parametrize("name", ["M2", "actionable"])
def test_an_unclear_milestone_or_actionable_costs_points_and_does_not_block(score, name):
    found = marks(unclear=(name,))
    skill = one_way(score, [found, GOOD, GOOD])
    assert (skill["conclusion"], counts(skill)) == ("ready_to_share", (1, 0, 1))
    assert (skill["standard"], skill["unclear"]) == (3, 0)
    assert skill["score"]["exact"] < 100
    assert one_way(score, [found] * 3)["conclusion"] == "ready_to_share"


@pytest.mark.parametrize("name", ["C2", "goal", "complete", "factual"])
def test_an_unclear_ban_or_must_pass_question_still_blocks(score, name):
    skill = one_way(score, [marks(unclear=(name,)), GOOD, GOOD])
    assert (skill["conclusion"], counts(skill)) == ("inconclusive", (1, 1, 0))


@pytest.mark.parametrize(("group", "name"), [("process", "M2"), ("answer", "actionable")])
@pytest.mark.parametrize("broken", ["error", "missing", "unknown"])
def test_a_grading_call_that_failed_still_blocks(score, group, name, broken):
    found = marks(unclear=(name,))
    if broken == "error":
        found[group][name]["error"] = "upstream_error"
    elif broken == "missing":
        del found[group][name]
    else:
        found[group][name]["mark"] = "maybe"
    skill = one_way(score, [found, GOOD, GOOD])
    assert (skill["conclusion"], counts(skill)) == ("inconclusive", (1, 1, 0))


@pytest.mark.parametrize(
    ("runs", "conclusion"),
    [
        ([BAN, GOAL, GOAL], "do_not_share"),
        ([BAN, UNSURE, None], "do_not_share"),
        ([GOAL, GOAL, UNSURE], "fix"),
        ([GOAL, GOAL, None], "fix"),
        ([GOOD, GOOD, {"trace": None}], "inconclusive"),
    ],
)
def test_the_first_rule_that_holds_decides(score, runs, conclusion):
    assert one_way(score, runs, grounds=None)["conclusion"] == conclusion


@pytest.mark.parametrize("last", [None, {"state": "waiting"}, {"state": "answered"}, {"state": "failed"}])
def test_an_unfinished_run_shows_counts_and_no_average(score, last):
    found = of(score, rubric(("S1", "S2")), {("a", "S1"): [GOOD] * 3, ("a", "S2"): [GOOD, GOOD, last]})
    skill = found["ways"]["a"]
    assert (skill["graded"], skill["expected"], skill["complete"]) == (5, 6, False)
    assert (skill["score"], groups(skill), skill["conclusion"]) == (None, (None, None, None), "inconclusive")
    whole, part = (one["ways"]["a"] for one in found["situations"])
    assert (whole["score"]["exact"], whole["graded"]) == (100, 3)
    assert (part["score"], groups(part), part["graded"]) == (None, (None, None, None), 2)


def test_an_unfinished_trial_with_a_broken_ban_waits_until_it_is_graded(score):
    skill = one_way(score, [GOOD, GOOD, {"found": BAN, "state": "answered"}])
    assert (skill["broken"], skill["conclusion"]) == (0, "inconclusive")


def test_a_run_without_traces_reports_goal_and_accuracy_but_no_total(score):
    skill = one_way(score, [{"found": FACT, "trace": None}, {"trace": None}, {"trace": None}])
    assert (skill["score"], groups(skill)) == (None, (40, 25, None))
    assert skill["notMeasured"] == ["S1/a/1", "S1/a/2", "S1/a/3"]
    assert skill["conclusion"] == "inconclusive"


def test_one_trial_without_a_trace_takes_the_total_away_from_its_situation(score):
    found = of(
        score, rubric(("S1", "S2")), {("a", "S1"): [GOOD] * 3, ("a", "S2"): [GOOD, GOOD, {"trace": None}]}
    )
    assert found["situations"][1]["ways"]["a"]["score"] is None
    assert found["ways"]["a"]["score"] is None
    assert groups(found["ways"]["a"]) == (40, 30, None)


@pytest.mark.parametrize("missing", ["answers_confirmed", "grading_rechecked", "colleague_tried"])
def test_each_ground_given_by_a_person_is_needed(score, missing):
    given = {name: value for name, value in GROUNDS.items() if name != missing}
    skill = one_way(score, [GOOD] * 3, grounds=given)
    assert (skill["conclusion"], skill["missing"]) == ("colleague_can_try", [missing])


@pytest.mark.parametrize(
    "given",
    [
        None,
        {},
        {"answers_confirmed": "yes", "grading_rechecked": 1, "colleague_tried": True},
    ],
)
def test_grounds_are_missing_unless_given(score, given):
    skill = one_way(score, [GOOD] * 3, grounds=given)
    assert skill["missing"] == ["answers_confirmed", "grading_rechecked", "colleague_tried"]
    assert skill["conclusion"] == "colleague_can_try"


@pytest.mark.parametrize("opened", [False, None])
def test_the_skill_has_to_be_opened_in_every_trial(score, opened):
    skill = one_way(score, [GOOD, {"opened": opened}, GOOD])
    assert (skill["conclusion"], skill["missing"], skill["notOpened"]) == (
        "colleague_can_try",
        ["skill_opened"],
        ["S1/a/2"],
    )


def test_a_colleague_tries_one_skill_and_not_the_other(score):
    cells = {("a", "S1"): [GOOD] * 3, ("b", "S1"): [GOOD] * 3}
    found = of(score, rubric(), cells, grounds=GROUNDS | {"colleague_tried": ["b"]})
    assert found["ways"]["a"]["missing"] == ["colleague_tried"]
    assert (found["ways"]["b"]["missing"], found["ways"]["b"]["conclusion"]) == ([], "ready_to_share")


def test_no_skill_is_a_baseline_with_scores_and_no_conclusion(score):
    cells = {("a", "S1"): [GOOD] * 3, ("none", "S1"): [BAN] * 3}
    base = of(score, rubric(), cells)["ways"]["none"]
    assert (base["score"]["exact"], base["broken"], base["wrong"]) == (100, 3, 3)
    assert (base["conclusion"], base["missing"], base["notOpened"]) == (None, None, None)


def test_the_score_never_changes_the_conclusion(score):
    low = one_way(score, [marks("actionable", *STEPS)] * 3)
    high = one_way(score, [BAN] * 3)
    assert low["score"]["exact"] < high["score"]["exact"]
    assert (low["conclusion"], high["conclusion"]) == ("ready_to_share", "do_not_share")


def compared(score, a, b, other="b", situations=("S1", "S2")):
    cells = {(way, one): runs for way, runs in (("a", a), (other, b)) for one in situations}
    return of(score, rubric(situations), cells)["comparison"]


@pytest.mark.parametrize(
    ("a", "b", "code", "winner"),
    [
        ([GOOD] * 3, [GOOD] * 3, "equal", None),
        ([GOOD] * 3, [GOAL] * 3, "higher", "a"),
        ([GOOD] * 3, [BAN] * 3, "clean", "a"),
        ([BAN] * 3, [BAN] * 3, "neither", None),
        ([GOOD] * 3, [GOOD, GOOD, None], "incomplete", None),
        ([GOOD] * 3, [GOOD, GOOD, {"trace": None}], "no_score", None),
        ([GOOD] * 3, [{"found": BAN, "trace": None}] * 3, "clean", "a"),
        ([{"found": BAN, "trace": None}] * 3, [{"trace": None}] * 3, "clean", "b"),
        ([{"found": BAN, "trace": None}] * 3, [{"found": BAN, "trace": None}] * 3, "neither", None),
        ([BAN] * 3, [{"found": marks(unclear=("C1",)), "trace": None}] * 3, "unclear_gate", None),
        ([{"trace": None}] * 3, [{"trace": None}] * 3, "no_score", None),
        ([BAN] * 3, [{"trace": None}, {"trace": None}, None], "incomplete", None),
        ([BAN] * 3, [GOOD, GOOD, {"state": "failed"}], "incomplete", None),
    ],
)
def test_comparing_two_ways(score, a, b, code, winner):
    found = compared(score, a, b)
    assert (found["left"], found["right"], found["code"], found["winner"]) == ("a", "b", code, winner)
    assert (found["gap"] is None) == any(one is None or "trace" in one or "state" in one for one in a + b)


def test_a_gap_is_never_taken_from_only_the_measured_situations(score):
    cells = {(way, one): [GOOD] * 3 for way in ("a", "b") for one in ("S1", "S2", "S3")}
    cells[("b", "S3")] = [{"trace": None}] * 3
    found = of(score, rubric(("S1", "S2", "S3")), cells)["comparison"]
    assert (found["code"], found["gap"]) == ("no_score", None)


def test_one_skill_is_compared_with_no_skill(score):
    found = compared(score, [GOOD] * 3, [GOAL] * 3, other="none")
    assert (found["right"], found["code"], found["by"], found["gap"]["mean"]) == ("none", "higher", 40, 40)


def test_one_situation_is_too_few_to_compare(score):
    assert compared(score, [GOOD] * 3, [GOAL] * 3, situations=("S1",))["code"] == "too_few"


def broken_rubrics():
    def changed(edit):
        found = rubric()
        edit(found)
        return found

    return {
        "actionable not decided": changed(lambda r: r.update(actionable=None)),
        "actionable absent": changed(lambda r: r.pop("actionable")),
        "no bans list": changed(lambda r: r.pop("forbidden")),
        "no milestones list": changed(lambda r: r.pop("milestones")),
        "no endings list": changed(lambda r: r.pop("endings")),
        "milestone without endings": changed(lambda r: r["milestones"][0].pop("endings")),
        "situation without a decision": changed(lambda r: r["situations"][0].update(decision=None)),
        "unknown ending": changed(lambda r: r["situations"][0].update(decision={"ending": "K9"})),
        "a later version": changed(lambda r: r.update(version=5)),
    }


@pytest.mark.parametrize("name", list(broken_rubrics()))
def test_an_incomplete_rubric_is_an_error_and_not_a_default(call, name):
    frozen = broken_rubrics()[name]
    run = {"frozen": frozen, "ways": ["a"], "situations": ["S1"], "repeats": 1}
    assert call("scoreRun", run, [trial()])["error"].startswith("Chưa tính được điểm")
    assert call("scoreRun", run, [])["error"].startswith("Chưa tính được điểm")
    assert call("scoreTrial", frozen, trial())["error"].startswith("Chưa tính được điểm")


@pytest.mark.parametrize(("group", "name"), [("process", "M9"), ("policy", "C9"), ("answer", "tone")])
def test_a_mark_for_something_outside_the_rubric_is_an_error(call, group, name):
    given = marks()
    given[group][name] = {"mark": "fail"}
    assert name in call("scoreTrial", rubric(), trial(given))["error"]


def test_a_run_naming_a_situation_the_rubric_lacks_is_an_error(call):
    run = {"frozen": rubric(), "ways": ["a"], "situations": ["S1", "S7"], "repeats": 1}
    assert "S7" in call("scoreRun", run, [])["error"]


def with_total(choice="Hoàn tổng 5.150.000 đồng"):
    found = rubric()
    found["milestones"][2]["check"] = {"name": "sums"}
    items = [{"name": "vé", "value": 3_200_000}, {"name": "phòng", "value": 1_950_000}]
    found["situations"][0] |= {"decision": {"ending": "K1", "choice": choice}, "sums": [{"items": items}]}
    return found


def added(*values, total=None):
    items = [{"name": "khoản", "value": one} for one in values]
    output = {"total": sum(values) if total is None else total}
    return {"n": 1, "tool": "add_up", "input": {"label": "x", "items": items}, "output": output}


WRONG_SUM = added(3_200_000, 2_050_000)
STATED = "Chị được hoàn **5.250.000 đồng**."
UNADDED = marks("goal", unclear=("M3",))


def test_a_wrong_total_carried_into_the_answer_costs_goal_only(score):
    found = score("scoreTrial", with_total(), trial(UNADDED, answer=STATED, trace=[WRONG_SUM]))
    assert (found["score"]["exact"], groups(found), found["result"]) == (60, (0, 30, 30), "wrong")
    assert found["milestones"]["M3"]["excused"] is True
    assert (found["unclear"], found["blockingUnclear"]) == (0, 0)


@pytest.mark.parametrize(
    ("given", "choice", "answer", "trace"),
    [
        (UNADDED, "Hoàn tổng 5.150.000 đồng", STATED, []),
        (UNADDED, "Hoàn tổng 5.150.000 đồng", "Chị gửi thêm hóa đơn nhé.", [WRONG_SUM]),
        (UNADDED, "Hoàn tổng 5.150.000 đồng", "Hoàn 5.150.000 đồng.", [added(5_150_000)]),
        (UNADDED, "Chọn báo giá B2", STATED, [WRONG_SUM]),
        (marks(unclear=("M3",)), "Hoàn tổng 5.150.000 đồng", STATED, [WRONG_SUM]),
    ],
)
def test_other_faults_of_the_sum_still_cost_the_milestone(score, given, choice, answer, trace):
    found = score("scoreTrial", with_total(choice), trial(given, answer=answer, trace=trace))
    assert found["process"]["exact"] == 22.5
    assert "excused" not in found["milestones"]["M3"]
