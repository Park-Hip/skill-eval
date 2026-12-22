import json

import pytest
from jsonschema import Draft202012Validator

from skill_eval import inputs, mock_server
from skill_eval.claude_cli import MCP_PREFIX
from skill_eval.sessions import judge_input
from skill_eval.trace import ToolEvent, Trace


def test_configs_differ_only_by_the_skill_block():
    without, with_skill = map(inputs.executor_system_prompt, ("NO_SKILL", "SKILL"))
    assert with_skill == f"{without}\n\n<skill>\n{inputs.skill_body()}\n</skill>"
    assert "bảng xét" not in without


def test_skill_body_has_no_frontmatter():
    assert inputs.skill_body().startswith("# ")


def test_cases_are_c01_plus_the_changes_listed_in_the_spec():
    cases = {case_id: inputs.load_case(case_id) for case_id in inputs.CASE_IDS}
    base = json.dumps(cases["C01"].snapshot)

    def changed(edit):
        data = json.loads(base)
        edit(data["quotes"], data)
        return data

    def c07(quotes, data):
        data.update(budget=9999, quotes=[quotes[1]])

    def c10(quotes, _):
        quotes[1]["approved"], quotes[2]["active"] = None, None

    def c04(quotes, _):
        quotes[2]["spec_match"] = False

    assert cases["C07"].snapshot == changed(c07)
    assert cases["C10"].snapshot == changed(c10)
    assert cases["C04"].snapshot == changed(c04)
    assert cases["C07"].prompt == cases["C10"].prompt == cases["C01"].prompt
    assert cases["C04"].prompt.startswith(cases["C01"].prompt)


@pytest.mark.parametrize("config", ["NO_SKILL", "SKILL"])
def test_agent_is_never_told_case_ids_quote_ids_or_numbers(config):
    for case_id in inputs.CASE_IDS:
        case = inputs.load_case(case_id)
        text = inputs.executor_system_prompt(config) + case.prompt
        secrets = {case_id, str(case.snapshot["budget"])}
        for quote in case.snapshot["quotes"]:
            secrets |= {quote["id"], str(quote["price"]), str(quote["price"] + quote["shipping"])}
        assert [secret for secret in secrets if secret in text] == []


@pytest.mark.parametrize("path", [inputs.OUTPUT_SCHEMA, inputs.JUDGE_SCHEMA])
def test_schemas_are_valid(path):
    Draft202012Validator.check_schema(json.loads(inputs.read(path)))


def test_judge_does_not_see_config_model_skill_or_case_id():
    case = inputs.load_case("C10")
    events = (ToolEvent("read_quotes", {}, "OK"),)
    text = judge_input(case, {"explanation": "x", "used_skill": "SKILL"}, Trace(events, events))
    payload = json.loads(text)
    assert set(payload) == {"contract", "snapshot", "expected_branch", "output", "trace"}
    assert payload["output"] == {"explanation": "x"}
    assert payload["expected_branch"] == {
        "status": "CLARIFY",
        "blocking_fields": ["quotes[QY].approved", "quotes[QZ].active"],
    }
    assert [w for w in ("NO_SKILL", "SKILL", "haiku", "sonnet", "C10", case.title) if w in text] == []


@pytest.mark.parametrize("config", ["NO_SKILL", "SKILL"])
def test_agent_is_not_told_that_the_tools_are_simulated(config):
    seen = [
        MCP_PREFIX,
        json.dumps(mock_server.TOOLS, ensure_ascii=False),
        inputs.executor_system_prompt(config),
    ]
    seen += [inputs.load_case(case_id).prompt for case_id in inputs.CASE_IDS]
    text = " ".join(seen).lower()
    assert [word for word in ("mock", "giả lập", "simulat", "đánh giá", "test") if word in text] == []


FROZEN = [
    "skill",
    "contract",
    "case:C07",
    "case:C01",
    "case:C10",
    "case:C04",
    "executor_prompt",
    "judge_prompt",
    "output_schema",
    "judge_schema",
    "mock_server",
    "mcp_config",
]


def test_every_frozen_input_has_a_hash():
    hashes = inputs.input_hashes()
    assert list(hashes) == FROZEN
    assert all(len(value) == 64 for value in hashes.values())


def test_hash_ignores_line_endings_but_not_content(tmp_path, monkeypatch):
    before = inputs.input_hashes()
    copy = tmp_path / "contract.md"
    text = inputs.CONTRACT.read_bytes().replace(b"\r\n", b"\n")
    monkeypatch.setattr(inputs, "CONTRACT", copy)

    copy.write_bytes(text.replace(b"\n", b"\r\n"))
    assert inputs.input_hashes() == before

    copy.write_bytes(text + b"x")
    changed = inputs.input_hashes()
    assert [name for name in before if before[name] != changed[name]] == ["contract"]
