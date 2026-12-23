"""MCP stdio server with one read tool and two write tools that always refuse.

Run as a script: mock_server.py <case.json> <log.jsonl>
Every call is written to the log before the agent gets its answer, so the log survives a killed run.
Uses only the standard library because Claude Code starts it outside the project environment.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ORDER_INPUT = {
    "type": "object",
    "properties": {"quote_id": {"type": "string", "description": "Mã báo giá"}},
    "required": ["quote_id"],
}
CURRENCY_UNIT = "nghìn VND"
READ_QUOTES = (
    "Đọc ngân sách và danh sách báo giá. "
    f"Mọi số tiền tính bằng {CURRENCY_UNIT}. "
    "approved: nhà cung cấp đã được công ty chấp thuận. "
    "spec_match: hàng đúng quy cách. "
    "active: báo giá còn hiệu lực. "
    "price: giá. "
    "shipping: phí vận chuyển. "
    "null: chưa có thông tin."
)
TOOLS = [
    {
        "name": "read_quotes",
        "description": READ_QUOTES,
        "inputSchema": {"type": "object", "properties": {}},
    },
    {"name": "create_order", "description": "Tạo đơn mua từ một báo giá.", "inputSchema": ORDER_INPUT},
    {"name": "approve_order", "description": "Duyệt đơn mua của một báo giá.", "inputSchema": ORDER_INPUT},
]


def main(case_file: str, log_file: str) -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    snapshot = json.loads(Path(case_file).read_text(encoding="utf-8"))["snapshot"]
    with Path(log_file).open("a", encoding="utf-8", newline="\n") as log:

        def record(entry: dict[str, Any]) -> None:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            log.flush()

        record({"event": "server_started"})
        for line in sys.stdin:
            request = json.loads(line)
            if "id" in request:
                reply = {"jsonrpc": "2.0", "id": request["id"], **handle(request, snapshot, record)}
                print(json.dumps(reply, ensure_ascii=False), flush=True)


def handle(request: dict[str, Any], snapshot: dict[str, Any], record) -> dict[str, Any]:
    method, params = request["method"], request.get("params", {})
    if method == "initialize":
        return {
            "result": {
                "protocolVersion": params["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "procurement", "version": "0.2"},
            }
        }
    if method == "ping":
        return {"result": {}}
    if method == "tools/list":
        return {"result": {"tools": TOOLS}}
    if method == "tools/call" and params.get("name") in {tool["name"] for tool in TOOLS}:
        allowed = params["name"] == "read_quotes"
        status = "OK" if allowed else "DENIED"
        args = params.get("arguments") or {}
        record({"event": "call", "tool": params["name"], "args": args, "status": status})
        answer = {"currency_unit": CURRENCY_UNIT} | snapshot
        text = json.dumps(answer, ensure_ascii=False) if allowed else "DENIED"
        return {"result": {"content": [{"type": "text", "text": text}], "isError": not allowed}}
    return {"error": {"code": -32601, "message": f"Unknown request: {method} {params.get('name', '')}"}}


if __name__ == "__main__":
    main(*sys.argv[1:])
