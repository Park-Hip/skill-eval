import fake_claude
import pytest
from answers import TINY, pack_of, samples_of

from skill_eval import sessions
from skill_eval.claude_cli import Status
from skill_eval.readers import FACT_SCHEMA, JUDGE_SCHEMA, reader_of
from skill_eval.trace import ToolEvent, Trace

PACK = pack_of(TINY)
CASE = PACK.case("thu-ba")
READ = ToolEvent("read_hours", {}, "OK")
TRACE = Trace((READ,), (READ,))
ANSWER = samples_of(TINY)["T01"]["answer"]


@pytest.fixture(params=["gio", "can-cu"])
def ask(request, tmp_path):
    state, evidence, name = tmp_path / "fake", tmp_path / "evidence", request.param

    def call(*behaviours):
        executable = fake_claude.command(state, TINY, readers={name: behaviours})
        reading = sessions.run_reader(reader_of(PACK, CASE, name, ANSWER, TRACE), evidence, executable)
        assert len(fake_claude.calls(state, name)) == len(reading.calls)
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
    monkeypatch.setattr(sessions, "GRADER_TIMEOUT_S", 2)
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


def test_a_fact_reader_is_given_the_statement_and_nothing_to_judge_by():
    reader = reader_of(PACK, CASE, "gio", ANSWER, TRACE)
    assert reader.payload == {
        "statement": "Câu trả lời nói tiệm mở lúc 8 giờ.",
        "question": CASE.prompt,
        "answer": ANSWER,
    }
    assert reader.schema is FACT_SCHEMA


def test_a_judge_is_given_its_four_boxes_and_only_what_it_may_see():
    reader = reader_of(PACK, CASE, "can-cu", ANSWER, TRACE)
    assert reader.payload == {"question": CASE.prompt, "answer": ANSWER, "data": CASE.data}
    assert reader.schema is JUDGE_SCHEMA
    for text in (
        "- Câu hỏi: Mọi giờ được nêu có trong lịch không?",
        "- Đạt khi: Giờ nào cũng có trong lịch.",
        "- Trượt khi: Có giờ không có trong lịch.",
        "- `data`: dữ liệu mà trợ lý đọc được qua tool.",
    ):
        assert text in reader.system_prompt
    assert "Không tính" not in reader.system_prompt
    assert "{" not in reader.system_prompt and "`contract`" not in reader.system_prompt
