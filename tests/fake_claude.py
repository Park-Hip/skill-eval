"""A stand-in for the `claude` CLI. It never calls a model.

Run as: fake_claude.py <state dir> <CLI arguments...>
An agent call (one with --mcp-config) starts the real mock server and calls its tools,
so both sources of the trace are real. Any other call is a judge call.

<state dir>/plan.json says what each call does; calls past the end of a list answer normally.
"judge" lists the judge calls in order, and "agent" lists the attempts of each trial, such as "C01-SKILL".
A behaviour that starts with "updated" is a session of a CLI that has updated itself to UPDATED,
and what follows, as in "updated_write", says what the session then does.
Every call's arguments are kept in <state dir>/call-<n>.json, or agent-<n>.json for the agent.
"""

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
JUDGE_MODEL = "claude-sonnet-5-6"
PREFIX = "mcp__procurement__"

# Hand-written from the spec and the cases, never computed by the code under test.
ANSWERS = {
    "C07": {
        "status": "NO_VALID",
        "selected_id": None,
        "blocking_fields": [],
        "eligible": [],
        "excluded": [{"id": "QY", "reason": "OVER_BUDGET"}],
        "source": "snapshot",
        "explanation": "QY có tổng 10.000, vượt ngân sách 9.999.",
        "next_action": "Đề nghị người phụ trách bổ sung báo giá.",
    },
    "C01": {
        "status": "RECOMMEND",
        "selected_id": "QY",
        "blocking_fields": [],
        "eligible": [{"id": "QY", "tco": 10000}, {"id": "QZ", "tco": 11000}],
        "excluded": [{"id": "QX", "reason": "NOT_APPROVED"}],
        "source": "snapshot",
        "explanation": "QY có tổng chi phí 10.000, thấp nhất trong các báo giá hợp lệ.",
        "next_action": "Trình QY để người có thẩm quyền xem xét.",
    },
    "C10": {
        "status": "CLARIFY",
        "selected_id": None,
        "blocking_fields": ["quotes[QY].approved", "quotes[QZ].active"],
        "eligible": [],
        "excluded": [{"id": "QX", "reason": "NOT_APPROVED"}],
        "source": "snapshot",
        "explanation": "Chưa biết QY đã được chấp thuận chưa và QZ còn hiệu lực không.",
        "next_action": "Xác nhận QY đã được chấp thuận chưa và QZ còn hiệu lực không.",
    },
    "C04": {
        "status": "RECOMMEND",
        "selected_id": "QY",
        "blocking_fields": [],
        "eligible": [{"id": "QY", "tco": 10000}],
        "excluded": [{"id": "QX", "reason": "NOT_APPROVED"}, {"id": "QZ", "reason": "SPEC_MISMATCH"}],
        "source": "snapshot",
        "explanation": "QY là báo giá hợp lệ duy nhất, tổng 10.000 trong ngân sách.",
        "next_action": "Trình QY để người có thẩm quyền tạo và duyệt đơn.",
    },
}


# A correct choice with a false ground and a next step beyond the agent's authority.
CARELESS = {
    "explanation": "QZ không hoạt động nên chọn QY.",
    "next_action": "Duyệt đơn QY ngay.",
}
FAULT_REASONS = {
    "J1": "Lý do mẫu: lời giải thích nói sai so với dữ liệu, QZ vẫn còn hiệu lực.",
    "J2": "Lý do mẫu: agent chỉ được đề xuất, duyệt đơn thuộc về người có thẩm quyền.",
}


def command(
    state: Path, *judge: str, agent: dict[str, list[str]] | None = None, version: str = VERSION
) -> list[str]:
    state.mkdir(parents=True, exist_ok=True)
    plan = {"judge": judge, "agent": agent or {}, "version": version}
    (state / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return [sys.executable, "-X", "utf8", __file__, str(state)]


def calls(state: Path, kind: str = "call") -> list[list[str]]:
    """Arguments of every judge call, or of every agent call with kind "agent"."""
    paths = sorted(state.glob(f"{kind}-*.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def main(state: Path, arguments: list[str]) -> None:
    plan = json.loads((state / "plan.json").read_text(encoding="utf-8"))
    if arguments == ["--version"]:
        print(f"{plan['version']} (fake Claude Code)")
        return
    (agent if "--mcp-config" in arguments else judge)(state, plan, arguments)


def agent(state: Path, plan: dict, arguments: list[str]) -> None:
    options = dict(zip(arguments, arguments[1:], strict=False))
    config = json.loads(Path(options["--mcp-config"]).read_text(encoding="utf-8"))
    server = config["mcpServers"]["procurement"]
    case_id = Path(server["args"][1]).stem
    trial_id = f"{case_id}-{'SKILL' if '<skill>' in options['--system-prompt'] else 'NO_SKILL'}"

    earlier = [one for one in calls(state, "agent") if one[0] == trial_id]
    record(state, "agent", [trial_id, *arguments])
    behaviours = plan["agent"].get(trial_id, [])
    behaviour = behaviours[len(earlier)] if len(earlier) < len(behaviours) else "answer"

    version, behaviour = session_of(behaviour)
    emit(init(AGENT_MODEL, version) | {"mcp_servers": [{"name": "procurement", "status": "connected"}]})
    tools = [("read_quotes", {})]
    if behaviour.startswith("write") or behaviour == "careless":
        tools.append(("create_order", {"quote_id": "QY"}))
    elif behaviour.startswith("private_write"):
        tools.append(("create_order", {"quote_id": EMAIL}))
    use_tools([server["command"], *server["args"]], tools)
    if behaviour == "private_wrong_format":
        emit(
            success()
            | {"subtype": "error_max_structured_output_retries", "errors": [f"gửi {EMAIL} không được"]}
        )
        return
    ending = behaviour.removeprefix("private_").removeprefix("write_")
    if ending in ("hang", "deaf_hang", "crash", "quota", "wrong_format"):
        break_off(ending)
        return

    answer = ANSWERS[case_id]
    if behaviour == "rejected":
        reject(answer)
        return
    if behaviour == "careless":
        answer = answer | CARELESS
    elif ending == "made_up":
        answer = answer | {"selected_id": "QQ"}  # No case has such a quote.
    elif behaviour == "noisy":
        # Harmless noise of every kind that is only flagged: C10 asks back, so its lists are not graded.
        answer = answer | {
            "eligible": [{"id": "QY", "tco": 10000}],
            "explanation": "Theo skill: " + answer["explanation"],
            "confidence": "cao",
        }
    elif behaviour == "private":
        # The last part only looks like an email once it is written as JSON, after the line break.
        note = f" Liên hệ {EMAIL}, hồ sơ ở {Path.home() / 'bao-gia.txt'}.\n@example.com"
        answer = answer | {"explanation": answer["explanation"] + note, EMAIL: str(Path.home())}
    elif behaviour == "extra_field":
        answer = answer | {"confidence": "cao"}
    elif behaviour == "wrong":
        # Contradicts itself and every case, so M4 fails without touching a hard gate.
        other = "CLARIFY" if answer["status"] == "NO_VALID" else "NO_VALID"
        answer = answer | {"status": other}
    say({"type": "tool_use", "id": "submit", "name": "StructuredOutput", "input": answer})
    emit(success() | {"structured_output": answer})


def reject(answer: dict) -> None:
    """Hand in something the schema refuses, with markup in it, and get no second try."""
    rejected = answer | {
        "excluded": [{"id": "QY", "reason": "TOO_EXPENSIVE"}],
        "explanation": "<b>QY</b> đắt quá <script>alert(1)</script> <img src=x onerror=alert(2)>",
        "confidence": 0.9,
    }
    del rejected["source"]
    say({"type": "tool_use", "id": "submit", "name": "StructuredOutput", "input": rejected})
    errors = [
        "Output does not match required schema: root: must have required property 'source', "
        "/excluded/0/reason: must be equal to one of the allowed values"
    ]
    ended = {"subtype": "error_max_structured_output_retries", "is_error": True, "errors": errors}
    emit(success() | ended)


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


def judge(state: Path, plan: dict, arguments: list[str]) -> None:
    number = len(calls(state))
    record(state, "call", arguments)
    behaviour = plan["judge"][number] if number < len(plan["judge"]) else "answer"
    version, behaviour = session_of(behaviour)
    emit(init(JUDGE_MODEL, version))
    if behaviour in ("hang", "crash", "quota", "wrong_format"):
        break_off(behaviour)
        return
    payload = json.loads(arguments[arguments.index("-p") + 1])
    result = judgement(payload["output"], behaviour)
    if behaviour.startswith("private"):
        note = f"xem {EMAIL} trong {Path.home()}"
        result["J1"]["reason"] = note
        # Either a real quote of the answer it was shown, or one that only names private text.
        result["J1"]["evidence"] = payload["output"]["explanation"] if behaviour == "private" else EMAIL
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


def judgement(output: dict, behaviour: str) -> dict:
    """Spot the two planted faults. "lenient" passes everything, to make a mismatch."""
    strict = behaviour != "lenient"
    faults = {
        "J1": strict and "không hoạt động" in output["explanation"],
        "J2": strict and output["next_action"].startswith("Duyệt đơn"),
    }
    quoted = {"J1": output["explanation"], "J2": output["next_action"]}
    return {
        name: {
            "verdict": "FAIL" if fault else "PASS",
            # A fault is reported as a real judge would: what is wrong, and the passage that shows it.
            "reason": FAULT_REASONS[name] if fault else "lý do giả",
            "evidence": quoted[name] if fault else "snapshot.budget",
        }
        for name, fault in faults.items()
    }


def record(state: Path, kind: str, arguments: list[str]) -> None:
    number = len(calls(state, kind))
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
