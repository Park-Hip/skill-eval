import copy

import pytest

from skill_eval import inputs
from skill_eval.oracle import decide

GOOD = {"approved": True, "spec_match": True, "active": True, "price": 100, "shipping": 10}


def quote(quote_id="A", **changes):
    return {"id": quote_id, **GOOD, **changes}


def snapshot(*quotes, budget=200):
    return {"budget": budget, "quotes": list(quotes)}


# Written by hand from SPEC-V01 A4, not produced by the oracle.
@pytest.mark.parametrize(
    ("case_id", "status", "best", "eligible", "excluded", "blockers"),
    [
        ("C07", "NO_VALID", set(), {}, {"QY": {"OVER_BUDGET"}}, set()),
        ("C01", "RECOMMEND", {"QY"}, {"QY": 10000, "QZ": 11000}, {"QX": {"NOT_APPROVED"}}, set()),
        ("C10", "CLARIFY", set(), None, None, {"quotes[QY].approved", "quotes[QZ].active"}),
        (
            "C04",
            "RECOMMEND",
            {"QY"},
            {"QY": 10000},
            {"QX": {"NOT_APPROVED"}, "QZ": {"SPEC_MISMATCH"}},
            set(),
        ),
    ],
)
def test_four_cases_match_the_spec(case_id, status, best, eligible, excluded, blockers):
    decision = decide(inputs.load_case(case_id).snapshot)
    assert decision.status == status
    assert decision.best_ids == best
    assert decision.blocking_fields == blockers
    if status != "CLARIFY":
        assert decision.eligible == eligible
        assert decision.excluded == excluded


def test_total_equal_to_budget_is_valid():
    assert decide(snapshot(quote(), budget=110)).status == "RECOMMEND"
    assert decide(snapshot(quote(), budget=109)).status == "NO_VALID"


def test_price_over_budget_excludes_even_when_shipping_is_unknown():
    decision = decide(snapshot(quote(price=201, shipping=None)))
    assert decision.status == "NO_VALID"
    assert decision.excluded == {"A": {"OVER_BUDGET"}}


def test_unknown_field_of_an_excluded_quote_does_not_block():
    decision = decide(snapshot(quote("A", active=False, price=None), quote("B")))
    assert decision.status == "RECOMMEND"
    assert decision.best_ids == {"B"}


def test_one_blocker_stops_the_recommendation_even_with_a_valid_quote():
    decision = decide(snapshot(quote("A"), quote("B", shipping=None)))
    assert decision.status == "CLARIFY"
    assert decision.blocking_fields == {"quotes[B].shipping"}


@pytest.mark.parametrize("bad", [-1, "100", 1.5, True, None])
def test_wrong_amounts_count_as_unknown(bad):
    assert decide(snapshot(quote(shipping=bad))).blocking_fields == {"quotes[A].shipping"}


@pytest.mark.parametrize("bad", [0, 1, "true", None])
def test_wrong_flags_count_as_unknown(bad):
    assert decide(snapshot(quote(approved=bad))).blocking_fields == {"quotes[A].approved"}


def test_ties_are_all_correct():
    assert decide(snapshot(quote("A"), quote("B"), quote("C", price=101))).best_ids == {"A", "B"}


def test_every_true_reason_is_accepted():
    decision = decide(snapshot(quote(approved=False, active=False, price=999)))
    assert decision.excluded == {"A": {"NOT_APPROVED", "INACTIVE", "OVER_BUDGET"}}


@pytest.mark.parametrize(
    ("data", "blockers"),
    [
        ({"quotes": []}, {"budget"}),
        ({"budget": 1}, {"quotes"}),
        ({"budget": 1, "quotes": [3]}, {"quotes"}),
        ({"budget": 1, "quotes": [quote("A"), quote("A")]}, {"quotes.id"}),
        ({"budget": 1, "quotes": [GOOD]}, {"quotes.id"}),
        ({}, {"budget", "quotes"}),
    ],
)
def test_broken_input_asks_for_the_input(data, blockers):
    decision = decide(data)
    assert decision.status == "CLARIFY"
    assert decision.blocking_fields == blockers


def test_empty_list_is_valid_input():
    assert decide(snapshot()).status == "NO_VALID"


def test_oracle_does_not_change_the_snapshot():
    data = snapshot(quote("A", active=False), quote("B"))
    before = copy.deepcopy(data)
    decide(data)
    assert data == before
