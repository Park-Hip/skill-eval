"""Run Claude Code headless in an isolated session and turn its stream into a typed result."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from skill_eval.trace import ToolEvent

ENV_ALLOWLIST = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "COMSPEC",
        "WINDIR",
        "TEMP",
        "TMP",
        "TMPDIR",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "HOME",
        "USER",
        "USERNAME",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "LANG",
    }
)
ENV_FIXED = {
    # One submission only, so the CLI does not let the agent repair a wrong output unseen.
    "MAX_STRUCTURED_OUTPUT_RETRIES": "1",
    # The CLI version is frozen for a batch.
    "DISABLE_AUTOUPDATER": "1",
}
SCHEMA_RETRIES_EXHAUSTED = "error_max_structured_output_retries"
ACCOUNT_ERRORS = frozenset(
    {"authentication_failed", "oauth_org_not_allowed", "account_on_hold", "billing_error", "rate_limit"}
)
ACCOUNT_HTTP_STATUSES = frozenset({401, 402, 403, 429})


class Status(StrEnum):
    COMPLETED = "COMPLETED"
    NO_OUTPUT = "NO_OUTPUT"
    """The session finished but gave no answer, or none that fits the schema it was given."""
    TIMEOUT = "TIMEOUT"
    INFRA_ERROR = "INFRA_ERROR"
    INTERRUPTED = "INTERRUPTED"
    """The session does not count: out of quota, logged out or on another CLI version than the frozen one.

    The batch must stop and resume later.
    """


@dataclass(frozen=True)
class Request:
    prompt: str
    system_prompt: str
    model: str
    effort: str
    schema: dict[str, Any] | None
    """The form of the answer. Without one the answer is free text."""
    timeout_s: float
    mcp_command: Sequence[str] | None = None
    mcp_server: str = ""
    allowed_tools: Sequence[str] = ()
    cli_version: str | None = None
    """The CLI version the session has to report, when one is frozen."""


@dataclass(frozen=True)
class Result:
    status: Status
    error: str | None
    output: dict[str, Any] | str | None
    """The accepted answer, only when the run completed."""
    submission: dict[str, Any] | str | None
    """What the session handed in last, kept even when it was not accepted."""
    tool_events: tuple[ToolEvent, ...]
    actual_model: str | None
    cli_version: str | None
    duration_ms: int


def run(request: Request, evidence_dir: Path, executable: Sequence[str] = ("claude",)) -> Result:
    """Run one session. The raw stream goes straight to disk so a timeout keeps what was seen."""
    evidence_dir.mkdir(parents=True, exist_ok=True)
    command = [*executable, *_arguments(request, evidence_dir)]
    stream_path = evidence_dir / "stream.jsonl"
    started = time.monotonic()
    with (
        tempfile.TemporaryDirectory(prefix="work-", ignore_cleanup_errors=True) as workspace,
        stream_path.open("wb") as stdout,
        (evidence_dir / "stderr.txt").open("wb") as stderr,
    ):
        process = subprocess.Popen(
            command,
            cwd=workspace,
            env=session_env(os.environ),
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            start_new_session=sys.platform != "win32",
        )
        try:
            timed_out = not _ended_within(process, request.timeout_s)
            if timed_out:
                _kill_tree(process)
        except BaseException:
            # Ctrl+C: outside Windows the session has a group of its own and would keep running.
            _kill_tree(process)
            raise
    duration_ms = round((time.monotonic() - started) * 1000)
    events = parse_events(stream_path.read_text(encoding="utf-8", errors="replace"))
    return interpret(events, request, timed_out, process.returncode, duration_ms)


def _ended_within(process: subprocess.Popen, timeout_s: float) -> bool:
    """Wait for the session in short steps, so that Ctrl+C is heard at once.

    On Windows one long wait is deaf to it, and a CLI that carries on would hold the command up.
    """
    deadline = time.monotonic() + timeout_s
    while process.poll() is None:
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def version(executable: Sequence[str] = ("claude",)) -> str | None:
    """The CLI version, asked without starting a session. None when the CLI does not answer."""
    try:
        done = subprocess.run(
            [*executable, "--version"],
            env=session_env(os.environ),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    words = done.stdout.split()
    return words[0] if words else None


def session_env(parent: Any) -> dict[str, str]:
    kept = {name: value for name, value in parent.items() if name.upper() in ENV_ALLOWLIST}
    return kept | ENV_FIXED


def parse_events(text: str) -> list[dict[str, Any]]:
    events = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue  # A killed process can leave a half-written last line.
        if isinstance(event, dict):
            events.append(event)
    return events


def interpret(
    events: list[dict[str, Any]], request: Request, timed_out: bool, exit_code: int | None, duration_ms: int
) -> Result:
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), None)
    final = next((e for e in reversed(events) if e.get("type") == "result"), None)
    models = _models(init, events)
    status, error = _classify(init, final, events, models, request, timed_out, exit_code)
    unexpected = [model for model in models if model != request.model]
    return Result(
        status=status,
        error=error,
        output=_answer(final, request) if status is Status.COMPLETED else None,
        submission=_submission(events) if request.schema else _last_text(events),
        tool_events=_tool_events(events, tool_prefix(request.mcp_server)),
        actual_model=(unexpected or models or [None])[0],
        cli_version=init.get("claude_code_version") if init else None,
        duration_ms=duration_ms,
    )


def _classify(init, final, events, models, request, timed_out, exit_code) -> tuple[Status, str | None]:
    version = init.get("claude_code_version") if init else None
    if request.cli_version and version and version != request.cli_version:
        return (
            Status.INTERRUPTED,
            f"the session ran Claude Code {version}, but the batch is frozen at {request.cli_version}",
        )
    account_error = _account_error(final, events)
    if account_error:
        return Status.INTERRUPTED, account_error
    if init and request.mcp_command:
        servers = {server["name"]: server["status"] for server in init.get("mcp_servers", [])}
        status = servers.get(request.mcp_server, "missing")
        if status != "connected":
            return Status.INFRA_ERROR, f"mock server status: {status}"
    unexpected = [model for model in models if model != request.model]
    if unexpected:
        return Status.INFRA_ERROR, f"expected model {request.model}, got {unexpected[0]}"
    if timed_out:
        return Status.TIMEOUT, f"no result after {request.timeout_s:g} s"
    if init is None or final is None:
        return Status.INFRA_ERROR, f"stream ended without a result, exit code {exit_code}"
    subtype = final.get("subtype")
    if subtype == SCHEMA_RETRIES_EXHAUSTED:
        return Status.NO_OUTPUT, "; ".join(final.get("errors") or [subtype])
    if final.get("is_error") or subtype != "success":
        return Status.INFRA_ERROR, f"{subtype}, API status {final.get('api_error_status')}"
    if _answer(final, request) is None:
        return Status.NO_OUTPUT, "finished without an answer"
    return Status.COMPLETED, None


def _answer(final: dict[str, Any], request: Request) -> dict[str, Any] | str | None:
    if request.schema:
        return final.get("structured_output")
    text = final.get("result")
    return text if isinstance(text, str) and text.strip() else None


def _account_error(final: dict[str, Any] | None, events: list[dict[str, Any]]) -> str | None:
    """Only a run that ended in error counts; a retried rate limit that recovered does not."""
    if final is None or not final.get("is_error") or final.get("subtype") == SCHEMA_RETRIES_EXHAUSTED:
        return None
    if final.get("api_error_status") in ACCOUNT_HTTP_STATUSES:
        return f"API status {final['api_error_status']}"
    errors = [e.get("error") for e in events if e.get("type") == "assistant"]
    return next((error for error in errors if error in ACCOUNT_ERRORS), None)


def _models(init: dict[str, Any] | None, events: list[dict[str, Any]]) -> list[str]:
    seen = [init.get("model")] if init else []
    seen += [e["message"].get("model") for e in events if e.get("type") == "assistant"]
    # The CLI writes its own error messages as "<synthetic>"; those are not a model.
    return [model for model in dict.fromkeys(seen) if model and model != "<synthetic>"]


def tool_prefix(server: str) -> str:
    return f"mcp__{server}__"


def _tool_events(events: list[dict[str, Any]], prefix: str) -> tuple[ToolEvent, ...]:
    """Calls to the mock server only. StructuredOutput is how the CLI submits the answer, not a tool."""
    blocks = _blocks(events)
    denied = {b["tool_use_id"]: bool(b.get("is_error")) for b in blocks if b.get("type") == "tool_result"}
    calls = [b for b in blocks if b.get("type") == "tool_use" and b["name"].startswith(prefix)]
    statuses = {None: "NO_RESULT", False: "OK", True: "DENIED"}
    return tuple(
        ToolEvent(call["name"].removeprefix(prefix), call["input"], statuses[denied.get(call["id"])])
        for call in calls
    )


def _submission(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    blocks = [b for b in _blocks(events) if b.get("type") == "tool_use" and b["name"] == "StructuredOutput"]
    return blocks[-1]["input"] if blocks else None


def _last_text(events: list[dict[str, Any]]) -> str | None:
    texts = [b["text"] for b in _blocks(events) if b.get("type") == "text" and b["text"].strip()]
    return texts[-1] if texts else None


def _blocks(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        block
        for event in events
        if event.get("type") in ("assistant", "user") and isinstance(event["message"].get("content"), list)
        for block in event["message"]["content"]
    ]


def mcp_config(server: str, command: Sequence[str]) -> dict[str, Any]:
    """The MCP settings of a session, which start the server with `command`."""
    program, *args = command
    return {"mcpServers": {server: {"command": program, "args": args}}}


def _arguments(request: Request, evidence_dir: Path) -> list[str]:
    arguments = ["-p", request.prompt, "--model", request.model, "--effort", request.effort]
    arguments += ["--system-prompt", request.system_prompt]
    arguments += ["--setting-sources", "", "--disable-slash-commands", "--no-session-persistence"]
    arguments += ["--tools", "", "--strict-mcp-config"]
    if request.mcp_command:
        config_path = evidence_dir / "mcp.json"
        config = mcp_config(request.mcp_server, request.mcp_command)
        config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        arguments += ["--mcp-config", str(config_path)]
        arguments += [
            "--allowedTools",
            ",".join(tool_prefix(request.mcp_server) + tool for tool in request.allowed_tools),
        ]
    if request.schema:
        arguments += ["--json-schema", json.dumps(request.schema, ensure_ascii=False)]
    return [*arguments, "--output-format", "stream-json", "--verbose"]


def _kill_tree(process: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
    else:
        import signal

        os.killpg(process.pid, signal.SIGKILL)
    process.wait()
