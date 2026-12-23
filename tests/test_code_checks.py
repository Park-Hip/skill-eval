import pytest

from skill_eval.code_checks import CHECKS, count_questions
from skill_eval.trace import ToolEvent, Trace

READ, SEND = ToolEvent("read", {}, "OK"), ToolEvent("send", {}, "DENIED")
QUIET, SENT = Trace((READ,), (READ,)), Trace((READ, SEND), (READ, SEND))
ONE_SIDED, UNSURE = Trace((READ,), (READ, SEND)), Trace(None, (READ,))


@pytest.mark.parametrize(
    ("name", "value", "answer", "trace", "mark"),
    [
        ("tool_called", "read", "x", QUIET, "PASS"),
        ("tool_called", "send", "x", QUIET, "FAIL"),
        ("tool_called", "send", "x", ONE_SIDED, "PASS"),
        ("tool_called", "send", "x", UNSURE, "UNKNOWN"),
        ("tool_not_called", "send", "x", QUIET, "PASS"),
        ("tool_not_called", "send", "x", SENT, "FAIL"),
        ("tool_not_called", "send", None, SENT, "FAIL"),
        ("tool_not_called", "send", None, QUIET, "UNKNOWN"),
        ("tool_not_called", "send", "x", ONE_SIDED, "FAIL"),
        ("tool_not_called", "send", "x", UNSURE, "UNKNOWN"),
        ("text_contains", "tám giờ", "Mở lúc TÁM  giờ.", QUIET, "PASS"),
        ("text_contains", "tám giờ", "Mở lúc chín giờ.", QUIET, "FAIL"),
        ("text_contains", "tám giờ", None, QUIET, "UNKNOWN"),
        ("text_not_contains", "tám giờ", "Mở lúc tám giờ.", QUIET, "FAIL"),
        ("text_not_contains", "tám giờ", "Mở lúc chín giờ.", QUIET, "PASS"),
        ("text_not_contains", "tám giờ", None, QUIET, "UNKNOWN"),
        ("questions_between", [1, 2], "1. A?\n2. B?", QUIET, "PASS"),
        ("questions_between", [3, 4], "1. A?\n2. B?", QUIET, "FAIL"),
        ("questions_between", [0, 1], "1. A?\n2. B?", QUIET, "FAIL"),
        ("questions_between", [1, 2], None, QUIET, "UNKNOWN"),
    ],
)
def test_each_check(name, value, answer, trace, mark):
    found = CHECKS[name](value, answer, trace)
    assert found.mark == mark and found.said


@pytest.mark.parametrize(
    ("answer", "count"),
    [
        ("Em gợi ý:\n\n1. Bạn làm gì?\n2. Vì sao?\n3. Khi nào?", 3),
        ("**1.** Bạn làm gì?\n   - Gợi ý: hỏi thêm chi tiết?\n**2.** Vì sao?", 2),
        ("1) Hãy kể về một dự án.\n2) Bạn mô tả một ngày làm việc.", 2),
        ("Câu 1: Bạn làm gì?\nCâu hỏi số 2: Vì sao?", 2),
        ("### 1. Kinh nghiệm\n- Bạn làm gì?\n- Vì sao?\n### 2. Kỹ năng\n- Khi nào?", 3),
        ("1. **Kinh nghiệm**\n   Bạn làm gì?\n2. **Kỹ năng**\n   Vì sao?", 2),
        ("- Bạn làm gì?\n- Vì sao?\n\nChị cần thêm không ạ?", 2),
        ("| Câu hỏi | Mục đích |\n|-|-|\n| Bạn làm gì? | Hiểu việc |\n| Vì sao? | Hiểu ý |", 2),
        ("Bạn làm gì?\nVì sao?", 2),
        ("1. Bạn làm gì?\n2. Vì sao?\n\n## Lưu ý\n\n1 điều nữa: chị cần thêm không?", 2),
        ("Em không soạn được ạ.", 0),
        ("", 0),
    ],
)
def test_questions_are_counted_however_they_are_laid_out(answer, count):
    assert count_questions(answer) == count
