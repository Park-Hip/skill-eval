from pathlib import Path

import pytest

from skill_eval.artifacts import PrivateDataError, find_private_data, write_artifact

HOME = Path("C:/Users/someone")


@pytest.mark.parametrize(
    "text",
    [
        r"C:\Users\someone\x",
        r"C:\\Users\\someone\\x",
        "/c/users/someone",
        "C--Users-someone-project",
        "file:///C:/Users/someone",
    ],
)
def test_home_path_is_found_in_every_spelling(text):
    assert find_private_data(text, HOME) == ["home path"]


def test_email_is_found_and_normal_text_passes():
    assert find_private_data("gửi a.b+c@mail.example.com nhé", HOME) == ["email"]
    assert find_private_data("QY có tổng 10.000, quotes[QY].approved @ 12", HOME) == []
    assert find_private_data("QUOTE-001@0.1 JUDGE-001@0.1", HOME) == []


def test_private_data_is_never_written_or_repeated_in_the_error(tmp_path):
    with pytest.raises(PrivateDataError) as error:
        write_artifact(tmp_path / "run.json", {"explanation": "liên hệ me@example.com"})
    assert "me@example.com" not in str(error.value)
    assert not (tmp_path / "run.json").exists()
