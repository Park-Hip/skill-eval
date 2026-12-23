"""The calls to the extractor and the judge and their one re-call, with a fake CLI."""

import fake_claude
import pytest
from project import GRADED_ANSWERS

from skill_eval import inputs, sessions
from skill_eval.claude_cli import Status
from skill_eval.trace import ToolEvent, Trace

TRACE = Trace((ToolEvent("read_quotes", {}, "OK"),), (ToolEvent("read_quotes", {}, "OK"),))
ANSWER = GRADED_ANSWERS["G01"]["answer"]


@pytest.fixture(params=["extractor", "judge"])
def ask(request, tmp_path):
    state, evidence, case = tmp_path / "fake", tmp_path / "evidence", inputs.load_case("C01")

    def call(*plan):
        if request.param == "extractor":
            executable = fake_claude.command(state, extractor=plan)
            reading = sessions.run_extractor(case, ANSWER, evidence, executable)
        else:
            executable = fake_claude.command(state, *plan)
            reading = sessions.run_judge(case, ANSWER, TRACE, evidence, executable)
        kind = "extract" if request.param == "extractor" else "call"
        assert len(fake_claude.calls(state, kind)) == len(reading.calls)
        return reading

    return call


@pytest.mark.parametrize(
    ("plan", "statuses"),
    [
        ((), ["COMPLETED"]),
        (("crash",), ["INFRA_ERROR", "COMPLETED"]),
        (("crash", "crash", "answer"), ["INFRA_ERROR", "INFRA_ERROR"]),
        (("wrong_format",), ["NO_OUTPUT"]),
    ],
)
def test_only_an_infrastructure_error_is_called_again_and_only_once(ask, plan, statuses):
    reading = ask(*plan)
    assert [call.status for call in reading.calls] == statuses
    assert reading.answer is reading.calls[-1]
    assert not reading.interrupted


def test_a_timeout_is_called_again(ask, monkeypatch):
    monkeypatch.setattr(sessions, "JUDGE_TIMEOUT_S", 2)
    monkeypatch.setattr(sessions, "EXTRACTOR_TIMEOUT_S", 2)
    reading = ask("hang")
    assert [call.status for call in reading.calls] == [Status.TIMEOUT, Status.COMPLETED]


@pytest.mark.parametrize(
    ("plan", "count"), [(("quota",), 1), (("crash", "quota"), 2)], ids=["at once", "on the re-call"]
)
def test_quota_or_login_loss_is_reported_apart_from_any_answer(ask, plan, count):
    reading = ask(*plan)
    assert reading.interrupted
    assert reading.answer is None
    assert len(reading.calls) == count
    assert reading.calls[-1].error == "API status 429"


def test_each_call_keeps_its_own_stream(ask, tmp_path):
    ask("crash")
    assert len(list((tmp_path / "evidence").rglob("stream.jsonl"))) == 2
