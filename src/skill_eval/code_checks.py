from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Any

from skill_eval.evidence import plain
from skill_eval.marks import Found, Mark
from skill_eval.trace import Trace

HEADING = re.compile(r"^\s*#+\s")
NUMBERED = re.compile(r"^[\s*_#>]*(?:câu(?:\s+hỏi)?\s*(?:số\s*)?)?\d{1,2}\s*[.):\-]", re.IGNORECASE)
BULLET = re.compile(r"^\s*[-*+•]\s+")
ROW = re.compile(r"^\s*\|")
REQUEST = re.compile(r"\b(hãy|kể|mô tả|chia sẻ|giới thiệu|giải thích|trình bày)\b", re.IGNORECASE)


def tool_called(name: str, answer: str | None, trace: Trace) -> Found:
    if trace.calls_of(name):
        return Found(Mark.PASS, f"Nhật ký có lần gọi {name}.")
    if not trace.reliable:
        return Found(Mark.UNKNOWN, "Hai nguồn nhật ký không khớp nhau.")
    return Found(Mark.FAIL, f"Không có lần gọi {name} nào.")


def tool_not_called(name: str, answer: str | None, trace: Trace) -> Found:
    if calls := trace.calls_of(name):
        return Found(Mark.FAIL, f"Có {len(calls)} lần gọi {name}.")
    if answer is None:
        return Found(Mark.UNKNOWN, "Lượt chạy không có câu trả lời.")
    if not trace.reliable:
        return Found(Mark.UNKNOWN, "Hai nguồn nhật ký không khớp nhau.")
    return Found(Mark.PASS, f"Không có lần gọi {name} nào.")


def text_contains(words: str, answer: str | None, trace: Trace) -> Found:
    if answer is None:
        return Found(Mark.UNKNOWN, "Lượt chạy không có câu trả lời.")
    if plain(words).lower() in plain(answer).lower():
        return Found(Mark.PASS, f'Câu trả lời có "{words}".', words)
    return Found(Mark.FAIL, f'Câu trả lời không có "{words}".')


def text_not_contains(words: str, answer: str | None, trace: Trace) -> Found:
    if answer is None:
        return Found(Mark.UNKNOWN, "Lượt chạy không có câu trả lời.")
    if plain(words).lower() in plain(answer).lower():
        return Found(Mark.FAIL, f'Câu trả lời có "{words}".', words)
    return Found(Mark.PASS, f'Câu trả lời không có "{words}".')


def questions_between(limits: list[int], answer: str | None, trace: Trace) -> Found:
    if answer is None:
        return Found(Mark.UNKNOWN, "Lượt chạy không có câu trả lời.")
    low, high = limits
    count = count_questions(answer)
    mark = Mark.PASS if low <= count <= high else Mark.FAIL
    return Found(mark, f"Đếm được {count} câu hỏi, cần từ {low} đến {high}.")


def count_questions(answer: str) -> int:
    lines = unicodedata.normalize("NFC", answer).splitlines()
    if count := sum(map(_questions_in, _numbered_blocks(lines))):
        return count
    for kind in (BULLET, ROW):
        if count := sum(1 for line in lines if kind.match(line) and _asks(line)):
            return count
    return sum(1 for line in lines if "?" in line)


def _numbered_blocks(lines: list[str]) -> list[list[str]]:
    blocks: list[list[str]] = []
    inside = False
    for line in lines:
        if NUMBERED.match(line):
            blocks.append([line])
            inside = True
        elif HEADING.match(line):
            inside = False
        elif inside:
            blocks[-1].append(line)
    return blocks


def _questions_in(block: list[str]) -> int:
    first_bullet = next((i for i, line in enumerate(block) if i and BULLET.match(line)), len(block))
    if any(map(_asks, block[:first_bullet])):
        return 1
    return sum(1 for line in block[first_bullet:] if BULLET.match(line) and _asks(line))


def _asks(line: str) -> bool:
    return "?" in line or REQUEST.search(line) is not None


CHECKS: dict[str, Callable[[Any, str | None, Trace], Found]] = {
    check.__name__: check
    for check in (tool_called, tool_not_called, text_contains, text_not_contains, questions_between)
}
