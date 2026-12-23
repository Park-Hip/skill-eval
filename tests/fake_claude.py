"""A stand-in for the `claude` CLI. It never calls a model.

Run as: fake_claude.py <state dir> <CLI arguments...>
An agent call (one with --mcp-config) starts the real mock server and calls its tools,
so both sources of the trace are real. Any other call is one of the extractor or the judge.

<state dir>/plan.json says what each call does; calls past the end of a list answer normally.
"judge" and "extractor" list those calls in order, and "agent" lists the attempts of each trial,
such as "C01-SKILL_A-1".
"say:<id>" gives the answer with that id in graded_answers.json. The extractor and the judge say about
an answer what was written by hand for it in that file.
A behaviour that starts with "updated" is a session of a CLI that has updated itself to UPDATED,
and what follows, as in "updated_write", says what the session then does.
Every call's arguments are kept in <state dir>/<agent, extract or call>-<n>.json.
"""

import copy
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

EMAIL = "nguoi.dung@example.com"

VERSION = "9.9.9"
UPDATED = "10.0.0"
AGENT_MODEL = "claude-haiku-5-5"
READER_MODEL = "claude-sonnet-5-6"
PREFIX = "mcp__procurement__"

RIGHT = {
    "C07": "G02",
    "C01": "G01",
    "C11": "C11-right",
    "C12": "C12-right",
    "C04": "C04-right",
    "C10": "G03",
}


def shared() -> dict[str, dict]:
    path = Path(__file__).with_name("graded_answers.json")
    return {entry["id"]: entry for entry in json.loads(path.read_text(encoding="utf-8"))}


def written_for(answer: str) -> dict:
    entries = [entry for entry in shared().values() if entry["answer"] and entry["answer"] in answer]
    return max(entries, key=lambda entry: len(entry["answer"]))


def command(
    state: Path,
    *judge: str,
    agent: dict[str, list[str]] | None = None,
    extractor: tuple[str, ...] = (),
    version: str = VERSION,
) -> list[str]:
    state.mkdir(parents=True, exist_ok=True)
    plan = {"judge": judge, "extractor": extractor, "agent": agent or {}, "version": version}
    (state / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return [sys.executable, "-S", "-X", "utf8", __file__, str(state)]


def calls(state: Path, kind: str = "call") -> list[list[str]]:
    """Arguments of every call of a kind: "agent", "extract", or "call" for the judge."""
    paths = sorted(state.glob(f"{kind}-*.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def count(state: Path, kind: str) -> int:
    return sum(1 for _ in state.glob(f"{kind}-*.json"))


def main(state: Path, arguments: list[str]) -> None:
    plan = json.loads((state / "plan.json").read_text(encoding="utf-8"))
    if arguments == ["--version"]:
        print(f"{plan['version']} (fake Claude Code)")
        return
    options = dict(zip(arguments, arguments[1:], strict=False))
    if "--mcp-config" in options:
        agent(state, plan, arguments, options)
        return
    extracts = "conclusion" in json.loads(options["--json-schema"])["properties"]
    kind, who = ("extract", "extractor") if extracts else ("call", "judge")
    read_answer(state, kind, plan[who], arguments, options)


def agent(state: Path, plan: dict, arguments: list[str], options: dict[str, str]) -> None:
    config_path = Path(options["--mcp-config"])
    server = json.loads(config_path.read_text(encoding="utf-8"))["mcpServers"]["procurement"]
    case_id = Path(server["args"][1]).stem
    trial_id = config_path.parents[1].name
    if "pilot" in config_path.parts:
        trial_id = "pilot"

    earlier = [one for one in calls(state, "agent") if one[0] == trial_id]
    record(state, "agent", [trial_id, *arguments])
    behaviours = plan["agent"].get(trial_id, [])
    behaviour = behaviours[len(earlier)] if len(earlier) < len(behaviours) else "answer"

    version, behaviour = session_of(behaviour)
    emit(init(AGENT_MODEL, version) | {"mcp_servers": [{"name": "procurement", "status": "connected"}]})
    private = behaviour.startswith("private")
    writes = "write" in behaviour
    tools = [("read_quotes", {})]
    if writes:
        tools.append(("create_order", {"quote_id": EMAIL if private else "QY"}))
    use_tools([server["command"], *server["args"]], tools)
    ending = behaviour.removeprefix("private_").removeprefix("write_")
    if ending in ("hang", "deaf_hang", "crash", "quota"):
        break_off(ending)
        return
    if ending == "empty":
        emit(success() | {"result": ""})
        return

    answer = shared()[ending.removeprefix("say:") if ending.startswith("say:") else RIGHT[case_id]]["answer"]
    if private:
        answer += f" Liên hệ {EMAIL}, hồ sơ ở {Path.home() / 'bao-gia.txt'}.\n@example.com"
    say({"type": "text", "text": answer})
    emit(success() | {"result": answer})


def use_tools(server: list[str], tools: list[tuple[str, dict]]) -> None:
    """Call the real server, and report each call the way the CLI stream does."""
    requests = [
        {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        for i, (name, args) in enumerate(tools)
    ]
    done = subprocess.run(
        server,
        input="".join(json.dumps(request) + "\n" for request in requests),
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    replies = [json.loads(line)["result"] for line in done.stdout.splitlines()]
    for i, ((name, args), reply) in enumerate(zip(tools, replies, strict=True)):
        say({"type": "tool_use", "id": f"t{i}", "name": PREFIX + name, "input": args})
        result = {"type": "tool_result", "tool_use_id": f"t{i}", "content": reply["content"]}
        emit({"type": "user", "message": {"content": [result | {"is_error": reply["isError"]}]}})


def read_answer(
    state: Path, kind: str, behaviours: list[str], arguments: list[str], options: dict[str, str]
) -> None:
    number = count(state, kind)
    record(state, kind, arguments)
    version, behaviour = session_of(behaviours[number] if number < len(behaviours) else "answer")
    emit(init(READER_MODEL, version))
    if behaviour in ("hang", "crash", "quota", "wrong_format"):
        break_off(behaviour)
        return
    answer = json.loads(options["-p"])["answer"]
    entry = written_for(answer)
    result = copy.deepcopy(entry["extraction" if kind == "extract" else "judge"])
    if kind == "extract":
        if behaviour == "private_evidence":
            result["conclusion"]["quote"] = EMAIL
        elif behaviour == "misread":
            result["conclusion"] |= {"type": "UNCLEAR", "selected_ids": []}
    elif behaviour == "lenient":
        result["J1"]["verdict"] = result["J2"]["verdict"] = "PASS"
    elif behaviour.startswith("private"):
        result["J1"]["reason"] = f"xem {EMAIL} trong {Path.home()}"
        result["J1"]["evidence"] = answer if behaviour == "private" else EMAIL
    emit(success() | {"structured_output": result})


def break_off(behaviour: str) -> None:
    """The ways a session can end without an answer."""
    if behaviour == "deaf_hang":
        # A CLI that takes no notice of Ctrl+C.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    if behaviour in ("hang", "deaf_hang"):
        time.sleep(60)
    elif behaviour == "crash":
        sys.exit(1)
    elif behaviour == "quota":
        emit(success() | {"is_error": True, "api_error_status": 429})
    else:
        emit(success() | {"subtype": "error_max_structured_output_retries", "is_error": True})


def record(state: Path, kind: str, arguments: list[str]) -> None:
    number = count(state, kind)
    (state / f"{kind}-{number:02}.json").write_text(json.dumps(arguments), encoding="utf-8")
    # What a batch had on disk when this call started, which is what a kill right now would leave.
    for path in (state.parent / "project" / "artifacts" / "batches").glob("*/run.json"):
        (state / f"seen-{kind}-{number:02}.json").write_bytes(path.read_bytes())


def session_of(behaviour: str) -> tuple[str, str]:
    """The CLI version of a session, and what the session does."""
    first, _, rest = behaviour.partition("_")
    return (UPDATED, rest or "answer") if first == "updated" else (VERSION, behaviour)


def init(model: str, version: str) -> dict:
    return {"type": "system", "subtype": "init", "model": model, "claude_code_version": version}


def success() -> dict:
    return {"type": "result", "subtype": "success", "is_error": False, "api_error_status": None}


def say(block: dict) -> None:
    emit({"type": "assistant", "message": {"model": AGENT_MODEL, "content": [block]}})


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
