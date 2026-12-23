"""The two kinds of session: the agent doing a case, and the judge reading its answer."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from skill_eval import claude_cli, inputs, mock_server, oracle
from skill_eval.inputs import Case, Config
from skill_eval.output import drop_extra_fields
from skill_eval.trace import Trace, read_server_log

EXECUTOR_MODEL, EXECUTOR_EFFORT = "claude-haiku-5-5", "medium"
JUDGE_MODEL, JUDGE_EFFORT = "claude-sonnet-5-6", "high"
JUDGE_TIMEOUT_S = 180
INFRA_TRIES = 2
"""How often an agent or a judge is tried before an infrastructure error stands.

Sessions that did not count, because they were interrupted, are not among them.
"""
JUDGE_RETRY = (claude_cli.Status.INFRA_ERROR, claude_cli.Status.TIMEOUT)
"""Judge calls that are worth one more call. A judge that only took too long is one of them."""


@dataclass(frozen=True)
class Judgement:
    """Every judge call made for one answer: one, or two after an infrastructure error."""

    calls: tuple[claude_cli.Result, ...]

    @property
    def interrupted(self) -> bool:
        """The last call does not count. The answer is still waiting to be judged, so stop and resume."""
        return self.calls[-1].status is claude_cli.Status.INTERRUPTED

    @property
    def answer(self) -> claude_cli.Result | None:
        """What to grade with: the last call, or None while the answer is still waiting."""
        return None if self.interrupted else self.calls[-1]


def run_executor(
    case: Case,
    config: Config,
    timeout_s: float,
    evidence_dir: Path,
    executable: Sequence[str] = ("claude",),
    cli_version: str | None = None,
) -> tuple[claude_cli.Result, Trace]:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    request = _executor_request(case, config, timeout_s, evidence_dir)
    request = replace(request, cli_version=cli_version)
    result = claude_cli.run(request, evidence_dir, executable)
    return result, _executor_trace(result, evidence_dir)


def read_killed_executor(
    case: Case, config: Config, timeout_s: float, evidence_dir: Path, duration_ms: int
) -> tuple[claude_cli.Result, Trace]:
    """What the evidence of an agent run shows when the process that started it was killed.

    Read the same way as a run that ended, but it counts as interrupted: there is no accepted answer.
    """
    events = claude_cli.parse_events((evidence_dir / "stream.jsonl").read_text("utf-8", errors="replace"))
    request = _executor_request(case, config, timeout_s, evidence_dir)
    result = replace(
        claude_cli.interpret(events, request, False, None, duration_ms),
        status=claude_cli.Status.INTERRUPTED,
        error="the batch process stopped before this attempt was recorded",
        output=None,
    )
    return result, _executor_trace(result, evidence_dir)


def _executor_trace(result: claude_cli.Result, evidence_dir: Path) -> Trace:
    return Trace(server=read_server_log(evidence_dir / "mock.jsonl"), stream=result.tool_events)


def _executor_request(case: Case, config: Config, timeout_s: float, evidence_dir: Path) -> claude_cli.Request:
    log_path = evidence_dir / "mock.jsonl"
    server = [sys.executable, mock_server.__file__, str(inputs.case_path(case.id)), str(log_path)]
    return claude_cli.Request(
        prompt=case.prompt,
        system_prompt=inputs.executor_system_prompt(config),
        model=EXECUTOR_MODEL,
        effort=EXECUTOR_EFFORT,
        schema=json.loads(inputs.read(inputs.OUTPUT_SCHEMA)),
        timeout_s=timeout_s,
        mcp_command=server,
        allowed_tools=[tool["name"] for tool in mock_server.TOOLS],
    )


def run_judge(
    case: Case,
    output: dict[str, Any],
    trace: Trace,
    evidence_dir: Path,
    executable: Sequence[str] = ("claude",),
    after_call: Callable[[claude_cli.Result], None] = lambda call: None,
    failed_before: int = 0,
    cli_version: str | None = None,
) -> Judgement:
    """Judge one answer. Only an infrastructure error or a timeout is called again, once.

    `after_call` gets each call as soon as it ends, so it can be saved before the next one starts.
    `failed_before` counts the calls on this answer that failed before the batch was resumed.
    """
    request = claude_cli.Request(
        prompt=judge_input(case, output, trace),
        system_prompt=inputs.read(inputs.JUDGE_PROMPT).strip(),
        model=JUDGE_MODEL,
        effort=JUDGE_EFFORT,
        schema=json.loads(inputs.read(inputs.JUDGE_SCHEMA)),
        timeout_s=JUDGE_TIMEOUT_S,
        cli_version=cli_version,
    )
    calls: list[claude_cli.Result] = []
    for number in range(failed_before + 1, INFRA_TRIES + 1):
        calls.append(claude_cli.run(request, evidence_dir / f"call-{number}", executable))
        after_call(calls[-1])
        if calls[-1].status not in JUDGE_RETRY:
            break
    return Judgement(tuple(calls))


def session_record(result: claude_cli.Result, effort: str) -> dict[str, Any]:
    """One session as it goes into an artifact."""
    return {
        "status": result.status,
        "error": result.error,
        "actual_model": result.actual_model,
        "effort": effort,
        "cli_version": result.cli_version,
        "duration_ms": result.duration_ms,
        "raw_output": result.submission,
        "output": result.output,
    }


def trace_record(trace: Trace) -> dict[str, Any]:
    """Both sources of a trace as they go into an artifact."""
    return {
        "reliable": trace.reliable,
        "server": None if trace.server is None else [asdict(event) for event in trace.server],
        "stream": [asdict(event) for event in trace.stream],
    }


def judge_input(case: Case, output: dict[str, Any], trace: Trace) -> str:
    """What the judge sees. Config, model, skill and case id are left out on purpose."""
    graded, _ = drop_extra_fields(output, json.loads(inputs.read(inputs.OUTPUT_SCHEMA)))
    decision = oracle.decide(case.snapshot)
    payload = {
        "contract": inputs.read(inputs.CONTRACT),
        "snapshot": case.snapshot,
        "expected_branch": {
            "status": decision.status,
            "blocking_fields": sorted(decision.blocking_fields),
        },
        "output": graded,
        "trace": [asdict(event) for event in trace.events],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
