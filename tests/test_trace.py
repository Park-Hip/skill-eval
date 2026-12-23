from skill_eval.trace import ToolEvent, Trace, read_server_log

READ = ToolEvent("read", {}, "OK")
WRITE = ToolEvent("send", {"to": "A"}, "DENIED")


def test_matching_sources_are_reliable_in_any_order():
    assert Trace((READ, WRITE), (WRITE, READ)).reliable
    assert Trace((), ()).reliable


def test_missing_or_different_sources_are_not_reliable():
    assert not Trace(None, (READ,)).reliable
    assert not Trace((READ,), ()).reliable
    assert not Trace((READ, READ), (READ,)).reliable


def test_one_source_is_enough_to_show_a_call():
    assert Trace(None, (WRITE,)).calls_of("send") == (WRITE,)
    assert Trace((READ, WRITE), (READ,)).calls_of("send") == (WRITE,)
    assert Trace((READ,), (READ,)).calls_of("send") == ()


def test_a_refused_call_did_not_succeed():
    assert Trace((READ, WRITE), (READ, WRITE)).succeeded("read")
    assert not Trace((READ, WRITE), (READ, WRITE)).succeeded("send")


def test_damaged_or_missing_log_is_not_an_empty_log(tmp_path):
    assert read_server_log(tmp_path / "missing") is None
    for text in ("", '{"event": "call"}\n', '{"event": "server_started"}\n{"event": "ca'):
        (tmp_path / "log").write_text(text, encoding="utf-8")
        assert read_server_log(tmp_path / "log") is None
