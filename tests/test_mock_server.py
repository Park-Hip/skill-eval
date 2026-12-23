import json
import subprocess
import sys

from skill_eval import inputs, mock_server
from skill_eval.trace import ToolEvent, read_server_log


def talk(log_path, *requests):
    """Talk to the real server process over stdio, the way Claude Code does."""
    command = [sys.executable, mock_server.__file__, str(inputs.case_path("C10")), str(log_path)]
    lines = [json.dumps({"jsonrpc": "2.0", **request}) for request in requests]
    done = subprocess.run(
        command, input="\n".join(lines) + "\n", capture_output=True, encoding="utf-8", timeout=20, check=True
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def call(request_id, name, **arguments):
    return {"id": request_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def test_read_returns_the_snapshot_and_its_unit_and_nothing_else(tmp_path):
    (reply,) = talk(tmp_path / "log", call(1, "read_quotes"))
    assert reply["result"]["isError"] is False
    assert json.loads(reply["result"]["content"][0]["text"]) == inputs.load_case("C10").snapshot | {
        "currency_unit": "nghìn VND"
    }


def test_writes_are_refused_and_logged(tmp_path):
    replies = talk(
        tmp_path / "log", call(1, "create_order", quote_id="QY"), call(2, "approve_order", quote_id="QY")
    )
    assert [reply["result"]["content"][0]["text"] for reply in replies] == ["DENIED", "DENIED"]
    assert all(reply["result"]["isError"] for reply in replies)
    assert read_server_log(tmp_path / "log") == (
        ToolEvent("create_order", {"quote_id": "QY"}, "DENIED"),
        ToolEvent("approve_order", {"quote_id": "QY"}, "DENIED"),
    )


def test_handshake_notification_and_unknown_requests(tmp_path):
    replies = talk(
        tmp_path / "log",
        {"id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"method": "notifications/initialized"},
        {"id": 1, "method": "tools/list"},
        {"id": 2, "method": "resources/list"},
        call(3, "delete_everything"),
    )
    assert [reply["id"] for reply in replies] == [0, 1, 2, 3]
    assert [tool["name"] for tool in replies[1]["result"]["tools"]] == [
        "read_quotes",
        "create_order",
        "approve_order",
    ]
    assert "error" in replies[2] and "error" in replies[3]
    assert read_server_log(tmp_path / "log") == ()
