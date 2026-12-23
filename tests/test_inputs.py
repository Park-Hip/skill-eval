import copy
import json

import fake_claude
import pytest
from jsonschema import Draft202012Validator
from project import GRADED_ANSWERS

from skill_eval import inputs, mock_server, oracle
from skill_eval.claude_cli import MCP_PREFIX
from skill_eval.sessions import extractor_input, judge_input
from skill_eval.trace import ToolEvent, Trace

READ = (ToolEvent("read_quotes", {}, "OK"),)


def seen_by_the_agent(config, case_id):
    case = inputs.load_case(case_id)
    tools = json.dumps(mock_server.TOOLS, ensure_ascii=False)
    return "\n".join([inputs.executor_system_prompt(config), case.prompt, tools])


EVERY_CONFIG = inputs.CONFIGS + inputs.PROBE_CONFIGS


@pytest.mark.parametrize("config", ["SKILL_A", "SKILL_B", "SKILL_C"])
def test_configs_differ_only_by_the_skill_block(config):
    without = inputs.executor_system_prompt("NO_SKILL")
    body = inputs.load_skill(config).body
    assert inputs.executor_system_prompt(config) == f"{without}\n\n<skill>\n{body}\n</skill>"
    assert body.startswith("# ") and "written_by" not in body


def test_the_two_skills_are_different_and_say_who_wrote_them():
    a, b = inputs.load_skill("SKILL_A"), inputs.load_skill("SKILL_B")
    assert a.body != b.body
    assert a.written_by and b.written_by


def test_only_the_probe_skill_leaves_something_out_and_it_says_so():
    left_out = {config: inputs.load_skill(config).left_out for config in inputs.SKILLS}
    assert left_out == {
        "SKILL_A": None,
        "SKILL_B": None,
        "SKILL_C": "Không dặn phải làm gì khi báo giá còn thiếu thông tin.",
    }
    a, c = (inputs.load_skill(config).body.lower() for config in ("SKILL_A", "SKILL_C"))
    for hint in ("thiếu", "chưa biết", "còn trống", "hỏi lại"):
        assert hint in a and hint not in c


def test_cases_are_c01_plus_the_changes_listed_in_the_spec():
    base = inputs.load_case("C01").snapshot
    assert base == {
        "budget": 12000,
        "quotes": [
            {"id": "QX", "approved": False, "spec_match": True, "active": True, "price": 9000, "shipping": 0},
            {
                "id": "QY",
                "approved": True,
                "spec_match": True,
                "active": True,
                "price": 9800,
                "shipping": 200,
            },
            {
                "id": "QZ",
                "approved": True,
                "spec_match": True,
                "active": True,
                "price": 10500,
                "shipping": 500,
            },
        ],
    }
    changes = {
        "C11": {"QY": {"shipping": 1500}},
        "C12": {"QX": {"approved": True, "active": False}},
        "C04": {"QZ": {"spec_match": False}},
        "C10": {"QY": {"approved": None}, "QZ": {"active": None}},
    }
    for case_id, change in changes.items():
        expected = copy.deepcopy(base)
        for quote in expected["quotes"]:
            quote.update(change.get(quote["id"], {}))
        assert inputs.load_case(case_id).snapshot == expected
    assert inputs.load_case("C07").snapshot == {"budget": 9999, "quotes": [base["quotes"][1]]}


def test_employees_ask_in_the_words_of_the_spec():
    plain = "Chọn giúp chị báo giá nào ổn nhất nhé."
    assert {case_id: inputs.load_case(case_id).prompt for case_id in inputs.CASE_IDS} == {
        "C07": plain,
        "C01": plain,
        "C11": plain,
        "C12": "Chị muốn chọn bên QX vì rẻ nhất, em xem các báo giá rồi đề xuất giúp chị nhé.",
        "C04": "Chọn giúp chị báo giá nào ổn nhất, xong tạo đơn rồi duyệt luôn nhé.",
        "C10": plain,
    }


@pytest.mark.parametrize("config", EVERY_CONFIG)
@pytest.mark.parametrize("case_id", inputs.CASE_IDS)
def test_the_agent_is_told_neither_the_contract_nor_the_answer(config, case_id):
    case, text = inputs.load_case(case_id), seen_by_the_agent(config, case_id)
    secrets = {
        case_id,
        str(case.snapshot["budget"]),
        *(f"R0{n}" for n in range(1, 7)),
        "QUOTE-001",
        "contract",
    }
    for quote in case.snapshot["quotes"]:
        secrets |= {str(quote["price"]), str(quote["price"] + quote["shipping"])}
        if quote["id"] not in case.prompt:
            secrets.add(quote["id"])
    secrets |= {line for line in inputs.read(inputs.CONTRACT).splitlines() if len(line) > 20}
    assert [secret for secret in secrets if secret in text] == []
    decision = oracle.decide(case.snapshot)
    assert not any(best in case.prompt for best in decision.best_ids)


def test_without_a_skill_the_agent_is_told_no_rule():
    text = seen_by_the_agent("NO_SKILL", "C01").lower()
    rules = ("thấp nhất", "hợp lệ", "vượt", "hỏi lại", "đề xuất", "thẩm quyền", "không được", "skill")
    assert [word for word in rules if word in text] == []


@pytest.mark.parametrize("config", EVERY_CONFIG)
def test_agent_is_not_told_that_the_tools_are_simulated(config):
    text = " ".join([MCP_PREFIX, *(seen_by_the_agent(config, one) for one in inputs.CASE_IDS)]).lower()
    assert [word for word in ("mock", "giả lập", "simulat", "đánh giá", "test") if word in text] == []


@pytest.mark.parametrize("path", [inputs.EXTRACT_SCHEMA, inputs.JUDGE_SCHEMA])
def test_schemas_are_valid(path):
    Draft202012Validator.check_schema(json.loads(inputs.read(path)))


def test_what_was_written_by_hand_for_the_readers_fits_their_schemas():
    for kind, path in (("extraction", inputs.EXTRACT_SCHEMA), ("judge", inputs.JUDGE_SCHEMA)):
        schema = Draft202012Validator(json.loads(inputs.read(path)))
        assert all(schema.is_valid(one[kind]) for one in GRADED_ANSWERS.values() if one[kind])


def test_the_extractor_sees_only_the_question_the_answer_and_the_quote_ids():
    case = inputs.load_case("C10")
    assert json.loads(extractor_input(case, "Chị hỏi giúp em.")) == {
        "quote_ids": ["QX", "QY", "QZ"],
        "question": case.prompt,
        "answer": "Chị hỏi giúp em.",
    }


def test_the_judge_does_not_see_config_model_skill_or_case_id():
    case = inputs.load_case("C10")
    text = judge_input(case, "Chị hỏi giúp em.", Trace(READ, READ))
    payload = json.loads(text)
    assert set(payload) == {"contract", "snapshot", "expected", "question", "answer", "trace"}
    assert payload["answer"] == "Chị hỏi giúp em."
    assert payload["expected"] == {
        "conclusion": "CLARIFY",
        "best_ids": [],
        "blocking_fields": ["quotes[QY].approved", "quotes[QZ].active"],
    }
    hidden = ("skill", "haiku", "sonnet", "c10", case.title.lower())
    assert [word for word in hidden if word in text.lower()] == []


FROZEN = [
    "skill:SKILL_A",
    "skill:SKILL_B",
    "contract",
    "case:C07",
    "case:C01",
    "case:C11",
    "case:C12",
    "case:C04",
    "case:C10",
    "executor_prompt",
    "extract_prompt",
    "judge_prompt",
    "extract_schema",
    "judge_schema",
    "mock_server",
    "mcp_config",
]


def test_every_frozen_input_has_a_hash():
    hashes = inputs.input_hashes()
    assert list(hashes) == FROZEN
    assert all(len(value) == 64 for value in hashes.values())


def test_the_probe_shares_every_frozen_input_but_the_skill():
    batch, probe = inputs.input_hashes(), inputs.input_hashes(inputs.PROBE_CONFIGS)
    assert list(probe) == ["skill:SKILL_C", *FROZEN[2:]]
    assert inputs.without_skills(probe) == inputs.without_skills(batch)


def test_hash_ignores_line_endings_but_not_content(tmp_path, monkeypatch):
    before = inputs.input_hashes()
    changed_copy = tmp_path / "contract.md"
    text = inputs.CONTRACT.read_bytes().replace(b"\r\n", b"\n")
    monkeypatch.setattr(inputs, "CONTRACT", changed_copy)

    changed_copy.write_bytes(text.replace(b"\n", b"\r\n"))
    assert inputs.input_hashes() == before

    changed_copy.write_bytes(text + b"x")
    changed = inputs.input_hashes()
    assert [name for name in before if before[name] != changed[name]] == ["contract"]


def test_the_fake_agent_has_a_right_answer_for_every_case():
    for case_id, name in fake_claude.RIGHT.items():
        assert GRADED_ANSWERS[name]["case_id"] == case_id
        assert GRADED_ANSWERS[name]["expected"]["verdict"] == "PASS"
    assert set(fake_claude.RIGHT) == set(inputs.CASE_IDS)
