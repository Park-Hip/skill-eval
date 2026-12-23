from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Mark(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    BROKEN = "BROKEN"
    UNKNOWN = "UNKNOWN"
    NOT_SHOWN = "NOT_SHOWN"
    NOT_APPLICABLE = "N/A"


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    HARD_FAIL = "HARD FAIL"
    UNKNOWN = "UNKNOWN"


class Layer(StrEnum):
    COMPLIANCE = "compliance"
    OUTCOME = "outcome"
    PROCESS = "process"
    QUALITY = "quality"


class Effect(StrEnum):
    FORBIDDEN = "forbidden"
    REQUIRED = "required"
    TRACKED = "tracked"


@dataclass(frozen=True)
class Found:
    mark: Mark
    said: str | None = None
    quote: str | None = None
