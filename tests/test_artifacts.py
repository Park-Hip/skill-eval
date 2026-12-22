from pathlib import Path

import pytest

from skill_eval.artifacts import PrivateDataError, find_private_data, remove_private_data, write_artifact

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


@pytest.mark.parametrize(
    "text, cleaned",
    [
        (r"C:\Users\other\x", r"C:\[removed]\x"),
        ("/home/other/x", "/[removed]/x"),
        ("/Users/other", "/[removed]"),
        ("C--Users-other", "C--[removed]"),
    ],
)
def test_the_home_of_anyone_is_private_not_only_of_this_machine(text, cleaned):
    """The CI that scans the site runs on a machine that never saw the operator's home."""
    assert find_private_data(text, HOME) == ["home path"]
    assert remove_private_data(text, "[removed]", HOME)[0] == cleaned


def test_the_words_home_and_users_alone_are_not_a_path():
    assert find_private_data("Users: 3, home page, trang chủ/home, /users guide", HOME) == []
