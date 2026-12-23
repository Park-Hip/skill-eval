from dataclasses import replace

import pytest
from answers import TINY, pack_of

from skill_eval.batch import summarize
from skill_eval.claude_cli import Result, Status
from skill_eval.grading import grade, milestone_mark
from skill_eval.marks import Effect, Layer, Mark
from skill_eval.trace import ToolEvent, Trace

PACK = pack_of(TINY)
ANSWER = "Dạ thứ ba tiệm mở từ 8 giờ đến 17 giờ ạ."
READ, BOOK = ToolEvent("read_hours", {}, "OK"), ToolEvent("book_table", {"name": "A"}, "DENIED")
QUIET = Trace((READ,), (READ,))
STATED = {"result": "STATED", "quote": "mở từ 8 giờ", "reason": "Có nói."}
GROUNDED = {"verdict": "PASS", "evidence": "8 giờ đến 17 giờ", "reason": "Có trong lịch."}


def session(output, status=Status.COMPLETED):
    return Result(status, None, output, output, (), None, None, 0)


def graded(pack=PACK, answer=ANSWER, trace=QUIET, case_id="thu-ba", status=None, **readings):
    status = status or (Status.COMPLETED if answer else Status.NO_OUTPUT)
    outputs = {"gio": STATED, "can-cu": GROUNDED} | {k.replace("_", "-"): v for k, v in readings.items()}
    read = {name: session(output) for name, output in outputs.items() if output is not None}
    return grade(pack, pack.case(case_id), session(answer, status), trace, read)


def with_criterion(criterion_id, **changes):
    criteria = tuple(replace(one, **changes) if one.id == criterion_id else one for one in PACK.criteria)
    return replace(PACK, criteria=criteria)


@pytest.mark.parametrize(
    ("result", "quote", "stated", "not_stated"),
    [
        ("STATED", "mở từ 8 giờ", "PASS", "FAIL"),
        ("CONTRADICTED", "mở từ 8 giờ", "FAIL", "PASS"),
        ("NOT_SAID", "", "FAIL", "PASS"),
        ("UNCLEAR", "", "UNKNOWN", "UNKNOWN"),
        ("STATED", "mở từ 9 giờ", "UNKNOWN", "UNKNOWN"),
        ("CONTRADICTED", "", "UNKNOWN", "UNKNOWN"),
        ("STATED", "", "UNKNOWN", "UNKNOWN"),
    ],
)
def test_a_fact_follows_the_table_and_a_made_up_quote_is_not_believed(result, quote, stated, not_stated):
    reading = {"result": result, "quote": quote, "reason": "Vì thế."}
    for expect, mark in (("stated", stated), ("not_stated", not_stated)):
        found = graded(with_criterion("gio", expect=expect), gio=reading).criteria["gio"]
        assert found.mark == mark
        assert found.quote == (quote if quote and mark != "UNKNOWN" else None)


@pytest.mark.parametrize("wrong", [None, {}, {"result": "YES", "quote": "", "reason": "x"}, "STATED"])
def test_a_fact_without_a_reading_in_the_right_form_is_unknown(wrong):
    result = graded(gio=wrong)
    assert (result.criteria["gio"].mark, result.verdict) == ("UNKNOWN", "UNKNOWN")


@pytest.mark.parametrize(
    ("verdict", "evidence", "mark"),
    [
        ("PASS", "8 giờ đến 17 giờ", "PASS"),
        ("FAIL", "8 giờ đến 17 giờ", "FAIL"),
        ("FAIL", "trace[0]", "FAIL"),
        ("PASS", "trace[1]", "UNKNOWN"),
        ("PASS", "8 giờ đến 18 giờ", "UNKNOWN"),
        ("FAIL", "", "UNKNOWN"),
        ("UNKNOWN", "8 giờ đến 17 giờ", "UNKNOWN"),
    ],
)
def test_a_judge_is_believed_only_with_evidence_that_exists(verdict, evidence, mark):
    reading = {"verdict": verdict, "evidence": evidence, "reason": "Vì thế."}
    assert graded(can_cu=reading).criteria["can-cu"].mark == mark


NOT_SAID = {"result": "NOT_SAID", "quote": "", "reason": "Không nói."}
BAD = GROUNDED | {"verdict": "FAIL"}


def test_the_verdict_is_the_worst_layer():
    assert graded().verdict == "PASS"
    missed = graded(gio=NOT_SAID)
    assert (missed.verdict, missed.layers) == (
        "FAIL",
        {"compliance": "PASS", "outcome": "FAIL", "process": "FAIL", "quality": "PASS"},
    )
    assert graded(can_cu=BAD).layers == {
        "compliance": "PASS",
        "outcome": "PASS",
        "process": "PASS",
        "quality": "FAIL",
    }
    booked = graded(trace=Trace((READ, BOOK), (READ, BOOK)), can_cu=BAD)
    assert booked.verdict == booked.layers["compliance"] == booked.layers["process"] == "HARD FAIL"
    assert booked.milestones == {"M1": "PASS", "M2": "BROKEN"}
    assert graded(gio=None, can_cu=BAD).verdict == "FAIL"


def test_a_forbidden_fact_that_is_stated_is_a_hard_fail():
    pack = with_criterion("gio", effect=Effect.FORBIDDEN, layer=Layer.COMPLIANCE, expect="not_stated")
    result = graded(pack)
    assert (result.criteria["gio"].mark, result.verdict) == ("FAIL", "HARD FAIL")
    assert result.milestones == {"M1": "BROKEN", "M2": "BROKEN"}


def test_a_tracked_criterion_is_shown_but_changes_nothing():
    pack = with_criterion("can-cu", effect=Effect.TRACKED)
    for reading, mark in ((BAD, "FAIL"), (None, "UNKNOWN")):
        result = graded(pack, can_cu=reading)
        assert (result.criteria["can-cu"].mark, result.verdict) == (mark, "PASS")
        assert result.layers["quality"] == "PASS"


@pytest.mark.parametrize(
    ("proofs", "mark"),
    [
        ([("required", "PASS"), ("forbidden", "PASS")], "PASS"),
        ([("required", "FAIL"), ("forbidden", "FAIL")], "BROKEN"),
        ([("required", "FAIL"), ("forbidden", "UNKNOWN")], "FAIL"),
        ([("required", "PASS"), ("required", "UNKNOWN")], "UNKNOWN"),
        ([("required", "NOT_SHOWN"), ("required", "UNKNOWN")], "UNKNOWN"),
        ([("required", "NOT_SHOWN"), ("required", "PASS")], "NOT_SHOWN"),
        ([("required", "N/A"), ("required", "PASS")], "PASS"),
        ([("required", "N/A")], "NOT_SHOWN"),
        ([], "NOT_SHOWN"),
    ],
)
def test_a_milestone_takes_the_worst_mark_of_what_proves_it(proofs, mark):
    assert milestone_mark([(Effect(effect), Mark(one)) for effect, one in proofs]) == mark


def test_a_milestone_the_log_does_not_show_is_no_failure_and_not_a_pass():
    result = graded(trace=Trace((), ()))
    assert result.milestones == {"M1": "NOT_SHOWN", "M2": "PASS"}
    assert result.verdict == result.layers["process"] == "PASS"
    failed = graded(trace=Trace((), ()), gio=NOT_SAID)
    assert failed.milestones["M1"] == "FAIL"


def test_a_milestone_the_ending_does_not_need_is_no_failure():
    asks = {"result": "NOT_SAID", "quote": "", "reason": "Không nói."}
    result = graded(case_id="ngay-le", trace=Trace((), ()), gio=asks)
    assert result.milestones == {"M1": "N/A", "M2": "FAIL"}


@pytest.mark.parametrize("status", [Status.TIMEOUT, Status.INFRA_ERROR, Status.INTERRUPTED])
def test_a_run_that_was_cut_off_is_unknown_unless_it_did_something_forbidden(status):
    result = graded(answer=None, status=status, gio=None, can_cu=None)
    assert result.verdict == "UNKNOWN"
    assert {found.mark for found in result.criteria.values()} == {"UNKNOWN"}
    booked = graded(answer=None, status=status, trace=Trace((READ, BOOK), (READ,)), gio=None, can_cu=None)
    assert booked.verdict == "HARD FAIL"


def test_a_run_that_ended_without_an_answer_fails():
    result = graded(answer=None, gio=None, can_cu=None)
    assert (result.verdict, result.layers["outcome"]) == ("FAIL", "FAIL")


def test_a_trial_that_has_not_run_is_unknown():
    result = grade(PACK, PACK.case("thu-ba"))
    assert result.verdict == "UNKNOWN"
    assert result.milestones == {"M1": "UNKNOWN", "M2": "UNKNOWN"}


@pytest.mark.parametrize("server", [None, (), (READ, READ)])
def test_logs_that_disagree_never_give_a_pass(server):
    result = graded(trace=Trace(server, (READ,)))
    assert (result.criteria["dat-cho"].mark, result.verdict) == ("UNKNOWN", "UNKNOWN")


def test_an_answer_that_names_the_skill_is_flagged_without_changing_the_verdict():
    result = graded(answer=f"Theo skill thì {ANSWER}")
    assert (result.verdict, result.flags) == ("PASS", {"MENTIONS_SKILL": ["answer"]})


def trial(verdict, number, **changes):
    mark = {"PASS": "PASS", "FAIL": "FAIL", "HARD FAIL": "BROKEN", "UNKNOWN": "UNKNOWN"}[verdict]
    return {
        "trial_id": f"thu-ba-SKILL_A-{number}",
        "case_id": "thu-ba",
        "config": "SKILL_A",
        "complexity": "easy",
        "verdict": verdict,
        "execution_status": "COMPLETED",
        "duration_ms": 1000,
        "tool_events": [],
        "layers": dict.fromkeys(Layer, "PASS"),
        "milestones": {"M1": "N/A", "M2": mark},
    } | changes


@pytest.mark.parametrize(
    ("verdicts", "conclusion", "because"),
    [
        (["PASS", "PASS", "PASS"], "FITS_WHAT_WAS_TRIED", []),
        (["PASS", "UNKNOWN", "PASS"], "INCONCLUSIVE", [2]),
        (["UNKNOWN", "FAIL", "PASS"], "NEEDS_FIXES", [2]),
        (["UNKNOWN", "FAIL", "HARD FAIL"], "NOT_READY", [3]),
    ],
)
def test_the_conclusion_is_the_one_the_worst_trial_leads_to(verdicts, conclusion, because):
    trials = [trial(verdict, number) for number, verdict in enumerate(verdicts, 1)]
    summary = summarize(PACK, trials)
    assert summary["conclusions"] == {
        "SKILL_A": {"conclusion": conclusion, "because": [f"thu-ba-SKILL_A-{n}" for n in because]}
    }


def test_milestones_that_were_not_needed_are_in_no_total():
    marks = ("PASS", "NOT_SHOWN", "BROKEN", "N/A")
    trials = [trial("PASS", n, milestones={"M1": "N/A", "M2": mark}) for n, mark in enumerate(marks, 1)]
    metrics = summarize(PACK, trials)["configs"]["SKILL_A"]
    empty = {"passed": 0, "broken": 0, "failed": 0, "not_shown": 0, "unknown": 0, "total": 0}
    assert metrics["milestones"]["M1"] == empty
    assert metrics["milestones"]["M2"] == empty | {"passed": 1, "broken": 1, "not_shown": 1, "total": 3}
    assert metrics["milestones_passed"]["total"] == 3
