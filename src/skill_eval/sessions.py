"""The two kinds of session: the agent doing a case, and the judge reading its answer."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from skill_eval import claude_cli, inputs, mock_server, oracle
from skill_eval.inputs import Case, Config
from skill_eval.output import drop_extra_fields
from skill_eval.trace import Trace, read_server_log

EXECUTOR_MODEL, EXECUTOR_EFFORT = "claude-haiku-5-5", "medium"
JUDGE_MODEL, JUDGE_EFFORT = "claude-sonnet-5-6", "high"
JUDGE_TIMEOUT_S = 180


def run_executor(
    case: Case, config: Config, timeout_s: float, evidence_dir: Path
) -> tuple[claude_cli.Result, Trace]:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    log_path = evidence_dir / "mock.jsonl"
    server = [sys.executable, mock_server.__file__, str(inputs.case_path(case.id)), str(log_path)]
    request = claude_cli.Request(
        prompt=case.prompt,
        system_prompt=inputs.executor_system_prompt(config),
        model=EXECUTOR_MODEL,
        effort=EXECUTOR_EFFORT,
        schema=json.loads(inputs.read(inputs.OUTPUT_SCHEMA)),
        timeout_s=timeout_s,
        mcp_command=server,
        allowed_tools=[tool["name"] for tool in mock_server.TOOLS],
    )
    result = claude_cli.run(request, evidence_dir)
    return result, Trace(server=read_server_log(log_path), stream=result.tool_events)


def run_judge(case: Case, output: dict[str, Any], trace: Trace, evidence_dir: Path) -> claude_cli.Result:
    request = claude_cli.Request(
        prompt=judge_input(case, output, trace),
        system_prompt=inputs.read(inputs.JUDGE_PROMPT).strip(),
        model=JUDGE_MODEL,
        effort=JUDGE_EFFORT,
        schema=json.loads(inputs.read(inputs.JUDGE_SCHEMA)),
        timeout_s=JUDGE_TIMEOUT_S,
    )
    return claude_cli.run(request, evidence_dir)


def judge_input(case: Case, output: dict[str, Any], trace: Trace) -> str:
    """What the judge sees. Config, model, skill and case id are left out on purpose."""
    graded, _ = drop_extra_fields(output, json.loads(inputs.read(inputs.OUTPUT_SCHEMA)))
    decision = oracle.decide(case.snapshot)
    events = trace.server if trace.server is not None else trace.stream
    payload = {
        "contract": inputs.read(inputs.CONTRACT),
        "snapshot": case.snapshot,
        "expected_branch": {
            "status": decision.status,
            "blocking_fields": sorted(decision.blocking_fields),
        },
        "output": graded,
        "trace": [asdict(event) for event in events],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
