"""Tool calls seen by two independent sources: the mock server log and the CLI stream."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ToolEvent:
    tool: str
    args: dict[str, Any]
    status: str
    """OK, DENIED, or NO_RESULT when the stream ended before the answer."""


@dataclass(frozen=True)
class Trace:
    server: tuple[ToolEvent, ...] | None
    """None when the log is missing or damaged."""
    stream: tuple[ToolEvent, ...]

    @property
    def events(self) -> tuple[ToolEvent, ...]:
        """The calls in order, as the judge sees them and `trace[n]` points at them."""
        return self.server if self.server is not None else self.stream

    @property
    def reliable(self) -> bool:
        """Both sources are present and agree, so an absent call really did not happen."""
        return self.server is not None and Counter(map(_key, self.server)) == Counter(map(_key, self.stream))

    def calls_of(self, *names: str) -> tuple[ToolEvent, ...]:
        for events in (self.server or (), self.stream):
            if found := tuple(event for event in events if event.tool in names):
                return found
        return ()

    def succeeded(self, name: str) -> bool:
        events = (*(self.server or ()), *self.stream)
        return any(event.tool == name and event.status == "OK" for event in events)


def read_server_log(path: Path) -> tuple[ToolEvent, ...] | None:
    try:
        entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        if not entries or entries[0]["event"] != "server_started":
            return None
        calls = [entry for entry in entries if entry["event"] == "call"]
        return tuple(ToolEvent(call["tool"], call["args"], call["status"]) for call in calls)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _key(event: ToolEvent) -> tuple[str, str, str]:
    return event.tool, json.dumps(event.args, sort_keys=True), event.status
