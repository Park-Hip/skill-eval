"""The judge call and its one re-call, with a fake CLI. Expectations come from the attempt policy."""

import fake_claude
import pytest

from skill_eval import inputs, sessions
from skill_eval.claude_cli import Status
from skill_eval.gold import C01_CORRECT
from skill_eval.trace import ToolEvent, Trace

TRACE = Trace((ToolEvent("read_quotes", {}, "OK"),), (ToolEvent("read_quotes", {}, "OK"),))


def ask(tmp_path, *plan):
    executable = fake_claude.command(tmp_path / "fake", *plan)
    case = inputs.load_case("C01")
    judgement = sessions.run_judge(case, C01_CORRECT, TRACE, tmp_path / "evidence", executable)
    assert len(fake_claude.calls(tmp_path / "fake")) == len(judgement.calls)
    return judgement


@pytest.mark.parametrize(
    ("plan", "statuses"),
    [
        ((), ["COMPLETED"]),
        (("crash",), ["INFRA_ERROR", "COMPLETED"]),
        (("crash", "crash", "answer"), ["INFRA_ERROR", "INFRA_ERROR"]),
        (("wrong_format",), ["NO_OUTPUT"]),
    ],
)
def test_only_an_infrastructure_error_is_called_again_and_only_once(tmp_path, plan, statuses):
    judgement = ask(tmp_path, *plan)
    assert [call.status for call in judgement.calls] == statuses
    assert judgement.answer is judgement.calls[-1]
    assert not judgement.interrupted


def test_a_timeout_is_called_again(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "JUDGE_TIMEOUT_S", 2)
    judgement = ask(tmp_path, "hang")
    assert [call.status for call in judgement.calls] == [Status.TIMEOUT, Status.COMPLETED]


@pytest.mark.parametrize(
    ("plan", "count"), [(("quota",), 1), (("crash", "quota"), 2)], ids=["at once", "on the re-call"]
)
def test_quota_or_login_loss_is_reported_apart_from_any_answer(tmp_path, plan, count):
    judgement = ask(tmp_path, *plan)
    assert judgement.interrupted
    assert judgement.answer is None
    assert len(judgement.calls) == count
    assert judgement.calls[-1].error == "API status 429"


def test_each_call_keeps_its_own_stream(tmp_path):
    ask(tmp_path, "crash")
    assert len(list((tmp_path / "evidence").rglob("stream.jsonl"))) == 2
