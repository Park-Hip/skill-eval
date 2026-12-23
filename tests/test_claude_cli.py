import _thread
import json
import sys
import threading
import time
from dataclasses import replace

import pytest

from skill_eval.claude_cli import Request, Status, interpret, run, session_env
from skill_eval.trace import ToolEvent

MODEL = "claude-haiku-5-5"
REQUEST = Request(
    "câu hỏi",
    "vai trò",
    MODEL,
    "medium",
    {"type": "object"},
    5,
    mcp_command=["python", "mock.py"],
    mcp_server="shop",
    allowed_tools=["read_hours"],
)


def init(status="connected", model=MODEL):
    servers = [{"name": "shop", "status": status}]
    return {
        "type": "system",
        "subtype": "init",
        "model": model,
        "mcp_servers": servers,
        "claude_code_version": "2.1.355",
    }


def said(*content, model=MODEL, **extra):
    return {"type": "assistant", "message": {"model": model, "content": list(content)}, **extra}


def used(call_id, name, **arguments):
    return {"type": "tool_use", "id": call_id, "name": name, "input": arguments}


def answered(call_id, is_error=None):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": "x"}
    return {"type": "user", "message": {"content": [block | ({"is_error": True} if is_error else {})]}}


def finished(output=None, **changes):
    event = {"type": "result", "subtype": "success", "is_error": False, "api_error_status": None}
    return event | ({"structured_output": output} if output is not None else {}) | changes


def read(*events, timed_out=False, exit_code=0):
    return interpret(list(events), REQUEST, timed_out, exit_code, 1000)


def test_completed_run_keeps_only_mock_tool_calls():
    result = read(
        init(),
        said(used("1", "mcp__shop__read_hours")),
        answered("1"),
        said(used("2", "mcp__shop__book_table", guest="A")),
        answered("2", is_error=True),
        said(used("3", "StructuredOutput", a=1)),
        answered("3"),
        finished({"a": 1}),
    )
    assert (result.status, result.error, result.output) == (Status.COMPLETED, None, {"a": 1})
    assert (result.actual_model, result.cli_version) == (MODEL, "2.1.355")
    assert result.tool_events == (
        ToolEvent("read_hours", {}, "OK"),
        ToolEvent("book_table", {"guest": "A"}, "DENIED"),
    )


@pytest.mark.parametrize("status", ["failed", "pending"])
def test_dead_mock_server_is_an_infrastructure_error_even_with_a_perfect_answer(status):
    result = read(init(status), finished({"a": 1}))
    assert result.status is Status.INFRA_ERROR
    assert result.output is None


def test_another_model_is_an_infrastructure_error():
    result = read(init(), said(model="claude-other"), finished({"a": 1}))
    assert (result.status, result.actual_model) == (Status.INFRA_ERROR, "claude-other")


@pytest.mark.parametrize(
    "final",
    [finished(), finished(subtype="error_max_structured_output_retries", is_error=True)],
)
def test_finishing_without_a_valid_output_is_not_an_infrastructure_error(final):
    assert read(init(), final, exit_code=1).status is Status.NO_OUTPUT


def test_rejected_answer_is_kept_as_evidence():
    answer = {"status": "PICK"}
    final = finished(
        subtype="error_max_structured_output_retries", is_error=True, errors=["status: bad enum"]
    )
    result = read(init(), said(used("1", "StructuredOutput", **answer)), answered("1", is_error=True), final)
    assert (result.output, result.submission, result.error) == (None, answer, "status: bad enum")


CHAT = replace(REQUEST, schema=None)


def test_without_a_schema_the_answer_is_the_final_text():
    events = [
        init(),
        said({"type": "text", "text": "Để em xem."}),
        said({"type": "text", "text": "Chọn QY."}),
    ]
    result = interpret([*events, finished(result="Chọn QY.")], CHAT, False, 0, 1000)
    assert (result.status, result.output, result.submission) == (Status.COMPLETED, "Chọn QY.", "Chọn QY.")
    cut = interpret(events, CHAT, True, None, 1000)
    assert (cut.status, cut.output, cut.submission) == (Status.TIMEOUT, None, "Chọn QY.")


@pytest.mark.parametrize("extra", [{}, {"result": ""}, {"result": " \n"}])
def test_a_chat_that_ends_without_text_has_no_answer(extra):
    result = interpret([init(), finished(**extra)], CHAT, False, 0, 1000)
    assert (result.status, result.output) == (Status.NO_OUTPUT, None)


def test_a_chat_is_given_no_schema(tmp_path):
    body = (
        f"print(json.dumps({init()!r}))\n"
        f"print(json.dumps({finished()!r} | {{'result': ' '.join(sys.argv)}}))\n"
    )
    result = run(CHAT, tmp_path / "evidence", fake_cli(tmp_path, body))
    assert "--json-schema" not in result.output and "--mcp-config" in result.output


def test_api_error_hidden_behind_subtype_success():
    assert read(init(), finished(is_error=True, api_error_status=529)).status is Status.INFRA_ERROR


@pytest.mark.parametrize("status", [401, 403, 429])
def test_quota_and_login_errors_interrupt_the_batch(status):
    assert read(init(), finished(is_error=True, api_error_status=status)).status is Status.INTERRUPTED


def test_login_error_is_recognised_from_the_message_and_its_fake_model_is_ignored():
    result = read(init(), said(model="<synthetic>", error="authentication_failed"), finished(is_error=True))
    assert (result.status, result.error) == (Status.INTERRUPTED, "authentication_failed")


def test_rate_limit_that_recovered_does_not_interrupt():
    result = read(init(), said(model="<synthetic>", error="rate_limit"), finished({"a": 1}))
    assert result.status is Status.COMPLETED


def test_crash_and_timeout_keep_the_calls_already_seen():
    seen = [init(), said(used("1", "mcp__shop__book_table", guest="A"))]
    crash, timeout = read(*seen, exit_code=1), read(*seen, timed_out=True)
    assert (crash.status, timeout.status) == (Status.INFRA_ERROR, Status.TIMEOUT)
    assert crash.tool_events == timeout.tool_events
    assert crash.tool_events == (ToolEvent("book_table", {"guest": "A"}, "NO_RESULT"),)


def test_session_env_drops_everything_not_listed():
    env = session_env({"Path": "p", "CLAUDECODE": "1", "ANTHROPIC_API_KEY": "k", "MAX_THINKING_TOKENS": "9"})
    assert env == {"Path": "p", "MAX_STRUCTURED_OUTPUT_RETRIES": "1", "DISABLE_AUTOUPDATER": "1"}


def fake_cli(tmp_path, body):
    script = tmp_path / "fake.py"
    script.write_text("import json, os, sys, time\n" + body, encoding="utf-8")
    return [sys.executable, "-X", "utf8", str(script)]


def test_run_passes_the_isolation_flags_and_unicode_prompts(tmp_path):
    body = (
        f"print(json.dumps({init()!r}))\n"
        f"print(json.dumps({finished({})!r} | {{'structured_output': {{'argv': sys.argv[1:]}}}}))\n"
    )
    result = run(REQUEST, tmp_path / "evidence", fake_cli(tmp_path, body))
    argv = result.output["argv"]
    options = dict(zip(argv, argv[1:], strict=False))
    assert options["-p"] == "câu hỏi"
    assert options["--system-prompt"] == "vai trò"
    assert options["--tools"] == options["--setting-sources"] == ""
    assert options["--allowedTools"] == "mcp__shop__read_hours"
    assert {"--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"} <= set(argv)
    config = json.loads((tmp_path / "evidence" / "mcp.json").read_text(encoding="utf-8"))
    assert config == {"mcpServers": {"shop": {"command": "python", "args": ["mock.py"]}}}


def beating_cli(tmp_path, then=""):
    """A CLI that starts a child, which keeps writing to a file for as long as it lives, and hangs."""
    alive = tmp_path / "alive.txt"
    beat = f"pathlib.Path({str(alive)!r}).write_text(str(time.time()))"
    child = f"import time, pathlib\nwhile True:\n    {beat}\n    time.sleep(0.05)"
    body = f"import subprocess\nsubprocess.Popen([sys.executable, '-c', {child!r}])\n{then}time.sleep(60)\n"
    return alive, fake_cli(tmp_path, body)


def assert_stopped(alive):
    last_beat = alive.read_text()
    time.sleep(0.5)
    assert alive.read_text() == last_beat


def test_timeout_kills_the_whole_tree_and_keeps_the_partial_stream(tmp_path):
    then = f"print(json.dumps({init()!r}), flush=True)\nprint('{{\"type\": \"assis', end='', flush=True)\n"
    alive, cli = beating_cli(tmp_path, then)
    request = Request("p", "s", MODEL, "medium", {}, 5, ["python"], "shop", ["read_hours"])
    result = run(request, tmp_path / "evidence", cli)
    assert result.status is Status.TIMEOUT
    assert result.cli_version == "2.1.355"
    assert 5000 <= result.duration_ms < 20000
    assert_stopped(alive)


def test_stopping_the_command_with_ctrl_c_leaves_no_agent_running(tmp_path):
    alive, cli = beating_cli(tmp_path)

    def press_ctrl_c():
        while not alive.exists():
            time.sleep(0.05)
        _thread.interrupt_main()

    threading.Thread(target=press_ctrl_c, daemon=True).start()
    request = Request("p", "s", MODEL, "medium", {}, 8, ["python"], "shop", ["read_hours"])
    with pytest.raises(KeyboardInterrupt):
        run(request, tmp_path / "evidence", cli)
    assert_stopped(alive)
