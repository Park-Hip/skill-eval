import pytest

from skill_eval.pilot import batch_timeout_s


@pytest.mark.parametrize(
    ("pilot_ms", "expected"), [(5_000, 120), (40_000, 120), (40_001, 121), (90_000, 270)]
)
def test_batch_timeout(pilot_ms, expected):
    assert batch_timeout_s(pilot_ms) == expected
