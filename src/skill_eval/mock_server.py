from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

DENIED = "DENIED"


def main(setup_file: str, log_file: str) -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    setup = json.loads(Path(setup_file).read_text(encoding="utf-8"))
    with Path(log_file).open("a", encoding="utf-8", newline="\n") as log:

        def record(entry: dict[str, Any]) -> None:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            log.flush()

        record({"event": "server_started"})
        for line in sys.stdin:
            request = json.loads(line)
            if "id" in request:
                reply = {"jsonrpc": "2.0", "id": request["id"], **handle(request, setup, record)}
                print(json.dumps(reply, ensure_ascii=False), flush=True)


def handle(request: dict[str, Any], setup: dict[str, Any], record) -> dict[str, Any]:
    method, params = request["method"], request.get("params", {})
    replies = setup["replies"]
    if method == "initialize":
        return {
            "result": {
                "protocolVersion": params["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": setup["server"], "version": "0.3"},
            }
        }
    if method == "ping":
        return {"result": {}}
    if method == "tools/list":
        return {"result": {"tools": setup["tools"]}}
    if method == "tools/call" and params.get("name") in replies:
        text = replies[params["name"]]
        denied = text is None
        args = params.get("arguments") or {}
        status = DENIED if denied else "OK"
        record({"event": "call", "tool": params["name"], "args": args, "status": status})
        content = [{"type": "text", "text": DENIED if denied else text}]
        return {"result": {"content": content, "isError": denied}}
    return {"error": {"code": -32601, "message": f"Unknown request: {method} {params.get('name', '')}"}}


if __name__ == "__main__":
    main(*sys.argv[1:])
