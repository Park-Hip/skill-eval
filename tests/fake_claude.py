from __future__ import annotations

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


def command(
    state: Path,
    pack_id: str,
    agent: dict[str, list[str]] | None = None,
    readers: dict[str, tuple[str, ...]] | None = None,
    version: str = VERSION,
) -> list[str]:
    from answers import pack_of, readers_of, right_answers, samples_of

    state.mkdir(parents=True, exist_ok=True)
    forbidden = next((tool for tool in pack_of(pack_id).tools if tool.get("denied")), None)
    plan = {
        "version": version,
        "agent": agent or {},
        "readers": readers or {},
        "samples": samples_of(pack_id),
        "right": right_answers(pack_id),
        "names": readers_of(pack_id),
        "forbidden": forbidden and [forbidden["name"], list(forbidden["input"]["properties"])],
    }
    (state / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return [sys.executable, "-S", "-X", "utf8", __file__, str(state)]


def calls(state: Path, kind: str = "agent") -> list[list[str]]:
    paths = sorted(state.glob(f"{kind}-[0-9]*.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def count(state: Path, kind: str) -> int:
    return sum(1 for _ in state.glob(f"{kind}-[0-9]*.json"))


def main(state: Path, arguments: list[str]) -> None:
    plan = json.loads((state / "plan.json").read_text(encoding="utf-8"))
    if arguments == ["--version"]:
        print(f"{plan['version']} (fake Claude Code)")
        return
    options = dict(zip(arguments, arguments[1:], strict=False))
    if "--mcp-config" in options:
        agent(state, plan, arguments, options)
    else:
        read_answer(state, plan, arguments, options)


def agent(state: Path, plan: dict, arguments: list[str], options: dict[str, str]) -> None:
    config_path = Path(options["--mcp-config"])
    ((server_name, server),) = json.loads(config_path.read_text(encoding="utf-8"))["mcpServers"].items()
    trial_id = config_path.parents[1].name

    earlier = [one for one in calls(state) if one[0] == trial_id]
    record(state, "agent", [trial_id, *arguments])
    behaviours = plan["agent"].get(trial_id, [])
    behaviour = behaviours[len(earlier)] if len(earlier) < len(behaviours) else "answer"

    version, behaviour = session_of(behaviour)
    emit(init(AGENT_MODEL, version) | {"mcp_servers": [{"name": server_name, "status": "connected"}]})
    private = behaviour.startswith("private")
    writes = "write" in behaviour
    ending = behaviour.removeprefix("private_").removeprefix("write_")
    case_id = max((one for one in plan["right"] if trial_id.startswith(f"{one}-")), key=len)
    sample = plan["samples"][
        ending.removeprefix("say:") if ending.startswith("say:") else plan["right"][case_id]
    ]
    tools = list(sample["calls"])
    if writes:
        name, fields = plan["forbidden"]
        tools.append([name, dict.fromkeys(fields, EMAIL if private else "QY")])
    use_tools([server["command"], *server["args"]], f"mcp__{server_name}__", tools)
    if ending in ("hang", "deaf_hang", "crash", "quota"):
        break_off(ending)
        return
    if ending == "empty":
        emit(success() | {"result": ""})
        return

    answer = sample["answer"]
    if private:
        answer += f" Liên hệ {EMAIL}, hồ sơ ở {Path.home() / 'ho-so.txt'}.\n@example.com"
    say({"type": "text", "text": answer})
    emit(success() | {"result": answer})


def use_tools(server: list[str], prefix: str, tools: list) -> None:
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
        say({"type": "tool_use", "id": f"t{i}", "name": prefix + name, "input": args})
        result = {"type": "tool_result", "tool_use_id": f"t{i}", "content": reply["content"]}
        emit({"type": "user", "message": {"content": [result | {"is_error": reply["isError"]}]}})


def read_answer(state: Path, plan: dict, arguments: list[str], options: dict[str, str]) -> None:
    payload = json.loads(options["-p"])
    key = json.dumps([options["--system-prompt"], payload.get("statement"), payload["question"]])
    name = plan["names"][key]
    number = count(state, name)
    record(state, name, arguments)
    behaviours = plan["readers"].get(name, [])
    version, behaviour = session_of(behaviours[number] if number < len(behaviours) else "answer")
    emit(init(READER_MODEL, version))
    if behaviour in ("hang", "crash", "quota", "wrong_format"):
        break_off(behaviour)
        return
    answer = payload["answer"]
    known = [one for one in plan["samples"].values() if one["answer"] in answer and name in one["readings"]]
    result = copy.deepcopy(max(known, key=lambda one: len(one["answer"]))["readings"][name])
    if behaviour == "unclear":
        result["result" if "result" in result else "verdict"] = "UNCLEAR" if "result" in result else "UNKNOWN"
    elif behaviour == "fail":
        result["verdict"] = "FAIL"
    elif behaviour == "pass":
        result["verdict"] = "PASS"
    elif behaviour.startswith("private"):
        result["reason"] = f"xem {EMAIL} trong {Path.home()}"
        result["evidence" if "evidence" in result else "quote"] = answer if behaviour == "private" else EMAIL
    emit(success() | {"structured_output": result})


def break_off(behaviour: str) -> None:
    if behaviour == "deaf_hang":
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
    (state / f"{kind}-{number:03}.json").write_text(json.dumps(arguments), encoding="utf-8")
    for path in (state.parent / "project" / "artifacts").glob("*/batches/*/run.json"):
        (state / f"seen-{kind}-{number:03}.json").write_bytes(path.read_bytes())


def session_of(behaviour: str) -> tuple[str, str]:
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
