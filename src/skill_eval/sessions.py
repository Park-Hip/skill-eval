from __future__ import annotations

import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from skill_eval import claude_cli, mock_server
from skill_eval.packs import Case, Pack
from skill_eval.readers import Reader
from skill_eval.trace import Trace, read_server_log

EXECUTOR_MODEL, EXECUTOR_EFFORT = "claude-haiku-5-5", "medium"
GRADER_MODEL, GRADER_EFFORT = "claude-sonnet-5-6", "high"
GRADER_TIMEOUT_S = 180
INFRA_TRIES = 2
READER_RETRY = (claude_cli.Status.INFRA_ERROR, claude_cli.Status.TIMEOUT)


@dataclass(frozen=True)
class Reading:
    calls: tuple[claude_cli.Result, ...]

    @property
    def interrupted(self) -> bool:
        return self.calls[-1].status is claude_cli.Status.INTERRUPTED

    @property
    def answer(self) -> claude_cli.Result | None:
        return None if self.interrupted else self.calls[-1]


def run_executor(
    pack: Pack,
    case: Case,
    way_id: str,
    timeout_s: float,
    evidence_dir: Path,
    executable: Sequence[str] = ("claude",),
    cli_version: str | None = None,
) -> tuple[claude_cli.Result, Trace]:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    request = _executor_request(pack, case, way_id, timeout_s, evidence_dir)
    request = replace(request, cli_version=cli_version)
    result = claude_cli.run(request, evidence_dir, executable)
    return result, _executor_trace(result, evidence_dir)


def read_killed_executor(
    pack: Pack, case: Case, way_id: str, timeout_s: float, evidence_dir: Path, duration_ms: int
) -> tuple[claude_cli.Result, Trace]:
    events = claude_cli.parse_events((evidence_dir / "stream.jsonl").read_text("utf-8", errors="replace"))
    request = _executor_request(pack, case, way_id, timeout_s, evidence_dir)
    result = replace(
        claude_cli.interpret(events, request, False, None, duration_ms),
        status=claude_cli.Status.INTERRUPTED,
        error="the batch process stopped before this attempt was recorded",
        output=None,
    )
    return result, _executor_trace(result, evidence_dir)


def _executor_trace(result: claude_cli.Result, evidence_dir: Path) -> Trace:
    return Trace(server=read_server_log(evidence_dir / "mock.jsonl"), stream=result.tool_events)


def _executor_request(
    pack: Pack, case: Case, way_id: str, timeout_s: float, evidence_dir: Path
) -> claude_cli.Request:
    return claude_cli.Request(
        prompt=case.prompt,
        system_prompt=pack.agent_prompt(way_id),
        model=EXECUTOR_MODEL,
        effort=EXECUTOR_EFFORT,
        schema=None,
        timeout_s=timeout_s,
        mcp_command=server_command(pack, case, evidence_dir),
        mcp_server=pack.server,
        allowed_tools=[tool["name"] for tool in pack.tools],
    )


def server_command(pack: Pack, case: Case, folder: Path) -> list[str]:
    setup = folder / "tools.json"
    setup.write_text(json.dumps(pack.server_setup(case), ensure_ascii=False), encoding="utf-8")
    return [sys.executable, mock_server.__file__, str(setup), str(folder / "mock.jsonl")]


def run_reader(
    reader: Reader,
    evidence_dir: Path,
    executable: Sequence[str] = ("claude",),
    after_call: Callable[[claude_cli.Result], None] = lambda call: None,
    failed_before: int = 0,
    cli_version: str | None = None,
) -> Reading:
    request = claude_cli.Request(
        prompt=reader.prompt,
        system_prompt=reader.system_prompt,
        model=GRADER_MODEL,
        effort=GRADER_EFFORT,
        schema=reader.schema,
        timeout_s=GRADER_TIMEOUT_S,
        cli_version=cli_version,
    )
    calls: list[claude_cli.Result] = []
    for number in range(failed_before + 1, INFRA_TRIES + 1):
        calls.append(claude_cli.run(request, evidence_dir / f"call-{number}", executable))
        after_call(calls[-1])
        if calls[-1].status not in READER_RETRY:
            break
    return Reading(tuple(calls))


def session_record(result: claude_cli.Result, effort: str) -> dict[str, Any]:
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
    return {
        "reliable": trace.reliable,
        "server": None if trace.server is None else [asdict(event) for event in trace.server],
        "stream": [asdict(event) for event in trace.stream],
    }
