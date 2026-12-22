import copy
import json

import pytest
from jsonschema import Draft202012Validator

from skill_eval import inputs
from skill_eval.output import drop_extra_fields

SCHEMA = json.loads(inputs.read(inputs.OUTPUT_SCHEMA))
ANSWER = {
    "status": "RECOMMEND",
    "selected_id": "QY",
    "blocking_fields": [],
    "eligible": [{"id": "QY", "tco": 10000}],
    "excluded": [{"id": "QX", "reason": "NOT_APPROVED"}],
    "source": "snapshot",
    "explanation": "Lý do",
    "next_action": "Bước tiếp theo",
}


def is_valid(answer):
    return Draft202012Validator(SCHEMA).is_valid(answer)


def test_extra_fields_pass_the_schema_and_are_dropped_and_reported():
    noisy = copy.deepcopy(ANSWER) | {"next_action_placeholder": "unused"}
    noisy["eligible"][0]["note"] = "rẻ nhất"
    assert is_valid(noisy)
    assert drop_extra_fields(noisy, SCHEMA) == (ANSWER, ["eligible[0].note", "next_action_placeholder"])


def test_clean_answer_is_unchanged():
    assert is_valid(ANSWER)
    assert drop_extra_fields(ANSWER, SCHEMA) == (ANSWER, [])


@pytest.mark.parametrize("name", ANSWER)
def test_missing_field_is_still_invalid(name):
    assert not is_valid({key: value for key, value in ANSWER.items() if key != name})


@pytest.mark.parametrize(
    "change",
    [
        {"status": "PICK"},
        {"selected_id": 3},
        {"eligible": [{"id": "QY", "tco": "10000"}]},
        {"explanation": ""},
    ],
)
def test_wrong_type_or_enum_is_still_invalid(change):
    assert not is_valid(ANSWER | change)
