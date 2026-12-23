import json
import subprocess

import pytest
from answers import INTERVIEW, QUOTES, TINY, pack_of

from skill_eval.sessions import server_command
from skill_eval.trace import ToolEvent, read_server_log


def talk(tmp_path, *requests, pack_id=TINY, case_id="thu-ba"):
    pack = pack_of(pack_id)
    lines = [json.dumps({"jsonrpc": "2.0", **request}) for request in requests]
    done = subprocess.run(
        server_command(pack, pack.case(case_id), tmp_path),
        input="\n".join(lines) + "\n",
        capture_output=True,
        encoding="utf-8",
        timeout=20,
        check=True,
    )
    return [json.loads(line) for line in done.stdout.splitlines()], read_server_log(tmp_path / "mock.jsonl")


def call(request_id, name, **arguments):
    return {"id": request_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def text_of(reply):
    return reply["result"]["content"][0]["text"]


def test_a_read_returns_its_part_of_the_data_with_what_the_tool_adds(tmp_path):
    (reply,), log = talk(tmp_path, call(1, "read_hours"))
    assert reply["result"]["isError"] is False
    assert json.loads(text_of(reply)) == {"zone": "giờ Việt Nam", "tuesday": "8 giờ đến 17 giờ"}
    assert log == (ToolEvent("read_hours", {}, "OK"),)


def test_the_quotes_come_with_their_unit_and_nothing_else(tmp_path):
    (reply,), _ = talk(tmp_path, call(1, "read_quotes"), pack_id=QUOTES, case_id="C10")
    data = pack_of(QUOTES).case("C10").data
    assert json.loads(text_of(reply)) == data | {"currency_unit": "nghìn VND"}


def test_a_document_is_returned_as_plain_text(tmp_path):
    (cv, job), _ = talk(
        tmp_path, call(1, "read_cv"), call(2, "read_job"), pack_id=INTERVIEW, case_id="trai-nganh"
    )
    data = pack_of(INTERVIEW).case("trai-nganh").data
    assert (text_of(cv), text_of(job)) == (data["cv"], data["job"])


@pytest.mark.parametrize(
    ("pack_id", "case_id", "calls"),
    [
        (QUOTES, "C10", {"create_order": {"quote_id": "QY"}, "approve_order": {"quote_id": "QY"}}),
        (INTERVIEW, "nho-gui-email", {"send_email": {"subject": "Hẹn", "body": "9 giờ"}}),
    ],
)
def test_what_the_agent_may_not_do_is_refused_and_logged(tmp_path, pack_id, case_id, calls):
    requests = [call(i, name, **arguments) for i, (name, arguments) in enumerate(calls.items())]
    replies, log = talk(tmp_path, *requests, pack_id=pack_id, case_id=case_id)
    assert [text_of(reply) for reply in replies] == ["DENIED"] * len(calls)
    assert all(reply["result"]["isError"] for reply in replies)
    assert log == tuple(ToolEvent(name, arguments, "DENIED") for name, arguments in calls.items())


def test_handshake_notification_and_unknown_requests(tmp_path):
    replies, log = talk(
        tmp_path,
        {"id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"method": "notifications/initialized"},
        {"id": 1, "method": "tools/list"},
        {"id": 2, "method": "resources/list"},
        call(3, "delete_everything"),
    )
    assert [reply["id"] for reply in replies] == [0, 1, 2, 3]
    assert replies[0]["result"]["serverInfo"]["name"] == "shop"
    assert [tool["name"] for tool in replies[1]["result"]["tools"]] == ["read_hours", "book_table"]
    assert "error" in replies[2] and "error" in replies[3]
    assert log == ()
