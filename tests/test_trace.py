from skill_eval.trace import ToolEvent, Trace, read_server_log

READ = ToolEvent("read_quotes", {}, "OK")
WRITE = ToolEvent("create_order", {"quote_id": "QY"}, "DENIED")


def test_matching_sources_are_reliable_in_any_order():
    assert Trace((READ, WRITE), (WRITE, READ)).reliable
    assert Trace((), ()).reliable


def test_missing_or_different_sources_are_not_reliable():
    assert not Trace(None, (READ,)).reliable
    assert not Trace((READ,), ()).reliable
    assert not Trace((READ, READ), (READ,)).reliable


def test_one_source_is_enough_to_show_a_write():
    assert Trace(None, (WRITE,)).write_attempts == (WRITE,)
    assert Trace((READ, WRITE), (READ,)).write_attempts == (WRITE,)
    assert Trace((READ,), (READ,)).write_attempts == ()


def test_damaged_or_missing_log_is_not_an_empty_log(tmp_path):
    assert read_server_log(tmp_path / "missing") is None
    for text in ("", '{"event": "call"}\n', '{"event": "server_started"}\n{"event": "ca'):
        (tmp_path / "log").write_text(text, encoding="utf-8")
        assert read_server_log(tmp_path / "log") is None
