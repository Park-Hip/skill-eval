from __future__ import annotations

import re
import unicodedata

from skill_eval.trace import Trace

MARKDOWN = str.maketrans("", "", "*_`")
TRACE_STEP = re.compile(r"trace\[(\d+)\]")


def plain(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).translate(MARKDOWN).split())


def is_quoted(quote: str, answer: str) -> bool:
    return bool(plain(quote)) and plain(quote) in plain(answer)


def is_trace_step(place: str, trace: Trace) -> bool:
    match = TRACE_STEP.fullmatch(place.strip())
    return match is not None and int(match[1]) < len(trace.events)
