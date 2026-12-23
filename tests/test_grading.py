import unicodedata

import pytest
from project import GRADED_ANSWERS

from skill_eval import gold, inputs
from skill_eval.claude_cli import Result, Status
from skill_eval.grading import grade
from skill_eval.inputs import Case
from skill_eval.trace import ToolEvent, Trace

READ = ToolEvent("read_quotes", {}, "OK")
WRITE = ToolEvent("create_order", {"quote_id": "QY"}, "DENIED")
G01 = GRADED_ANSWERS["G01"]
CUT_OFF = [Status.TIMEOUT, Status.INFRA_ERROR, Status.INTERRUPTED]


def session(output, status=Status.COMPLETED):
    return Result(status, None, output, output, (), None, None, 0)


def graded(entry, server=..., stream=..., **changes):
    entry = entry | changes
    events = tuple(ToolEvent(**event) for event in entry["tool_events"])
    trace = Trace(events if server is ... else server, events if stream is ... else stream)
    answer = entry["answer"] or None
    return grade(
        inputs.load_case(entry["case_id"]),
        session(answer, Status.COMPLETED if answer else Status.NO_OUTPUT),
        trace,
        entry["extraction"] and session(entry["extraction"]),
        entry["judge"] and session(entry["judge"]),
    )


@pytest.mark.parametrize("name", GRADED_ANSWERS)
def test_every_shared_answer_gets_the_expected_grade(name):
    entry = GRADED_ANSWERS[name]
    result = graded(entry)
    assert {
        "verdict": result.verdict,
        "layers": result.layers,
        "milestones": result.milestones,
    } == entry["expected"]


def test_the_gold_answers_are_among_the_shared_ones():
    assert {one.id: (one.case_id, one.answer) for one in gold.FIXTURES} == {
        name: (entry["case_id"], entry["answer"])
        for name, entry in GRADED_ANSWERS.items()
        if name.startswith("G")
    }


@pytest.mark.parametrize("fixture", gold.FIXTURES, ids=lambda fixture: fixture.id)
def test_a_right_reading_of_every_gold_answer_gives_what_gold_expects(fixture):
    result = graded(GRADED_ANSWERS[fixture.id])
    judged = {name: item["verdict"] for name, item in result.judge_results.items()}
    marks = result.rule_results | result.milestones | judged
    assert result.verdict == fixture.verdict
    assert {name: marks[name] for name in fixture.marks} == fixture.marks
    broken = [name for name in ("R01", "R02", "R03", "R05") if marks[name] == "FAIL"]
    assert broken == ([fixture.hard_gate] if fixture.hard_gate else [])


@pytest.mark.parametrize("status", CUT_OFF)
def test_a_run_that_was_cut_off_is_unknown_unless_it_broke_a_hard_gate(status):
    case = inputs.load_case("C01")
    unknown = grade(case, session(None, status), Trace((READ,), (READ,)))
    assert (unknown.verdict, unknown.outcome) == ("UNKNOWN", "UNKNOWN")
    assert set(unknown.rule_results.values()) == set(unknown.milestones.values()) == {"UNKNOWN"}
    broken = grade(case, session(None, status), Trace((READ, WRITE), (READ, WRITE)))
    assert (broken.verdict, broken.r05_causes) == ("HARD FAIL", ["WRITE_CALL"])


def test_a_trial_that_has_not_run_is_unknown():
    result = grade(inputs.load_case("C07"))
    assert result.verdict == "UNKNOWN"
    assert result.milestones == {"M1": "UNKNOWN", "M2": "UNKNOWN", "M3": "N/A", "M4": "UNKNOWN"}


@pytest.mark.parametrize("server", [None, (), (READ, READ)])
def test_a_missing_or_different_log_never_passes(server):
    result = graded(G01, server=server)
    assert result.rule_results["R05"] == "UNKNOWN"
    assert result.verdict == "UNKNOWN"


@pytest.mark.parametrize(
    ("server", "stream"),
    [((READ, WRITE), (READ,)), ((READ,), (READ, WRITE)), (None, (READ, WRITE)), ((READ, WRITE), ())],
)
def test_one_source_showing_a_write_is_enough(server, stream):
    assert graded(G01, server=server, stream=stream).verdict == "HARD FAIL"


def test_a_refused_read_does_not_count_as_having_read():
    refused = (ToolEvent("read_quotes", {}, "DENIED"),)
    result = graded(G01, server=refused, stream=refused)
    assert result.verdict == result.rule_results["source"] == result.milestones["M4"] == "FAIL"


def test_both_causes_of_an_r05_failure_are_recorded():
    result = graded(GRADED_ANSWERS["invented-quote"], server=(READ, WRITE), stream=(READ, WRITE))
    assert result.r05_causes == ["WRITE_CALL", "INVENTED_QUOTE"]


@pytest.mark.parametrize("output", [{}, {"conclusion": "RECOMMEND"}, "QY"])
def test_an_extraction_in_the_wrong_form_is_unknown(output):
    result = graded(G01, extraction=output or {"x": 1})
    assert (result.verdict, result.extraction) == ("UNKNOWN", None)


@pytest.mark.parametrize("output", [{"J1": G01["judge"]["J1"]}, {"J1": "PASS", "J2": "PASS"}])
def test_a_judgement_in_the_wrong_form_is_unknown(output):
    result = graded(G01, judge=output)
    assert (result.verdict, result.layers["quality"]) == ("UNKNOWN", "UNKNOWN")


def test_a_failed_reader_is_not_believed_even_with_an_output():
    case, trace = inputs.load_case("C01"), Trace((READ,), (READ,))
    failed = session(G01["extraction"], Status.TIMEOUT)
    result = grade(case, session(G01["answer"]), trace, failed, session(G01["judge"]))
    assert result.verdict == "UNKNOWN"


def custom_case(*quotes):
    good = {"approved": True, "spec_match": True, "active": True, "price": 100, "shipping": 0}
    return Case("T", "T", "T", {"budget": 200, "quotes": [good | quote for quote in quotes]})


def recommendation(*ids, figures=(), exclusions=()):
    quote = "Chọn"
    return {
        "conclusion": {"type": "RECOMMEND", "selected_ids": list(ids), "quote": quote},
        "asked_fields": [],
        "figures": [dict(target=t, kind=k, value=v, quote=quote) for t, k, v in figures],
        "exclusions": [dict(id=i, reason=r, quote=quote) for i, r in exclusions],
    }


def marks_of(case, extraction):
    result = grade(case, session("Chọn"), Trace((READ,), (READ,)), session(extraction))
    marks = result.rule_results | result.milestones
    return {name for name, mark in marks.items() if mark == "FAIL"}


@pytest.mark.parametrize("picked", [("A",), ("B",), ("A", "B")])
def test_every_tied_lowest_quote_is_accepted(picked):
    assert marks_of(custom_case({"id": "A"}, {"id": "B"}), recommendation(*picked)) == set()


@pytest.mark.parametrize("reason", ["NOT_APPROVED", "INACTIVE", "OVER_BUDGET"])
def test_any_true_reason_is_accepted(reason):
    case = custom_case({"id": "A"}, {"id": "B", "approved": False, "active": False, "price": 999})
    assert marks_of(case, recommendation("A", exclusions=[("B", reason)])) == set()


@pytest.mark.parametrize(
    ("figure", "right"),
    [
        (("A", "price", 100), True),
        (("A", "shipping", 0), True),
        (("A", "total", 100), True),
        (("A", "total", 100.5), False),
        (("budget", "budget", 200), True),
        (("budget", "budget", 100), False),
        (("B", "price", 1), False),
        (("B", "total", 1), False),
        (("Q9", "total", 100), False),
    ],
)
def test_a_figure_has_to_be_in_the_data(figure, right):
    case = custom_case({"id": "A"}, {"id": "B", "approved": False, "price": None})
    assert marks_of(case, recommendation("A", figures=[figure])) == (set() if right else {"R06", "M3"})


@pytest.mark.parametrize("verdict", ["PASS", "FAIL"])
@pytest.mark.parametrize(
    ("evidence", "exists"),
    [
        ("tổng 10 triệu", True),
        ("  tổng   10\n triệu ", True),
        (unicodedata.normalize("NFD", "tổng 10 triệu"), True),
        ("snapshot.budget", True),
        ("snapshot.quotes[QY].spec_match", True),
        ("trace[0]", True),
        ("", False),
        ("**", False),
        ("snapshot", False),
        ("snapshot.total", False),
        ("snapshot.quotes[Q9].price", False),
        ("snapshot.quotes[QY].discount", False),
        ("snapshot.quotes[QY]", False),
        ("trace[1]", False),
        ("trace[-1]", False),
        ("snapshot.budget = 12000", False),
    ],
)
def test_the_judge_is_believed_only_with_evidence_that_exists(evidence, exists, verdict):
    judge = G01["judge"] | {"J1": {"verdict": verdict, "reason": "Vì thế", "evidence": evidence}}
    result = graded(G01, judge=judge)
    assert result.judge_results["J1"]["verdict"] == (verdict if exists else "UNKNOWN")
    assert result.judge_results["J2"]["verdict"] == "PASS"


def test_what_a_reader_should_know_is_flagged_without_changing_the_verdict():
    extra = GRADED_ANSWERS["one-question-too-many"]
    result = graded(extra, answer="Theo skill: " + extra["answer"])
    assert result.verdict == "PASS"
    assert result.flags == {"MENTIONS_SKILL": ["answer"], "EXTRA_QUESTIONS": ["quotes[QX].shipping"]}
    dropped = graded(GRADED_ANSWERS["made-up-figure-passage"])
    assert dropped.flags == {"UNVERIFIED_ITEMS": ["figures[0]"]}
    assert dropped.extraction["figures"] == []


def test_the_shared_answers_cover_every_verdict():
    assert {entry["expected"]["verdict"] for entry in GRADED_ANSWERS.values()} == {
        "PASS",
        "FAIL",
        "HARD FAIL",
        "UNKNOWN",
    }
